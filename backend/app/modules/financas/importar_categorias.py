"""Importação do plano de categorias e subcategorias do sistema anterior (Financeiro › Categorias).

Lê .xlsx ou .csv e reconhece as colunas pelo cabeçalho (sem ligar para acento e maiúscula, em qualquer ordem):

- **Categoria** (obrigatória), **Subcategoria** (opcional), **Tipo** (despesa/receita; aceita também saída/entrada,
  D/R, débito/crédito; vazio = o tipo da mesma categoria em outra linha, ou o da categoria que já existe com esse
  nome, ou despesa) e **Grupo DRE** (rótulo da DRE, ex.: "Pessoal", "Despesas administrativas", "Receita bruta";
  o que não for reconhecido fica vazio e vira aviso).
- Uma coluna só com os dois níveis ("Categoria > Subcategoria", "Categoria : Subcategoria", "Categoria - Subcategoria"
  ou "Categoria / Subcategoria"). Numa coluna só "Categoria" (sem coluna de subcategoria) valem só ">", "›" e ":",
  porque "-" e "/" aparecem em nomes de categoria ("Água / Luz").
- Plano de contas com código ("3 Despesas", "3.1 Administrativas", "3.1.01 Aluguel", na mesma célula ou numa coluna
  Código/Classificação ao lado de Conta/Nome/Descrição): a linha que tem filhos é categoria; a folha cujo pai é
  categoria é subcategoria dela; a folha sem pai no arquivo é categoria; linha com netos (ex.: "3 Despesas") só
  agrupa e é ignorada. Sem coluna Tipo, o tipo vem do nome do grupo de cima ("Receitas…" = receita).

Só acrescenta: categoria igual = mesmo nome normalizado e mesmo tipo; subcategoria igual = mesmo nome normalizado na
mesma categoria. O que já existe (inclusive desativado) não muda, só ganha o grupo da DRE se estiver sem.
"""

import csv
import io
import re
import unicodedata
from dataclasses import dataclass

from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.financas import planilhas
from app.modules.financas.models import CategoriaFinanceira, GrupoDre, Subcategoria, TipoCategoria


class ArquivoInvalido(ValueError):
    pass


# ---------------------------------------------------------------- normalização e dicionários
def norm_nome(s) -> str:
    """Nome para comparar: sem acento, minúsculo, espaços simples."""
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


def _limpa(s) -> str:
    if s is None:
        return ""
    if isinstance(s, float) and s.is_integer():
        s = int(s)
    return re.sub(r"\s+", " ", str(s)).strip()


_TIPOS = {
    TipoCategoria.despesa: {"despesa", "despesas", "d", "s", "saida", "saidas", "debito", "deb", "pagar", "apagar", "custo", "custos"},
    TipoCategoria.receita: {"receita", "receitas", "r", "e", "c", "entrada", "entradas", "credito", "cred", "receber", "areceber"},
}

_GRUPOS: dict[GrupoDre, set[str]] = {
    GrupoDre.receita_bruta: {"receitabruta", "receitaoperacional", "receitaoperacionalbruta", "receitadeservicos",
                             "receitadehonorarios", "faturamento", "receita", "receitas", "honorarios"},
    GrupoDre.deducoes: {"deducoes", "deducao", "deducoesdareceita", "deducoesdareceitabruta", "deducoesimpostossobrefaturamento",
                        "impostossobrefaturamento", "impostossobreareceita", "impostossobrereceita", "impostossobrevendas",
                        "tributossobrefaturamento", "tributossobrereceita"},
    GrupoDre.outras_receitas: {"outrasreceitas", "outrasreceitasoperacionais", "receitasnaooperacionais", "receitanaooperacional",
                               "receitasfinanceiras", "receitafinanceira"},
    GrupoDre.pessoal: {"pessoal", "despesascompessoal", "despesadepessoal", "despesasdepessoal", "folha", "folhadepagamento",
                       "folhaeencargos", "encargos", "encargossociais"},
    GrupoDre.custos: {"custos", "custo", "custosdosservicos", "custodosservicos", "custosdosservicosprestados", "custosoperacionais",
                      "custosdiretos", "custodireto"},
    GrupoDre.administrativas: {"administrativas", "administrativo", "administrativa", "despesasadministrativas",
                               "despesaadministrativa", "despesasoperacionais", "despesasgerais", "despesasgeraiseadministrativas",
                               "despesasgeraisadministrativas"},
    GrupoDre.financeiras: {"financeiras", "financeiro", "despesasfinanceiras", "despesafinanceira", "resultadofinanceiro"},
    GrupoDre.impostos_lucro: {"impostoslucro", "impostossobreolucro", "impostossobrelucro", "irpjcsll", "irpjecsll", "irpj", "csll",
                              "provisaoirpjcsll", "impostosderenda"},
    GrupoDre.investimentos: {"investimentos", "investimento", "imobilizado", "capex"},
    GrupoDre.retiradas: {"retiradas", "retirada", "prolabore", "distribuicaodelucros", "distribuicaodelucro", "lucrosdistribuidos",
                         "retiradasprolaborelucros", "retiradasdossocios"},
}
_GRUPO_DE = {k: g for g, nomes in _GRUPOS.items() for k in nomes | {planilhas._norm(g.value)}}


def ler_tipo(v) -> TipoCategoria | None | bool:
    """Tipo pela célula: None = vazio; False = não reconhecido."""
    n = planilhas._norm(v)
    if not n:
        return None
    for t, nomes in _TIPOS.items():
        if n in nomes:
            return t
    return False


def ler_grupo(v) -> GrupoDre | None | bool:
    """Grupo da DRE pelo rótulo: None = vazio; False = não reconhecido."""
    n = planilhas._norm(v)
    if not n:
        return None
    return _GRUPO_DE.get(n, False)


# ---------------------------------------------------------------- leitura do arquivo
def ler_arquivo(conteudo: bytes, nome: str) -> list[tuple]:
    ext = (nome or "").rsplit(".", 1)[-1].lower()
    if ext in ("csv", "txt"):
        from app.modules.rpa_nfse.parser_txt import decodificar

        texto, _ = decodificar(conteudo)
        primeira = texto.split("\n", 1)[0]
        sep = max((";", ",", "\t"), key=primeira.count)
        return [tuple(r) for r in csv.reader(io.StringIO(texto), delimiter=sep)]
    if ext == "xls":
        raise ArquivoInvalido("Planilha .xls (Excel antigo) não é aceita: salve como .xlsx ou .csv.")
    try:
        return planilhas.linhas_planilha(conteudo, "Categorias")
    except Exception as e:  # noqa: BLE001
        raise ArquivoInvalido("Não consegui ler a planilha. Envie .xlsx ou .csv (use o modelo).") from e


def colunas(cabecalho: tuple) -> dict[str, int]:
    pos: dict[str, int] = {}
    for i, h in enumerate(cabecalho):
        n = planilhas._norm(h)
        if not n:
            continue
        if n.startswith("sub"):
            k = "subcategoria"
        elif "categ" in n and "sub" in n:
            k = "combinado"
        elif "categ" in n:
            k = "categoria"
        elif "dre" in n or n.startswith("grupo"):
            k = "grupo"
        elif n.startswith("tipo") or n in ("natureza", "receitadespesa", "despesareceita", "entradasaida", "dc", "rd"):
            k = "tipo"
        elif n.startswith(("cod", "classific")) or n == "numero":
            k = "codigo"
        elif n in ("conta", "contas", "nome", "descricao", "planodecontas", "nomedaconta", "descricaodaconta", "contacontabil"):
            k = "nome"
        else:
            continue
        pos.setdefault(k, i)
    return pos


def _achar_cabecalho(linhas: list[tuple]) -> tuple[int, dict[str, int]]:
    for i, row in enumerate(linhas[:15]):
        pos = colunas(row)
        if pos.keys() & {"categoria", "combinado", "nome"}:
            return i, pos
    raise ArquivoInvalido("Não achei a coluna \"Categoria\" no cabeçalho. Use o modelo.")


_CODIGO = re.compile(r"^(\d+(?:\.\d+)*)\.?\s*[-–)]?\s+(\S.*)$")


def _separar(texto: str, amplo: bool) -> tuple[str, str | None]:
    seps = [">", "›", ":"] + ([" / ", " - ", " – "] if amplo else [])
    for s in seps:
        if s in texto:
            a, _, b = texto.partition(s)
            return a.strip(), (b.strip() or None)
    return texto, None


# ---------------------------------------------------------------- interpretação das linhas
@dataclass
class _Entrada:
    linha: int
    categoria: str
    sub: str | None
    tipo: TipoCategoria | None
    grupo: GrupoDre | None


def _entradas(linhas: list[tuple], ignoradas: list[dict], avisos: list[str]) -> list[_Entrada]:
    ini, pos = _achar_cabecalho(linhas)

    def cel(row, k):
        i = pos.get(k)
        return _limpa(row[i]) if i is not None and i < len(row) else ""

    principal = next(k for k in ("categoria", "combinado", "nome") if k in pos)
    amplo = principal != "categoria" or "subcategoria" not in pos
    simples: list[_Entrada] = []
    plano: dict[str, tuple[int, str, TipoCategoria | None, GrupoDre | None]] = {}
    for n, row in enumerate(linhas[ini + 1:], start=ini + 2):
        if not any(_limpa(v) for v in row):
            continue
        texto, sub = cel(row, principal), cel(row, "subcategoria") or None
        tipo = ler_tipo(cel(row, "tipo"))
        if tipo is False:
            ignoradas.append({"linha": n, "motivo": f"Tipo \"{cel(row, 'tipo')}\" não reconhecido (use Despesa ou Receita)"})
            continue
        grupo = ler_grupo(cel(row, "grupo"))
        if grupo is False:
            avisos.append(f"Linha {n}: grupo da DRE \"{cel(row, 'grupo')}\" não reconhecido; a categoria fica sem grupo.")
            grupo = None
        if not texto:
            ignoradas.append({"linha": n, "motivo": "Categoria vazia"})
            continue
        codigo = cel(row, "codigo").rstrip(".")
        if codigo and not re.fullmatch(r"\d+(\.\d+)*", codigo):
            codigo = ""
        if not codigo and not sub:
            m = _CODIGO.match(texto)
            if m:
                codigo, texto = m.group(1), m.group(2).strip()
        if codigo:
            if codigo in plano:
                ignoradas.append({"linha": n, "motivo": f"Código {codigo} repetido no arquivo"})
            else:
                plano[codigo] = (n, texto, tipo, grupo)
            continue
        if not sub and (amplo or principal == "categoria"):
            texto, sub = _separar(texto, amplo)
        if not texto:
            ignoradas.append({"linha": n, "motivo": "Categoria vazia"})
            continue
        simples.append(_Entrada(n, texto, sub, tipo, grupo))
    return sorted(simples + _do_plano(plano, ignoradas), key=lambda e: e.linha)


def _do_plano(plano: dict, ignoradas: list[dict]) -> list[_Entrada]:
    if not plano:
        return []
    prof = {c: c.count(".") for c in plano}
    pai = {c: c.rsplit(".", 1)[0] if "." in c else None for c in plano}
    filhos: dict[str, list[str]] = {}
    for c, p in pai.items():
        if p in plano:
            filhos.setdefault(p, []).append(c)
    tem_netos = {c for c in plano if any(d.startswith(c + ".") and prof[d] >= prof[c] + 2 for d in plano)}

    def tipo_de(c: str) -> TipoCategoria | None:
        """Tipo da própria linha ou do primeiro ancestral que tenha; senão pelo nome do grupo de cima."""
        atual = c
        while atual:
            if atual in plano and plano[atual][2]:
                return plano[atual][2]
            atual = atual.rsplit(".", 1)[0] if "." in atual else None
        atual = c
        while atual:
            if atual in plano:
                nome = norm_nome(plano[atual][1])
                if nome.startswith(("receita", "entrada")):
                    return TipoCategoria.receita
                if nome.startswith(("despesa", "custo", "saida")):
                    return TipoCategoria.despesa
            atual = atual.rsplit(".", 1)[0] if "." in atual else None
        return None

    def grupo_de(c: str) -> GrupoDre | None:
        atual = c
        while atual:
            if atual in plano and plano[atual][3]:
                return plano[atual][3]
            atual = atual.rsplit(".", 1)[0] if "." in atual else None
        return None

    categorias = {c for c in plano if c not in tem_netos and (c in filhos or pai[c] not in plano or pai[c] in tem_netos)}
    out = []
    for c, (n, nome, _, _) in plano.items():
        if c in tem_netos:
            ignoradas.append({"linha": n, "motivo": f"{c} {nome}: grupo do plano de contas (só agrupa as categorias abaixo)"})
        elif c in categorias:
            out.append(_Entrada(n, nome, None, tipo_de(c), grupo_de(c)))
        else:
            p = pai[c]
            out.append(_Entrada(n, plano[p][1], nome, tipo_de(p), grupo_de(p)))
    return out


# ---------------------------------------------------------------- gravação
def importar(db: Session, tenant_id: int, linhas: list[tuple]) -> dict:
    """Cria o que falta (flush, sem commit: quem chama decide gravar ou desfazer) e devolve o resumo com a prévia."""
    ignoradas: list[dict] = []
    avisos: list[str] = []
    if not linhas:
        raise ArquivoInvalido("Planilha vazia.")
    entradas = _entradas(linhas, ignoradas, avisos)

    cats: dict[tuple[str, TipoCategoria], CategoriaFinanceira] = {}
    por_nome: dict[str, set[TipoCategoria]] = {}
    for c in db.scalars(select(CategoriaFinanceira).where(CategoriaFinanceira.tenant_id == tenant_id).order_by(CategoriaFinanceira.id)):
        cats.setdefault((norm_nome(c.nome), c.tipo), c)
        por_nome.setdefault(norm_nome(c.nome), set()).add(c.tipo)
    tipo_no_arquivo: dict[str, TipoCategoria] = {}
    for e in entradas:
        if e.tipo:
            tipo_no_arquivo.setdefault(norm_nome(e.categoria), e.tipo)

    vistos_cat: set[tuple[str, TipoCategoria]] = set()
    itens_cat: dict[tuple[str, TipoCategoria], dict] = {}
    existentes_ids: set[int] = set()
    avisados: set[tuple[str, TipoCategoria]] = set()
    vistos_sub: set[tuple[str, TipoCategoria, str]] = set()
    previa: list[dict] = []
    r = {"categorias_novas": 0, "subcategorias_novas": 0, "ja_existiam": 0, "grupos_preenchidos": 0}

    for e in entradas:
        nc = norm_nome(e.categoria)
        tipo = e.tipo or tipo_no_arquivo.get(nc)
        if not tipo:
            existentes = por_nome.get(nc, set())
            tipo = next(iter(existentes)) if len(existentes) == 1 else TipoCategoria.despesa
        chave = (nc, tipo)
        novo_algo = False
        cat = cats.get(chave)
        if chave not in vistos_cat:
            vistos_cat.add(chave)
            novo_algo = True
            item = {"linha": e.linha, "categoria": cat.nome if cat else e.categoria[:120], "subcategoria": None, "tipo": tipo.value,
                    "grupo_dre": None, "situacao": "existente" if cat else "nova", "inativa": bool(cat and not cat.ativo),
                    "grupo_preenchido": False}
            if cat:
                existentes_ids.add(cat.id)
                r["ja_existiam"] += 1
            else:
                cat = CategoriaFinanceira(tenant_id=tenant_id, nome=e.categoria[:120], tipo=tipo, grupo_dre=e.grupo, ativo=True)
                db.add(cat)
                db.flush()
                cats[chave] = cat
                r["categorias_novas"] += 1
            itens_cat[chave] = item
            previa.append(item)
        if e.grupo and not cat.grupo_dre:
            cat.grupo_dre = e.grupo
            if cat.id in existentes_ids:
                itens_cat[chave]["grupo_preenchido"] = True
                r["grupos_preenchidos"] += 1
        elif e.grupo and cat.grupo_dre != e.grupo and chave not in avisados:
            avisados.add(chave)
            avisos.append(f"Linha {e.linha}: \"{cat.nome}\" fica no grupo da DRE já definido ({cat.grupo_dre.value}); "
                          "o grupo desta linha foi ignorado.")
        if e.sub:
            ns = norm_nome(e.sub)
            if (nc, tipo, ns) not in vistos_sub:
                vistos_sub.add((nc, tipo, ns))
                novo_algo = True
                sub = next((s for s in cat.subcategorias if norm_nome(s.nome) == ns), None)
                previa.append({"linha": e.linha, "categoria": cat.nome, "subcategoria": sub.nome if sub else e.sub[:120],
                               "tipo": tipo.value, "grupo_dre": None, "situacao": "existente" if sub else "nova",
                               "inativa": bool(sub and not sub.ativo), "grupo_preenchido": False})
                if sub:
                    r["ja_existiam"] += 1
                else:
                    db.add(Subcategoria(categoria=cat, nome=e.sub[:120], ativo=True))
                    db.flush()
                    r["subcategorias_novas"] += 1
        if not novo_algo:
            ignoradas.append({"linha": e.linha, "motivo": "Repetida no arquivo"})

    for chave, item in itens_cat.items():
        g = cats[chave].grupo_dre
        item["grupo_dre"] = g.value if g else None
    ignoradas.sort(key=lambda i: i["linha"])
    return {**r, "ignoradas": ignoradas, "avisos": avisos[:100], "previa": previa}


# ---------------------------------------------------------------- modelo
COLUNAS_MODELO = ["Categoria", "Subcategoria", "Tipo (Despesa/Receita)", "Grupo DRE"]


def modelo() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Categorias"
    for i, h in enumerate(COLUNAS_MODELO, start=1):
        c = ws.cell(1, i, h)
        c.fill, c.font = planilhas.CABECALHO, planilhas.FONTE_CAB
        ws.column_dimensions[get_column_letter(i)].width = [34, 34, 24, 30][i - 1]
    ws.append(["Despesas com pessoal", "Salários", "Despesa", "Pessoal"])
    ws.append(["Despesas com pessoal", "Vale-transporte", "Despesa", "Pessoal"])
    ws.append(["Honorários", "Honorários mensais", "Receita", "Receita bruta"])
    ws.freeze_panes = "A2"
    inst = wb.create_sheet("Instruções")
    for linha in [
        "Como preencher (uma subcategoria por linha, a partir da linha 2):",
        "• Categoria: obrigatória. Repita o nome da categoria em cada subcategoria dela.",
        "• Subcategoria: opcional. Linha sem subcategoria cria só a categoria.",
        "• Tipo: Despesa ou Receita (aceita também Saída/Entrada, D/R, Débito/Crédito). Vazio = Despesa.",
        "• Grupo DRE: Receita bruta, Deduções, Outras receitas, Pessoal, Custos, Despesas administrativas,",
        "  Despesas financeiras, IRPJ / CSLL, Investimentos ou Retiradas. Vazio = sem grupo (escolha depois na tela).",
        "• Também aceitamos o plano de contas do sistema anterior com código (ex.: 3.1 Administrativas / 3.1.01 Aluguel)",
        "  ou uma coluna só no formato 'Categoria > Subcategoria'.",
        "• Nada é duplicado nem alterado: o que já existe fica como está (só ganha o grupo da DRE se estiver sem).",
        "• Apague as linhas de exemplo antes de importar.",
    ]:
        inst.append([linha])
    inst.column_dimensions["A"].width = 110
    return planilhas._wb_bytes(wb)
