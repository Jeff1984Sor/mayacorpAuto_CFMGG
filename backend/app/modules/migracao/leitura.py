"""Leitura das exportações do sistema anterior. Cada planilha é reconhecida pelo CONTEÚDO (os cabeçalhos), nunca
pelo nome do arquivo: faturas ("Faturamento por Contrato e Regra"), contratos, casos, despesas ("Lançamentos") e
regras de cobrança (uma aba por tipo de regra).

Nada aqui toca o banco: devolve as linhas já limpas (números, datas e valores convertidos) para `importar.py`.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any


class ArquivoInvalido(ValueError):
    pass


def norm(v: Any) -> str:
    """Minúsculas, sem acento, espaços e travessões iguais: serve para comparar nomes e cabeçalhos."""
    s = unicodedata.normalize("NFKD", str(v if v is not None else "")).encode("ascii", "ignore").decode().lower()
    return " ".join(s.replace("_", " ").split())


def chave_nome(v: Any) -> str:
    """Nome de pessoa/empresa/título para casar entre arquivos: só letras e números."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", norm(v)).split())


def texto(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return " ".join(str(v).split())


def inteiro(v: Any) -> int | None:
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return int(v) if v.is_integer() else None
    s = str(v).strip()
    m = re.fullmatch(r"(\d+)(?:[.,]0+)?", s)
    return int(m.group(1)) if m else None


def numero_e_nome(v: Any) -> tuple[int | None, str]:
    """"472 - Nome do contrato" → (472, "Nome do contrato")."""
    s = texto(v)
    m = re.match(r"^(\d+)\s*-\s*(.*)$", s)
    return (int(m.group(1)), m.group(2).strip()) if m else (None, s)


def decimal(v: Any) -> Decimal | None:
    """Aceita número da planilha, "1.234,56", "R$ 35,39" e "1234.56"."""
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, int | float):
        return Decimal(str(v)).quantize(Decimal("0.01"))
    s = re.sub(r"[^\d,.\-]", "", str(v))
    if not s or s in "-.,":
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return Decimal(s).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def data(v: Any) -> date | None:
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip()[:10]
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def competencia(v: Any) -> date | None:
    """"05/2023" → 01/05/2023."""
    if isinstance(v, datetime | date):
        d = data(v)
        return d.replace(day=1) if d else None
    m = re.fullmatch(r"\s*(\d{1,2})/(\d{4})\s*", str(v or ""))
    if not m or not 1 <= int(m.group(1)) <= 12:
        return None
    return date(int(m.group(2)), int(m.group(1)), 1)


# ------------------------------------------------------------------------------------------- planilhas → linhas
def _abas(nome: str, conteudo: bytes) -> list[tuple[str, list[list[Any]]]]:
    if nome.lower().endswith(".xlsx"):
        import io

        import openpyxl

        try:
            wb = openpyxl.load_workbook(io.BytesIO(conteudo), data_only=True, read_only=True)
        except Exception as e:  # noqa: BLE001 — arquivo corrompido ou que não é .xlsx
            raise ArquivoInvalido(f"não consegui abrir como planilha do Excel ({type(e).__name__})") from e
        try:
            return [(ws.title, [list(r) for r in ws.iter_rows(values_only=True)]) for ws in wb.worksheets]
        finally:
            wb.close()
    import xlrd

    try:
        wb = xlrd.open_workbook(file_contents=conteudo)
    except Exception as e:  # noqa: BLE001 — .xls que não é do Excel 97-2003 (ex.: XML 2003)
        raise ArquivoInvalido(f"não consegui abrir como planilha do Excel ({type(e).__name__})") from e
    saida = []
    for sh in wb.sheets():
        linhas = []
        for r in range(sh.nrows):
            linha = []
            for c in range(sh.ncols):
                cel = sh.cell(r, c)
                v: Any = cel.value
                if cel.ctype == xlrd.XL_CELL_DATE:
                    try:
                        v = xlrd.xldate_as_datetime(v, wb.datemode)
                    except Exception:  # noqa: BLE001 — data ilegível fica como veio
                        pass
                elif cel.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                    v = None
                linha.append(v)
            linhas.append(linha)
        saida.append((sh.name, linhas))
    return saida


# cabeçalhos (normalizados) que identificam cada relatório
ASSINATURAS = {
    "faturas": {"pagador", "no da nota", "nfs-e", "situacao", "data de faturamento", "no do contrato"},
    "contratos": {"numero do contrato", "nome do contrato", "regras ativas"},
    "casos": {"numero do caso", "titulo", "responsavel", "numero do contrato"},
    "despesas": {"numero", "data da despesa", "lancador", "nota", "caso"},
    "regras": {"no contrato", "regra", "status da regra"},
}


class Tabela:
    """Linhas de uma aba com acesso pelo nome do cabeçalho (o mesmo nome pode aparecer mais de uma vez)."""

    def __init__(self, cab: list[Any], linhas: list[list[Any]]):
        self.colunas: dict[str, list[int]] = {}
        for i, h in enumerate(cab):
            if norm(h):
                self.colunas.setdefault(norm(h), []).append(i)
        self.linhas = [r for r in linhas if any(v not in (None, "") for v in r)]

    def tem(self, nome: str) -> bool:
        return norm(nome) in self.colunas

    def v(self, linha: list[Any], nome: str, k: int = 0) -> Any:
        idx = self.colunas.get(norm(nome), [])
        if k >= len(idx) or idx[k] >= len(linha):
            return None
        val = linha[idx[k]]
        return None if isinstance(val, str) and not val.strip() else val


def _reconhecer(linhas: list[list[Any]]) -> tuple[str, int] | None:
    for i, linha in enumerate(linhas[:30]):
        nomes = {norm(v) for v in linha if v not in (None, "")}
        for tipo, assinatura in ASSINATURAS.items():
            if assinatura <= nomes:
                return tipo, i
    return None


def _escritorio(linhas: list[list[Any]], cab: int) -> str | None:
    """Nome do escritório exportador: a 2ª linha de texto acima do cabeçalho (a 1ª é o título do relatório)."""
    textos = [texto(next((v for v in linha if v not in (None, "")), "")) for linha in linhas[:cab]]
    textos = [t for t in textos if t and not norm(t).startswith("exportado")]
    return textos[1] if len(textos) >= 2 else None


@dataclass
class Origem:
    escritorio: str | None = None
    faturas: list[dict] = field(default_factory=list)
    contratos: list[dict] = field(default_factory=list)
    casos: list[dict] = field(default_factory=list)
    despesas: list[dict] = field(default_factory=list)
    regras_hora: list[dict] = field(default_factory=list)  # as com `faixas` são da tabela progressiva / regressiva
    regras_fixo: list[dict] = field(default_factory=list)
    regras_evento: list[dict] = field(default_factory=list)
    arquivos: list[tuple[str, str, int]] = field(default_factory=list)  # (arquivo › aba, o que é, linhas lidas)
    avisos: list[str] = field(default_factory=list)  # ex.: linhas repetidas entre arquivos, mesmo número com dados diferentes
    nao_reconhecidos: list[tuple[str, str]] = field(default_factory=list)  # (arquivo › aba, motivo)

    @property
    def vazia(self) -> bool:
        return not (self.faturas or self.contratos or self.casos or self.despesas or self.regras_hora or self.regras_fixo)


def _faturas(t: Tabela) -> list[dict]:
    saida = []
    for n, r in enumerate(t.linhas):
        cliente = texto(t.v(r, "Cliente"))
        if not cliente:
            continue
        saida.append({
            "linha": n, "pagador": texto(t.v(r, "Pagador")) or cliente, "pagador_doc": re.sub(r"\D", "", texto(t.v(r, "CPF/CNPJ do pagador"))),
            "cliente": cliente, "cliente_doc": re.sub(r"\D", "", texto(t.v(r, "CPF/CNPJ do cliente"))),
            "contrato": inteiro(t.v(r, "Nº do contrato")), "contrato_nome": texto(t.v(r, "Contrato")),
            "caso": inteiro(t.v(r, "Nº do caso")), "caso_titulo": texto(t.v(r, "Caso")), "area": texto(t.v(r, "Área do caso")),
            "regra": texto(t.v(r, "Regra de cobrança")), "tipo_nota": (texto(t.v(r, "Tipo da Nota")) or "NH").upper(),
            "nota": inteiro(t.v(r, "Nº da nota")), "nfse": inteiro(t.v(r, "NFS-e")), "situacao": texto(t.v(r, "Situação")),
            "competencia": competencia(t.v(r, "Competência da emissão")), "data": data(t.v(r, "Data de faturamento")),
            "valor": decimal(t.v(r, "Valor em real")) if t.v(r, "Valor em real") is not None else decimal(t.v(r, "Valor")),
            "moeda": texto(t.v(r, "Moeda")), "recebido_em": data(t.v(r, "Data último recebimento")),
            "recebido": decimal(t.v(r, "Valor total recebido")),
        })
    return saida


def _contratos(t: Tabela) -> list[dict]:
    return [{"cliente": texto(t.v(r, "Nome do Cliente")), "numero": inteiro(t.v(r, "Número do Contrato")),
             "nome": texto(t.v(r, "Nome do Contrato")), "situacao": texto(t.v(r, "Situação")),
             "data_inicio": data(t.v(r, "Data de Entrada")), "data_fim": data(t.v(r, "Data de Inativação")),
             "regras": [x.strip() for x in texto(t.v(r, "Regras Ativas")).split(",") if x.strip()]}
            for r in t.linhas if inteiro(t.v(r, "Número do Contrato")) is not None]


def _casos(t: Tabela) -> list[dict]:
    return [{"cliente": texto(t.v(r, "Nome Cliente")), "cliente_doc": re.sub(r"\D", "", texto(t.v(r, "CPF/CNPJ"))),
             "cliente_email": texto(t.v(r, "E-Mail do Cliente")), "cliente_telefone": texto(t.v(r, "Telefone do Cliente")),
             "cliente_cidade": texto(t.v(r, "Cidade")), "cliente_uf": texto(t.v(r, "Estado")),
             "cliente_ramo": texto(t.v(r, "Ramo de Atividade")), "cliente_codigo": texto(t.v(r, "Código do Cliente")),
             "numero": inteiro(t.v(r, "Número do Caso")), "titulo": texto(t.v(r, "Título")), "area": texto(t.v(r, "Área")),
             "responsavel": texto(t.v(r, "Responsável")), "situacao": texto(t.v(r, "Situação")),
             "corresponsaveis": [x.strip() for x in re.split(r"[,;]", texto(t.v(r, "Corresponsáveis"))) if x.strip() and x.strip() != "-"],
             "data_criacao": data(t.v(r, "Data de Criação")), "data_encerramento": data(t.v(r, "Data de Encerramento")),
             "motivo_encerramento": texto(t.v(r, "Motivo de Encerramento")), "observacoes": texto(t.v(r, "Observações")),
             "tipo": texto(t.v(r, "Tipo de Caso")), "contrato": inteiro(t.v(r, "Número do Contrato")),
             "contrato_nome": texto(t.v(r, "Título do Contrato"))}
            for r in t.linhas if inteiro(t.v(r, "Número do Caso")) is not None]


def _despesas(t: Tabela) -> list[dict]:
    """Uma linha por ALOCAÇÃO: a despesa dividida entre casos vem em linhas seguidas, só a primeira com o número."""
    saida: list[dict] = []
    atual: dict | None = None
    parte = 0
    for r in t.linhas:
        numero = inteiro(t.v(r, "Número"))
        if numero is not None:
            parte = 0
            atual = {"numero": numero, "data": data(t.v(r, "Data da despesa")), "lancador": texto(t.v(r, "Lancador")),
                     "categoria": texto(t.v(r, "Categoria")), "descricao": texto(t.v(r, "Descrição")),
                     "valor_total": decimal(t.v(r, "Valor", 0)), "tipo_lancamento": texto(t.v(r, "Tipo do Lançamento")),
                     "fornecedor": texto(t.v(r, "Fornecedor"))}
        elif atual is None or t.v(r, "Caso") is None:
            continue
        parte += 1
        cliente_n, cliente = numero_e_nome(t.v(r, "Cliente"))
        contrato, contrato_nome = numero_e_nome(t.v(r, "Contrato"))
        caso, caso_titulo = numero_e_nome(t.v(r, "Caso"))
        saida.append({**atual, "parte": parte, "cliente": cliente, "cliente_codigo": cliente_n, "contrato": contrato,
                      "contrato_nome": contrato_nome, "caso": caso, "caso_titulo": caso_titulo,
                      "valor": decimal(t.v(r, "Valor", 1)) if len(t.colunas.get("valor", [])) > 1 else decimal(t.v(r, "Valor")),
                      "nota": inteiro(t.v(r, "Nota"))})
    return saida


def _regras(t: Tabela, o: Origem) -> str:
    base = lambda r: {"cliente": texto(t.v(r, "Nome Cliente")), "contrato": inteiro(t.v(r, "Nº Contrato")),  # noqa: E731
                      "caso": inteiro(t.v(r, "Nº Caso")), "caso_titulo": texto(t.v(r, "Título Caso")),
                      "ativa": norm(t.v(r, "Status da Regra")).startswith("ativ"), "regra": texto(t.v(r, "Regra"))}
    linhas = [r for r in t.linhas if inteiro(t.v(r, "Nº Contrato")) is not None]
    if t.tem("Data de Pagamento"):
        o.regras_fixo += [{**base(r), "valor": decimal(t.v(r, "Valor")) or Decimal(0), "data": data(t.v(r, "Data de Pagamento")),
                           "observacao": texto(t.v(r, "Observação"))} for r in linhas]
        return "regras de cobrança: valor fixo"
    if t.tem("Evento"):
        o.regras_evento += [{**base(r), "valor": decimal(t.v(r, "Valor")) or Decimal(0), "evento": texto(t.v(r, "Evento"))}
                            for r in linhas]
        return "regras de cobrança: por evento"
    if not (t.tem("Data Início da Regra") or t.tem("Nome Tabela de Preço") or t.tem("Intervalo Inicial")):
        raise ArquivoInvalido("aba de regras de cobrança de um tipo que o importador não conhece")
    n_faixas = len(t.colunas.get("intervalo inicial", []))
    for r in linhas:
        faixas = []
        for k in range(n_faixas):
            ini = decimal(t.v(r, "Intervalo Inicial", k))
            if ini is None:
                continue
            faixas.append({"de": ini, "ate": decimal(t.v(r, "Intervalo Final", k)), "percentual": decimal(t.v(r, "Percentual", k)) or Decimal(0),
                           "valor_fixo": decimal(t.v(r, "Valor Fixo", k)) or Decimal(0), "tabela": texto(t.v(r, "Tabela de Preço", k))})
        faixas.sort(key=lambda f: f["de"])
        o.regras_hora.append({**base(r), "tabela": texto(t.v(r, "Nome Tabela de Preço")), "data_inicio": data(t.v(r, "Data Início da Regra")),
                              "data_fim": data(t.v(r, "Data Fim da Regra")), "limite": decimal(t.v(r, "Limite da regra")) or Decimal(0),
                              "faixas": faixas})
    return "regras de cobrança: tabela progressiva / regressiva" if n_faixas else "regras de cobrança: por hora"


LEITORES = {"faturas": ("faturas", _faturas), "contratos": ("contratos", _contratos), "casos": ("casos", _casos),
            "despesas": ("despesas", _despesas)}


ROTULOS = {"faturas": "Faturas", "contratos": "Contratos", "casos": "Casos", "despesas": "Despesas"}


CAMPOS = ("faturas", "contratos", "casos", "despesas", "regras_hora", "regras_fixo", "regras_evento")


def _assinatura(linha: dict) -> str:
    return repr(sorted((k, repr(v)) for k, v in linha.items() if k != "linha"))


def ler_arquivos(arquivos: list[tuple[str, bytes]]) -> Origem:
    """Lê as planilhas (.xls / .xlsx) enviadas. O que não for reconhecido fica listado, sem interromper.

    Vários arquivos do mesmo relatório viram um só. Linha idêntica que se repete ENTRE arquivos entra uma vez (dentro
    do mesmo arquivo, linhas iguais são mantidas: o relatório de faturas pode trazer duas linhas iguais de verdade)."""
    from collections import Counter

    o = Origem()
    vistos: dict[str, Counter] = {c: Counter() for c in CAMPOS}
    for nome, conteudo in sorted(arquivos, key=lambda a: a[0].lower()):
        if not nome.lower().endswith((".xls", ".xlsx")):
            o.nao_reconhecidos.append((nome, "não é planilha .xls nem .xlsx"))
            continue
        try:
            abas = _abas(nome, conteudo)
        except ArquivoInvalido as e:
            o.nao_reconhecidos.append((nome, str(e)))
            continue
        do_arquivo = Origem()
        reconhecidas = []
        for nome_aba, linhas in abas:
            rotulo = f"{nome} › {nome_aba}"
            achado = _reconhecer(linhas)
            if achado is None:
                if any(any(v not in (None, "") for v in linha) for linha in linhas):
                    o.nao_reconhecidos.append((rotulo, "cabeçalhos não correspondem a nenhum relatório conhecido"))
                continue
            tipo, cab = achado
            t = Tabela(linhas[cab], linhas[cab + 1:])
            o.escritorio = o.escritorio or _escritorio(linhas, cab)
            antes = {c: len(getattr(do_arquivo, c)) for c in CAMPOS}
            try:
                if tipo == "regras":
                    descricao = _regras(t, do_arquivo)
                else:
                    campo, leitor = LEITORES[tipo]
                    getattr(do_arquivo, campo).extend(leitor(t))
                    descricao = tipo
            except ArquivoInvalido as e:
                o.nao_reconhecidos.append((rotulo, str(e)))
                continue
            reconhecidas.append((rotulo, descricao, sum(len(getattr(do_arquivo, c)) - antes[c] for c in CAMPOS)))
        repetidas = 0
        for campo in CAMPOS:
            locais: Counter = Counter()
            for linha in getattr(do_arquivo, campo):
                a = _assinatura(linha)
                locais[a] += 1
                if locais[a] > vistos[campo][a]:
                    getattr(o, campo).append(linha)
                else:
                    repetidas += 1
            for a, n in locais.items():
                vistos[campo][a] = max(vistos[campo][a], n)
        o.arquivos += reconhecidas
        if repetidas:
            o.avisos.append(f"{nome}: {repetidas} linha(s) idêntica(s) às de outro arquivo do pacote foram lidas uma vez só.")
    for n, ln in enumerate(o.faturas):
        ln["linha"] = n
    nomes: dict[int, set[str]] = {}
    for c in o.contratos:
        nomes.setdefault(c["numero"], set()).add(chave_nome(c["nome"]))
    for numero, variantes in sorted(nomes.items()):
        if len(variantes) > 1:
            o.avisos.append(f"Contrato {numero} aparece com nomes diferentes nos arquivos: valeu o primeiro.")
    vistos_c: set[int] = set()
    unicos = []
    for c in o.contratos:
        if c["numero"] not in vistos_c:
            vistos_c.add(c["numero"])
            unicos.append(c)
    o.contratos = unicos
    desp: dict[tuple[int, int], dict] = {}
    for d in o.despesas:
        chave = (d["numero"], d["parte"])
        if chave in desp and _assinatura(desp[chave]) != _assinatura(d):
            o.avisos.append(f"Despesa {d['numero']} aparece com dados diferentes nos arquivos: valeu a primeira.")
        desp.setdefault(chave, d)
    o.despesas = list(desp.values())
    return o


def ler_pasta(pasta: Path) -> Origem:
    if not pasta.is_dir():
        raise ArquivoInvalido(f"Pasta não encontrada: {pasta}")
    return ler_arquivos([(p.name, p.read_bytes()) for p in sorted(pasta.iterdir())
                         if p.is_file() and p.suffix.lower() in (".xls", ".xlsx") and not p.name.startswith("~$")])


def pares_csv(bruto: bytes) -> list[tuple[str, str]]:
    """CSV simples de duas colunas separadas por ; (com ou sem cabeçalho): nome;cnpj · cargo;valor_hora."""
    import csv

    try:
        conteudo = bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        conteudo = bruto.decode("cp1252")
    return [(linha[0].strip(), linha[1].strip()) for linha in csv.reader(conteudo.splitlines(), delimiter=";")
            if len(linha) >= 2 and linha[0].strip() and linha[1].strip()]


def ler_csv_pares(arq: Path) -> list[tuple[str, str]]:
    return pares_csv(arq.read_bytes())
