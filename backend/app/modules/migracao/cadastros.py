"""Cadastros do sistema anterior que vêm com código próprio (categorias, tabelas de preço, profissionais, clientes, áreas, contratos, casos e horas).

    uv run python -m app.modules.migracao.cadastros --escritorio <slug> [--categorias <arq>] [--tabelas <arq>]
        [--profissionais <arq>] [--clientes <arq>] [--areas <arq> [--so-estas-areas]]
        [--contratos <arq> [--sem-emissora]] [--revisores <arq>] [--pagadores <arq>]
        [--casos <arq>] [--horas <arq>]
        [--dry-run]

O código de origem fica em `mig_referencia` (entidades `cargo`, `tabela_preco`, `usuario`, `cliente`, `area`, `contrato`, `caso` e `hora`, chave = código): é por ele
que os próximos arquivos (contratos, casos, horas) acham o registro. Pode rodar de novo: só acrescenta, e nunca troca um valor que o
escritório já tenha definido."""

import argparse
import csv
import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import perfis, tenancy
from app.core.documentos import cpf_valido, documento_valido, so_digitos
from app.core.models import Cargo, Usuario
from app.core.schemas import LOGIN_RE
from app.modules.faturamento import casos as regras_caso
from app.modules.faturamento import contrato_cobranca, listas
from app.modules.faturamento.models import (
    AreaAtuacao,
    Caso,
    Contrato,
    StatusCaso,
    TabelaPreco,
    TabelaPrecoItem,
    Timesheet,
)
from app.modules.migracao.leitura import chave_nome, data, decimal
from app.modules.migracao.models import MigReferencia
from app.modules.rh import service as rh
from app.modules.rpa_nfse.models import Tomador
from app.modules.rpa_nfse.schemas import ContatoIn
from app.modules.rpa_nfse.validator import UFS


class CadastroInvalido(ValueError):
    pass


@dataclass
class Resultado:
    novas: int = 0
    ligadas: int = 0
    iguais: int = 0
    linhas: list[str] = field(default_factory=list)
    ressalvas: list[str] = field(default_factory=list)


def _celulas(conteudo: str) -> list[list[str]]:
    """Todas as linhas (a 1ª é o cabeçalho), separadas por tabulação ou ponto e vírgula."""
    conteudo = conteudo.lstrip("\ufeff").strip()
    primeira = conteudo.splitlines()[0] if conteudo else ""
    return list(csv.reader(io.StringIO(conteudo), delimiter="\t" if "\t" in primeira else ";"))


def ler_categorias(conteudo: str) -> list[tuple[str, str, Decimal | None]]:
    """Linhas `código, nome, valor/hora`, com cabeçalho."""
    linhas = _celulas(conteudo)
    saida: list[tuple[str, str, Decimal | None]] = []
    vistos: set[str] = set()
    nomes: set[str] = set()
    for n, ln in enumerate(linhas[1:], start=2):
        cel = [c.strip() for c in ln]
        if not any(cel):
            continue
        if len(cel) != 3 or not cel[0] or len(cel[1]) < 2:
            raise CadastroInvalido(f"Linha {n}: esperava código, nome e valor.")
        valor = decimal(cel[2]) if cel[2] else None
        if cel[2] and (valor is None or valor < 0):
            raise CadastroInvalido(f"Linha {n}: valor “{cel[2]}” inválido.")
        if cel[0] in vistos or chave_nome(cel[1]) in nomes:
            raise CadastroInvalido(f"Linha {n}: código ou nome repetido ({cel[0]} {cel[1]}).")
        vistos.add(cel[0])
        nomes.add(chave_nome(cel[1]))
        saida.append((cel[0], cel[1][:100], valor))
    if not saida:
        raise CadastroInvalido("Nenhuma categoria no arquivo.")
    return saida


def importar_categorias(db: Session, tenant_id: int, linhas: list[tuple[str, str, Decimal | None]]) -> Resultado:
    """Não dá commit: quem chama decide (na simulação, desfaz)."""
    r = Resultado()
    cargos = list(db.scalars(select(Cargo).where(Cargo.tenant_id == tenant_id).order_by(Cargo.id)))
    por_id = {c.id: c for c in cargos}
    por_nome = {chave_nome(c.nome): c for c in reversed(cargos)}
    refs = {x.chave: x for x in db.scalars(select(MigReferencia).where(MigReferencia.tenant_id == tenant_id,
                                                                     MigReferencia.entidade == "cargo"))}
    ordem = db.scalar(select(func.max(Cargo.ordem)).where(Cargo.tenant_id == tenant_id)) or 0
    for codigo, nome, valor in linhas:
        ref = refs.get(codigo)
        if ref is not None:
            c = por_id.get(ref.registro_id)
            r.iguais += 1
            r.linhas.append(f"{codigo} → {c.nome if c else 'excluída no MayaJus'}: já importada, nada muda")
            continue
        c = por_nome.get(chave_nome(nome))
        if c is None:
            ordem += 1
            c = Cargo(tenant_id=tenant_id, nome=nome, valor_referencia=valor, ordem=ordem, ativo=True)
            db.add(c)
            db.flush()
            r.novas += 1
            r.linhas.append(f"{codigo} → {nome}: criada, referência {valor if valor is not None else 'vazia'}")
        else:
            if c.valor_referencia is None:
                c.valor_referencia = valor
            r.ligadas += 1
            r.linhas.append(f"{codigo} → {c.nome}: já existia, ligada ao código; referência {c.valor_referencia}")
        db.add(MigReferencia(tenant_id=tenant_id, entidade="cargo", chave=codigo, registro_id=c.id,
                             dados={"nome": nome, "valor_hora": str(valor) if valor is not None else None}))
    db.flush()
    return r


@dataclass
class TabelaOrigem:
    codigo: str
    nome: str
    valores: dict[str, Decimal] = field(default_factory=dict)  # nome da categoria → R$/hora

    @property
    def ativa(self) -> bool:
        """O sistema anterior não tinha "desativar": o escritório marcava no nome ("Não utilizar ...")."""
        return not chave_nome(self.nome).startswith("nao utilizar")


def ler_tabelas(conteudo: str) -> list[TabelaOrigem]:
    """Linhas `código da tabela, nome da tabela, categoria, valor/hora, moeda` (1 = real), com cabeçalho."""
    tabelas: dict[str, TabelaOrigem] = {}
    for n, ln in enumerate(_celulas(conteudo)[1:], start=2):
        cel = [c.strip() for c in ln]
        if not any(cel):
            continue
        if len(cel) != 5 or not all(cel):
            raise CadastroInvalido(f"Linha {n}: esperava código, tabela, categoria, valor e moeda.")
        codigo, nome, categoria, bruto, moeda = cel
        valor = decimal(bruto)
        if valor is None or valor < 0:
            raise CadastroInvalido(f"Linha {n}: valor “{bruto}” inválido.")
        if moeda != "1":
            raise CadastroInvalido(f"Linha {n}: moeda {moeda}; o MayaJus só tem tabela em real (1).")
        tab = tabelas.setdefault(codigo, TabelaOrigem(codigo, nome[:150]))
        if tab.nome != nome[:150]:
            raise CadastroInvalido(f"Linha {n}: a tabela {codigo} aparece com dois nomes ({tab.nome} / {nome}).")
        if chave_nome(categoria) in {chave_nome(c) for c in tab.valores}:
            raise CadastroInvalido(f"Linha {n}: categoria {categoria} repetida na tabela {nome}.")
        tab.valores[categoria] = valor
    if not tabelas:
        raise CadastroInvalido("Nenhuma tabela no arquivo.")
    if len({chave_nome(x.nome) for x in tabelas.values()}) != len(tabelas):
        raise CadastroInvalido("Há duas tabelas com o mesmo nome e códigos diferentes.")
    return list(tabelas.values())


def importar_tabelas(db: Session, tenant_id: int, origem: list[TabelaOrigem]) -> Resultado:
    """Não dá commit. Tabela que já existe (mesmo nome) só ganha o código: os valores dela não mudam."""
    r = Resultado()
    cargos = {chave_nome(c.nome): c for c in db.scalars(select(Cargo).where(Cargo.tenant_id == tenant_id).order_by(Cargo.id.desc()))}
    faltam = sorted({c for x in origem for c in x.valores if chave_nome(c) not in cargos})
    if faltam:
        raise CadastroInvalido(f"Categorias que ainda não existem: {', '.join(faltam)}.")
    por_nome = {chave_nome(x.nome): x for x in db.scalars(select(TabelaPreco).where(TabelaPreco.tenant_id == tenant_id)
                                                         .order_by(TabelaPreco.id.desc()))}
    refs = {x.chave for x in db.scalars(select(MigReferencia).where(MigReferencia.tenant_id == tenant_id,
                                                                  MigReferencia.entidade == "tabela_preco"))}
    for o in origem:
        if o.codigo in refs:
            r.iguais += 1
            r.linhas.append(f"{o.codigo} → {o.nome}: já importada, nada muda")
            continue
        tab = por_nome.get(chave_nome(o.nome))
        if tab is None:
            tab = TabelaPreco(tenant_id=tenant_id, nome=o.nome, ativo=o.ativa)
            tab.itens = [TabelaPrecoItem(cargo_id=cargos[chave_nome(c)].id, valor_hora=v) for c, v in o.valores.items()]
            db.add(tab)
            db.flush()
            r.novas += 1
            r.linhas.append(f"{o.codigo} → {o.nome}: criada com {len(o.valores)} categorias{'' if o.ativa else ' (desativada)'}")
        else:
            r.ligadas += 1
            r.linhas.append(f"{o.codigo} → {tab.nome}: já existia, ligada ao código; valores não foram alterados")
        dados = {"nome": o.nome, "valores": {c: str(v) for c, v in o.valores.items()}}
        db.add(MigReferencia(tenant_id=tenant_id, entidade="tabela_preco", chave=o.codigo, registro_id=tab.id, dados=dados))
    db.flush()
    return r


# ---------------------------------------------------------------- profissionais
COLUNAS_PROFISSIONAL = ["cdfuncionario", "categoria do profissional", "dsnome", "dslogradouro", "dsnumerologradouro", "dsbairro", "dscidade",
                        "dsestado", "dscep", "dsemail", "dscpf", "dsrg", "dtnascimento", "dscargo", "dtadmissao", "dtdemissao",
                        "dscomplemento", "dsoab", "isativo"]


@dataclass
class ProfissionalOrigem:
    codigo: str
    nome: str
    categoria: str
    ativo: bool
    email: str | None
    cpf: str | None
    oab: str | None
    admissao: date | None
    demissao: date | None
    nascimento: date | None
    rg: str | None
    cargo: str | None
    endereco: dict[str, str | None]
    ressalvas: list[str] = field(default_factory=list)


def _oab(bruto: str) -> str | None:
    """"224.338", "477.293 SP", "SP123456" → "SP 224.338", o formato do cadastro. Sem UF na origem = SP."""
    num, uf = so_digitos(bruto), re.sub(r"[^A-Za-z]", "", bruto).upper()
    return f"{uf if len(uf) == 2 else 'SP'} {int(num):,}".replace(",", ".") if num else None


def ler_profissionais(conteudo: str) -> list[ProfissionalOrigem]:
    """A exportação come o zero da frente do CPF e do CEP: aqui ele volta (e o CPF é conferido pelo dígito)."""
    linhas = _celulas(conteudo)
    cab = [chave_nome(c) for c in linhas[0]] if linhas else []
    if falta := [c for c in COLUNAS_PROFISSIONAL if c not in cab]:
        raise CadastroInvalido(f"Faltam colunas: {', '.join(falta)}.")
    saida: list[ProfissionalOrigem] = []
    vistos: set[str] = set()
    for n, ln in enumerate(linhas[1:], start=2):
        if not any(c.strip() for c in ln):
            continue
        if len(ln) != len(cab):
            raise CadastroInvalido(f"Linha {n}: {len(ln)} colunas, o cabeçalho tem {len(cab)}.")
        x = {k: " ".join(v.split()) for k, v in zip(cab, ln, strict=True)}
        codigo, nome = x["cdfuncionario"], x["dsnome"]
        if not codigo or len(nome) < 2 or codigo in vistos or x["isativo"] not in ("0", "1"):
            raise CadastroInvalido(f"Linha {n}: código (vazio ou repetido), nome ou isAtivo inválido.")
        vistos.add(codigo)
        avisos = []
        datas = {}
        for k in ("dtnascimento", "dtadmissao", "dtdemissao"):
            datas[k] = data(x[k][:10]) if x[k] else None
            if x[k] and datas[k] is None:
                raise CadastroInvalido(f"Linha {n}: data “{x[k]}” inválida.")
        cpf = so_digitos(x["dscpf"]).zfill(11) if x["dscpf"] else None
        if cpf and not cpf_valido(cpf):
            avisos.append(f"CPF {x['dscpf']} não confere (dígito verificador): ficou vazio")
            cpf = None
        cep = so_digitos(x["dscep"])
        if cep and len(cep) not in (7, 8):
            avisos.append(f"CEP {x['dscep']} incompleto: ficou vazio")
            cep = ""
        email = x["dsemail"].lower() or None
        if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            avisos.append(f"e-mail {email} inválido: ficou sem e-mail")
            email = None
        cidade = "São Paulo" if chave_nome(x["dscidade"]) == "sao paulo" else x["dscidade"]
        saida.append(ProfissionalOrigem(
            codigo=codigo, nome=nome[:150], categoria=x["categoria do profissional"], ativo=x["isativo"] == "1", email=email, cpf=cpf,
            oab=_oab(x["dsoab"]), admissao=datas["dtadmissao"], demissao=datas["dtdemissao"], nascimento=datas["dtnascimento"],
            rg=x["dsrg"].replace(",", ".")[:20] or None, cargo=x["dscargo"][:160] or None, ressalvas=avisos,
            endereco={"cep": cep.zfill(8) if cep else None, "logradouro": x["dslogradouro"][:150] or None,
                      "numero_endereco": x["dsnumerologradouro"][:10] or None, "complemento": x["dscomplemento"][:60] or None,
                      "bairro": x["dsbairro"][:80] or None, "cidade": cidade[:80] or None, "uf": x["dsestado"].upper()[:2] or None}))
    if not saida:
        raise CadastroInvalido("Nenhum profissional no arquivo.")
    cpfs = [x.cpf for x in saida if x.cpf]
    if repetidos := {c for c in cpfs if cpfs.count(c) > 1}:
        raise CadastroInvalido(f"CPF repetido: {', '.join(x.codigo for x in saida if x.cpf in repetidos)}.")
    return saida


def _em_uso_em_outro_escritorio(chaves: list[str | None]) -> set[str]:
    """No endereço principal o login (ou o e-mail) diz o escritório: não pode repetir entre escritórios."""
    esc = tenancy.atual() if tenancy.multi() else None
    if esc is None:
        return set()
    from app.controle import service as controle

    return set(controle.chaves_em_uso([c for c in chaves if c], exceto_slug=esc.slug))


def importar_profissionais(db: Session, tenant_id: int, origem: list[ProfissionalOrigem]) -> Resultado:
    """Não dá commit. Todos entram SEM acesso ao sistema (nenhum convite sai): quem libera é o escritório. Quem já está
    cadastrado (CPF, e-mail ou nome) só ganha o código e o que estava vazio; acesso, perfil e situação não mudam.
    O login de quem está ativo é o começo do e-mail e já fica reservado para quando o acesso for liberado."""
    r = Resultado()
    cargos = {chave_nome(c.nome): c for c in db.scalars(select(Cargo).where(Cargo.tenant_id == tenant_id).order_by(Cargo.id.desc()))}
    if faltam := sorted({x.categoria for x in origem if chave_nome(x.categoria) not in cargos}):
        raise CadastroInvalido(f"Categorias que ainda não existem: {', '.join(faltam)}.")
    refs = {x.chave: x for x in db.scalars(select(MigReferencia).where(MigReferencia.tenant_id == tenant_id,
                                                                     MigReferencia.entidade == "usuario"))}
    todos = [u for u in db.scalars(select(Usuario).where(Usuario.tenant_id == tenant_id).order_by(Usuario.id)) if not u.equipe_mayacorp]
    emails = {e.lower() for e in db.scalars(select(Usuario.email))}
    logins = {x for x in db.scalars(select(Usuario.login)) if x}
    fora = _em_uso_em_outro_escritorio([k for o in origem if o.email for k in (o.email, o.email.split("@")[0])])

    def login_de(o: ProfissionalOrigem) -> str | None:
        login = o.email.split("@")[0] if o.email and o.ativo else None
        if not login:
            return None
        if login in logins or login in fora or not re.match(LOGIN_RE, login):
            motivo = "já é usado em outro escritório do MayaJus" if login in fora else "já está em uso ou não é válido"
            r.ressalvas.append(f"{o.codigo} {o.nome}: o login {login} {motivo}; ficou sem login (entra pelo e-mail)")
            return None
        logins.add(login)
        return login

    visualizador = perfis.garantir_padrao(db, tenant_id)["Visualizador"]
    # e-mail é único no sistema: se duas pessoas usam o mesmo, fica com quem está ativo
    for o in sorted(origem, key=lambda x: not x.ativo):
        if o.codigo in refs:
            r.iguais += 1
            r.linhas.append(f"{o.codigo} → {o.nome}: já importado, nada muda")
            continue
        for aviso in o.ressalvas:
            r.ressalvas.append(f"{o.codigo} {o.nome}: {aviso}")
        u = (next((x for x in todos if o.cpf and x.cpf == o.cpf), None) or next((x for x in todos if o.email and x.email == o.email), None)
             or next((x for x in todos if chave_nome(x.nome) == chave_nome(o.nome)), None))
        # o e-mail é de outra pessoa deste mesmo arquivo (já importada): não é a mesma pessoa
        if u is not None and any(x.registro_id == u.id for x in refs.values()):
            u = None
        cargo = cargos[chave_nome(o.categoria)]
        if u is None:
            email = o.email
            if not email or email in emails or email in fora:
                if email:
                    r.ressalvas.append(f"{o.codigo} {o.nome}: o e-mail {email} já é de outra pessoa; entrou sem e-mail")
                email = (f"{chave_nome(o.nome).replace(' ', '.')[:40]}."
                         f"{hashlib.sha256(f'{tenant_id}:{o.codigo}'.encode()).hexdigest()[:6]}@sem-email.mayajus.com.br")
            emails.add(email)
            u = Usuario(tenant_id=tenant_id, nome=o.nome, email=email, login=login_de(o) if email == o.email else None, acesso_sistema=False, ativo=o.ativo, convite_pendente=False,
                        senha_hash=None, preferencias={}, cargo_id=cargo.id, cpf=o.cpf, oab=o.oab, data_admissao=o.admissao, **o.endereco)
            perfis.aplicar(u, visualizador)
            db.add(u)
            db.flush()
            r.novas += 1
            r.linhas.append(f"{o.codigo} → {o.nome}: {cargo.nome}, {'ativo' if o.ativo else 'inativo'}{f', login {u.login}' if u.login else ''}")
        else:
            for k, v in {"cargo_id": cargo.id, "cpf": o.cpf, "oab": o.oab, "data_admissao": o.admissao}.items():
                if getattr(u, k) is None:
                    setattr(u, k, v)
            if not u.login and u.email == o.email:
                u.login = login_de(o)
            if not u.logradouro:
                for k, v in o.endereco.items():
                    setattr(u, k, v)
            r.ligadas += 1
            r.linhas.append(f"{o.codigo} → {u.nome} (já cadastrado, na origem {o.nome}): ligado ao código, só o que estava vazio foi preenchido")
        f = rh.ficha(db, u)
        for k, v in {"rg": o.rg, "data_nascimento": o.nascimento, "data_demissao": o.demissao, "cargo_documentos": o.cargo}.items():
            if getattr(f, k) is None:
                setattr(f, k, v)
        dados = {"nome": o.nome, "email": o.email}
        ref = MigReferencia(tenant_id=tenant_id, entidade="usuario", chave=o.codigo, registro_id=u.id, dados=dados)
        refs[o.codigo] = ref
        db.add(ref)
        # e pelo nome: é como casos e despesas citam a pessoa (ver importar._usuarios)
        if chave_nome(o.nome) not in refs:
            refs[chave_nome(o.nome)] = MigReferencia(tenant_id=tenant_id, entidade="usuario", chave=chave_nome(o.nome), registro_id=u.id)
            db.add(refs[chave_nome(o.nome)])
    db.flush()
    return r


# ---------------------------------------------------------------- clientes
COLUNAS_CLIENTE = ["situacao", "tipo", "grupo", "cdcliente", "nome", "cpf", "cnpj", "endereco", "bairro", "cidade", "estado", "cep",
                   "pais", "telefone", "contato", "e mail"]
# erros de digitação da origem em que só existe uma leitura possível
_CIDADES = {"sao paulo9": "São Paulo", "sao paulo sp": "São Paulo", "sao paulo": "São Paulo", "barueiri": "Barueri",
            "riberao preto": "Ribeirão Preto"}


@dataclass
class ClienteOrigem:
    codigo: str | None  # None = a origem não trouxe (#N/D)
    nome: str
    tipo: str
    ativo: bool
    doc: str | None
    endereco: dict[str, str | None]
    contatos: list[dict] = field(default_factory=list)
    origem: dict = field(default_factory=dict)  # os valores como vieram
    ressalvas: list[str] = field(default_factory=list)


def _vazio(v: str) -> str:
    """"[SEM BAIRRO]", "[Sem Grupo]", "[Sem CNPJ]": a origem escreve isso no lugar do campo vazio."""
    return "" if re.fullmatch(r"\[\s*sem\b.*\]", v, re.I) else v


def _endereco_cliente(x: dict[str, str], avisos: list[str]) -> dict[str, str | None]:
    """"Av X, 900, Conj 31 e 32" → logradouro, número e complemento."""
    partes = [p.strip() for p in _vazio(x["endereco"]).split(",") if p.strip()]
    pos = next((i for i, p in enumerate(partes) if i and re.fullmatch(r"[\d.]+|s/?n[º°]?", p, re.I)), None)
    if pos is None:
        rua, numero, compl = ", ".join(partes), "", ""
        if rua:
            avisos.append(f"endereço “{rua}” sem número")
    else:
        rua, numero, compl = ", ".join(partes[:pos]), partes[pos], ", ".join(partes[pos + 1:])
    if len(compl) > 60:
        avisos.append(f"complemento cortado em 60 letras: {compl}")
    cidade = _vazio(x["cidade"])
    cidade = _CIDADES.get(chave_nome(cidade), cidade)
    uf = _vazio(x["estado"])
    uf = "SP" if chave_nome(uf) == "sao paulo" else uf.upper()
    if cidade == "São Paulo" and uf != "SP":
        if uf:
            avisos.append(f"estado {uf} trocado por SP (a cidade é São Paulo)")
        uf = "SP"
    if uf and uf not in UFS:
        avisos.append(f"estado {uf} não é do Brasil: ficou vazio")
        uf = ""
    cep = so_digitos(_vazio(x["cep"]))
    if not cep:
        avisos.append("sem CEP")
    elif len(cep) != 8 or cep < "01000000":
        avisos.append(f"CEP {x['cep']} não existe: ficou vazio")
        cep = ""
    return {"cep": cep or None, "logradouro": rua[:150] or None, "numero": numero[:10] or None, "complemento": compl[:60] or None,
            "bairro": _vazio(x["bairro"])[:80] or None, "cidade": cidade[:80] or None, "uf": uf or None}


def _contato_cliente(x: dict[str, str], avisos: list[str]) -> dict | None:
    """A pessoa de contato da linha, no formato do cadastro. O telefone vem sem DDD e fica como veio."""
    nome, fone, bruto = _vazio(x["contato"]), so_digitos(_vazio(x["telefone"])), _vazio(x["e mail"])
    if not (nome or fone or bruto):
        return None
    email = re.sub(r"\.com\.b$", ".com.br", bruto.lower().strip(" .,;<>")) or None
    if fone and len(fone) < 8:
        avisos.append(f"telefone {fone} incompleto: ficou só no contato")
    celular = len(fone) in (9, 11) and fone[-9] == "9"
    fones = {"telefone": None if celular else fone or None, "celular": fone if celular else None}
    nome = (nome if len(nome) > 1 else email or "Contato")[:150]
    try:
        contato = ContatoIn(nome=nome, email=email, **fones)
    except ValidationError:  # o mesmo critério da tela
        avisos.append(f"e-mail “{bruto}” inválido: ficou só na observação do contato")
        contato = ContatoIn(nome=nome, observacao=f"E-mail no sistema anterior: {bruto}"[:300], **fones)
    else:
        if email and email != bruto.lower():
            avisos.append(f"e-mail “{bruto}” corrigido para {email}")
    return contato.model_dump(mode="json")


def ler_clientes(conteudo: str) -> list[ClienteOrigem]:
    """Uma linha por contato: o cliente é um só por `cdCliente`, e cada linha repetida é mais um contato dele."""
    linhas = _celulas(conteudo)
    cab = [chave_nome(c) for c in linhas[0]] if linhas else []
    if falta := [c for c in COLUNAS_CLIENTE if c not in cab]:
        raise CadastroInvalido(f"Faltam colunas: {', '.join(falta)}.")
    clientes: dict[str, ClienteOrigem] = {}
    for n, ln in enumerate(linhas[1:], start=2):
        if not any(c.strip() for c in ln):
            continue
        if len(ln) != len(cab):
            raise CadastroInvalido(f"Linha {n}: {len(ln)} colunas, o cabeçalho tem {len(cab)}.")
        x = {k: " ".join(v.split()) for k, v in zip(cab, ln, strict=True)}
        codigo, nome, tipo, situacao = x["cdcliente"], x["nome"], x["tipo"].upper(), chave_nome(x["situacao"])
        if len(nome) < 2 or tipo not in ("PF", "PJ") or situacao not in ("ativo", "inativo"):
            raise CadastroInvalido(f"Linha {n}: nome, tipo ou situação inválido.")
        doc = so_digitos(_vazio(x["cpf" if tipo == "PF" else "cnpj"]))
        if doc and (len(doc) != (11 if tipo == "PF" else 14) or not documento_valido(doc)):
            raise CadastroInvalido(f"Linha {n}: documento {doc} de {nome} não confere.")
        if not codigo.isdigit():
            codigo = ""
        chave = codigo or doc or f"nome:{chave_nome(nome)}"
        c = clientes.get(chave)
        if c is None:
            avisos: list[str] = [] if doc else [f"sem {'CPF' if tipo == 'PF' else 'CNPJ'}"]
            if not codigo:
                avisos.append(f"a origem não trouxe o código ({x['cdcliente'] or 'vazio'})")
            c = clientes[chave] = ClienteOrigem(codigo=codigo or None, nome=nome[:200], tipo=tipo, ativo=situacao == "ativo", doc=doc or None,
                                                endereco=_endereco_cliente(x, avisos), ressalvas=avisos,
                                                origem={k: x[k] for k in ("grupo", "endereco", "bairro", "cidade", "estado", "cep", "pais")})
        elif (chave_nome(c.nome), c.tipo, c.ativo, c.doc or "") != (chave_nome(nome), tipo, situacao == "ativo", doc):
            raise CadastroInvalido(f"Linha {n}: o cliente {codigo} aparece com nome, documento ou situação diferentes.")
        elif any(chave_nome(c.origem[k]) != chave_nome(x[k]) for k in ("endereco", "cep")):
            c.ressalvas.append(f"outro endereço numa linha repetida (ficou o primeiro): {x['endereco']}")
        contato = _contato_cliente(x, c.ressalvas)
        if contato and contato not in c.contatos:
            c.contatos.append(contato)
    if not clientes:
        raise CadastroInvalido("Nenhum cliente no arquivo.")
    docs = [c.doc for c in clientes.values() if c.doc]
    if repetidos := {d for d in docs if docs.count(d) > 1}:
        raise CadastroInvalido(f"Mesmo documento em códigos diferentes: {', '.join(c.codigo or c.nome for c in clientes.values() if c.doc in repetidos)}.")
    return list(clientes.values())


def importar_clientes(db: Session, tenant_id: int, origem: list[ClienteOrigem]) -> Resultado:
    """Não dá commit. Guarda o `cdCliente` e também o documento (ou nome), que é como faturas e casos citam o cliente
    (ver importar._clientes). Quem já está cadastrado só ganha o código, o que estava vazio e os contatos que faltam."""
    r = Resultado()
    refs = {x.chave: x for x in db.scalars(select(MigReferencia).where(MigReferencia.tenant_id == tenant_id,
                                                                     MigReferencia.entidade == "cliente"))}
    todos = list(db.scalars(select(Tomador).where(Tomador.tenant_id == tenant_id).order_by(Tomador.id)))
    por_doc = {t.cpf_cnpj: t for t in todos if t.cpf_cnpj}
    por_nome = {chave_nome(t.nome): t for t in reversed(todos) if not t.eh_prospect}
    for o in origem:
        ident = o.doc or f"nome:{chave_nome(o.nome)}"
        quem = f"{o.codigo or 'sem código'} → {o.nome}"
        if (o.codigo or ident) in refs:
            r.iguais += 1
            r.linhas.append(f"{quem}: já importado, nada muda")
            continue
        r.ressalvas += [f"{o.codigo or 'sem código'} {o.nome}: {a}" for a in o.ressalvas]
        t = por_doc.get(o.doc) if o.doc else None
        if t is None:
            t = por_nome.get(chave_nome(o.nome))
            if t is not None and o.doc and t.cpf_cnpj:  # mesmo nome, outro documento: é outro cliente
                t = None
        if t is not None and t.eh_prospect:
            from app.modules.crm import service as crm

            crm.converter_automatico(db, t, "migração do sistema anterior")
        # o e-mail do cliente é para onde vão fatura e nota: só o do 1º contato; os outros ficam nos contatos
        emails = [c["email"] for c in o.contatos if c["email"]][:1]
        fone = next((n for c in o.contatos if len(n := c["telefone"] or c["celular"] or "") >= 8), None)
        fones = [{"numero": fone, "tipo": "celular" if len(fone) in (9, 11) else "comercial", "ramal": None, "descricao": None}] if fone else []
        if t is None:
            obs = [f"Grupo no sistema anterior: {o.origem['grupo']}"] if _vazio(o.origem["grupo"]) else []
            if o.endereco["cidade"] and not o.endereco["uf"]:  # fora do Brasil: estado e código postal não cabem no cadastro
                obs.append("Endereço no sistema anterior: " + ", ".join(v for k, v in o.origem.items() if k != "grupo" and _vazio(v)))
            t = Tomador(tenant_id=tenant_id, tipo=o.tipo, nome=o.nome, cpf_cnpj=o.doc, ativo=o.ativo, emails=emails, telefone=fone, telefones=fones,
                        enderecos=[], contatos=[{**c, "principal": i == 0} for i, c in enumerate(o.contatos)], observacoes="\n".join(obs) or None, **o.endereco)
            db.add(t)
            db.flush()
            r.novas += 1
            r.linhas.append(f"{quem}: {o.tipo}, {'ativo' if o.ativo else 'inativo'}, {len(o.contatos)} contato(s)")
        else:
            if not t.cpf_cnpj:
                t.cpf_cnpj = o.doc
            if not t.logradouro:
                for k, v in o.endereco.items():
                    setattr(t, k, v)
            t.emails = t.emails or emails
            if not t.telefone and fone:
                t.telefone, t.telefones = fone, fones
            tem = {chave_nome(c.get("nome")) for c in t.contatos or []}
            novos = [c for c in o.contatos if chave_nome(c["nome"]) not in tem]
            t.contatos = [*(t.contatos or []), *({**c, "principal": not tem and i == 0} for i, c in enumerate(novos))]
            r.ligadas += 1
            r.linhas.append(f"{quem}: já cadastrado ({t.nome}), ligado ao código; só o que estava vazio foi preenchido")
        for chave in filter(None, (o.codigo, ident)):
            if chave not in refs:
                refs[chave] = MigReferencia(tenant_id=tenant_id, entidade="cliente", chave=chave[:160], registro_id=t.id,
                                            dados={"nome": o.nome, "codigo": o.codigo, **o.origem})
                db.add(refs[chave])
    db.flush()
    return r


# ---------------------------------------------------------------- áreas de atuação
def ler_areas(conteudo: str) -> list[tuple[str, str]]:
    """Linhas `código, nome`, com cabeçalho. O mesmo nome pode vir em dois códigos: é uma área só."""
    saida: list[tuple[str, str]] = []
    for n, ln in enumerate(_celulas(conteudo)[1:], start=2):
        cel = [" ".join(c.split()) for c in ln]
        if not any(cel):
            continue
        if len(cel) != 2 or not cel[0] or len(cel[1]) < 2 or cel[0] in {c for c, _ in saida}:
            raise CadastroInvalido(f"Linha {n}: esperava código (sem repetir) e nome.")
        saida.append((cel[0], cel[1][:100]))
    if not saida:
        raise CadastroInvalido("Nenhuma área no arquivo.")
    return saida


def importar_areas(db: Session, tenant_id: int, linhas: list[tuple[str, str]], so_estas: bool = False) -> Resultado:
    """Não dá commit. `so_estas`: as áreas que não estão na lista são desativadas (nada é excluído)."""
    r = Resultado()
    listas.garantir_seeds(db, tenant_id)
    areas = list(db.scalars(select(AreaAtuacao).where(AreaAtuacao.tenant_id == tenant_id).order_by(AreaAtuacao.id)))
    por_nome = {listas.slug(a.nome): a for a in reversed(areas)}
    refs = {x.chave: x for x in db.scalars(select(MigReferencia).where(MigReferencia.tenant_id == tenant_id,
                                                                     MigReferencia.entidade == "area"))}
    ordem = max((a.ordem for a in areas), default=0)
    ficam: set[int] = set()
    for codigo, nome in linhas:
        if codigo in refs:
            ficam.add(refs[codigo].registro_id)
            r.iguais += 1
            r.linhas.append(f"{codigo} → {nome}: já importada, nada muda")
            continue
        a = por_nome.get(listas.slug(nome))
        if a is None:
            ordem += 1
            a = por_nome[listas.slug(nome)] = AreaAtuacao(tenant_id=tenant_id, nome=nome, ordem=ordem, ativo=True)
            db.add(a)
            db.flush()
            r.novas += 1
            r.linhas.append(f"{codigo} → {nome}: criada")
        else:
            r.ligadas += 1
            r.linhas.append(f"{codigo} → {a.nome}: já existia, ligada ao código")
        ficam.add(a.id)
        refs[codigo] = MigReferencia(tenant_id=tenant_id, entidade="area", chave=codigo, registro_id=a.id, dados={"nome": nome})
        db.add(refs[codigo])
    if so_estas:
        for a in areas:
            if a.id in ficam:
                continue
            a.ativo = False
            r.linhas.append(f"fora da lista: {a.nome}, desativada")
    db.flush()
    return r


# ---------------------------------------------------------------- contratos
COLUNAS_CONTRATO = ["cdcontrato", "cdcliente", "dstitulo", "dsobservacao", "cdsituacaocontrato", "dtinicio", "dtencerramento",
                    "cdmodelonotaconfiguracao", "cdfuncionarioresponsavel", "cdempresafaturamento"]


@dataclass
class ContratoOrigem:
    numero: int
    cliente: str
    nome: str
    ativo: bool
    inicio: date | None
    fim: date | None
    observacao: str | None
    responsavel: str
    emissora: str
    modelo_nota: str


def ler_contratos(conteudo: str) -> list[ContratoOrigem]:
    """Situação 1 = ativo, 3 = encerrado."""
    linhas = _celulas(conteudo)
    cab = [chave_nome(c) for c in linhas[0]] if linhas else []
    if falta := [c for c in COLUNAS_CONTRATO if c not in cab]:
        raise CadastroInvalido(f"Faltam colunas: {', '.join(falta)}.")
    saida: dict[int, ContratoOrigem] = {}
    for n, ln in enumerate(linhas[1:], start=2):
        if not any(c.strip() for c in ln):
            continue
        if len(ln) != len(cab):
            raise CadastroInvalido(f"Linha {n}: {len(ln)} colunas, o cabeçalho tem {len(cab)}.")
        x = {k: "" if v.strip().upper() in ("NULL", "NONE") else " ".join(v.split()) for k, v in zip(cab, ln, strict=True)}
        if not x["cdcontrato"].isdigit() or int(x["cdcontrato"]) in saida or not x["dstitulo"] or x["cdsituacaocontrato"] not in ("1", "3"):
            raise CadastroInvalido(f"Linha {n}: código (vazio ou repetido), título ou situação inválida.")
        datas = {k: data(x[k][:10]) if x[k] else None for k in ("dtinicio", "dtencerramento")}
        if any(x[k] and datas[k] is None for k in datas):
            raise CadastroInvalido(f"Linha {n}: data inválida.")
        saida[int(x["cdcontrato"])] = ContratoOrigem(
            numero=int(x["cdcontrato"]), cliente=x["cdcliente"], nome=x["dstitulo"][:200], ativo=x["cdsituacaocontrato"] == "1",
            inicio=datas["dtinicio"], fim=datas["dtencerramento"], observacao=x["dsobservacao"] or None,
            responsavel=x["cdfuncionarioresponsavel"], emissora=x["cdempresafaturamento"], modelo_nota=x["cdmodelonotaconfiguracao"])
    if not saida:
        raise CadastroInvalido("Nenhum contrato no arquivo.")
    return list(saida.values())


def importar_contratos(db: Session, tenant_id: int, origem: list[ContratoOrigem], com_emissora: bool = True) -> Resultado:
    """Não dá commit. O contrato fica com o número de origem (a mesma referência de importar._contratos). Cliente,
    responsável (revisor do contrato, só se estiver ativo) e empresa emissora são achados pelo código. Rodar de novo
    traz o que faltou e preenche a emissora que ainda estiver vazia. O modelo da nota é do cliente: fica só em `dados`."""
    r = Resultado()
    refs = {(x.entidade, x.chave): x.registro_id for x in db.scalars(select(MigReferencia).where(
        MigReferencia.tenant_id == tenant_id, MigReferencia.entidade.in_(("cliente", "usuario", "emissora", "contrato"))))}
    ativos = set(db.scalars(select(Usuario.id).where(Usuario.tenant_id == tenant_id, Usuario.ativo)))
    usados = set(db.scalars(select(Contrato.numero).where(Contrato.tenant_id == tenant_id)))
    for o in origem:
        quem = f"{o.numero} → {o.nome}"
        emissora = refs.get(("emissora", o.emissora)) if com_emissora else None
        if com_emissora and o.emissora and emissora is None:
            r.ressalvas.append(f"{quem}: empresa emissora {o.emissora} não cadastrada; ficou vazia")
        if (ja := refs.get(("contrato", str(o.numero)))) is not None:
            k = db.get(Contrato, ja)
            if k is not None and k.emissora_id is None and emissora:
                k.emissora_id = emissora
                r.ligadas += 1
                r.linhas.append(f"{quem}: já importado, recebeu a empresa emissora")
            else:
                r.iguais += 1
            continue
        cliente = refs.get(("cliente", o.cliente))
        if cliente is None:
            r.ressalvas.append(f"{quem}: cliente {o.cliente} não cadastrado; contrato NÃO importado")
            continue
        if o.numero in usados:
            r.ressalvas.append(f"{quem}: já existe um contrato com este número; NÃO importado")
            continue
        revisor = refs.get(("usuario", o.responsavel))
        if revisor not in ativos:
            if o.responsavel:
                r.ressalvas.append(f"{quem}: responsável {o.responsavel} {'inativo' if revisor else 'não cadastrado'}; ficou sem responsável")
            revisor = None
        k = Contrato(tenant_id=tenant_id, numero=o.numero, tomador_id=cliente, nome=o.nome, data_inicio=o.inicio, data_fim=o.fim, ativo=o.ativo,
                     observacao=o.observacao, emissora_id=emissora, revisor_id=revisor)
        db.add(k)
        db.flush()
        db.add(MigReferencia(tenant_id=tenant_id, entidade="contrato", chave=str(o.numero), registro_id=k.id,
                             dados={"cliente": o.cliente, "responsavel": o.responsavel, "emissora": o.emissora, "modelo_nota": o.modelo_nota}))
        r.novas += 1
        r.linhas.append(f"{quem}: {'ativo' if o.ativo else 'encerrado'}")
    db.flush()
    return r


# ---------------------------------------------------------------- revisores do contrato
def ler_revisores(conteudo: str) -> dict[str, list[str]]:
    """Contrato → revisores, na ordem do cadastro (cdContratoRevisor), sem repetir."""
    linhas = _celulas(conteudo)
    cab = [chave_nome(c) for c in linhas[0]] if linhas else []
    if cab[:3] != ["cdcontratorevisor", "cdcontrato", "cdfuncionario"]:
        raise CadastroInvalido("Esperava as colunas cdContratoRevisor, cdContrato e cdFuncionario.")
    regs = [[c.strip() for c in ln[:3]] for ln in linhas[1:] if any(c.strip() for c in ln)]
    if ruim := next((x for x in regs if len(x) != 3 or not all(c.isdigit() for c in x)), None):
        raise CadastroInvalido(f"Linha inválida: {ruim}.")
    saida: dict[str, list[str]] = {}
    for _, contrato, pessoa in sorted(regs, key=lambda x: int(x[0])):
        lista = saida.setdefault(contrato, [])
        if pessoa not in lista:
            lista.append(pessoa)
    if not saida:
        raise CadastroInvalido("Nenhum revisor no arquivo.")
    return saida


def importar_revisores(db: Session, tenant_id: int, origem: dict[str, list[str]]) -> Resultado:
    """Não dá commit. O principal é o responsável que o contrato já tinha, se ele estiver entre os revisores; senão, o
    1º da lista. Inativo não vira revisor. Contrato que já tem mais de um revisor não muda."""
    r = Resultado()
    refs = {(x.entidade, x.chave): x.registro_id for x in db.scalars(select(MigReferencia).where(
        MigReferencia.tenant_id == tenant_id, MigReferencia.entidade.in_(("usuario", "contrato"))))}
    ativos = set(db.scalars(select(Usuario.id).where(Usuario.tenant_id == tenant_id, Usuario.ativo)))
    contratos = {c.id: c for c in db.scalars(select(Contrato).where(Contrato.tenant_id == tenant_id))}
    for codigo, pessoas in origem.items():
        c = contratos.get(refs.get(("contrato", codigo), 0))
        if c is None:
            r.ressalvas.append(f"contrato {codigo} não importado: revisores {', '.join(pessoas)} ficaram de fora")
            continue
        ids = [refs.get(("usuario", p)) for p in pessoas]
        fora = [p for p, i in zip(pessoas, ids, strict=True) if i not in ativos]
        if fora:
            r.ressalvas.append(f"contrato {codigo} {c.nome}: revisor {', '.join(fora)} inativo ou não cadastrado; ficou de fora")
        ids = [i for i in ids if i in ativos]
        tinha = [c.revisor_id, *(x.usuario_id for x in c.outros_revisores)]
        if len(tinha) > 1 or not ids or tinha == ids:
            r.iguais += 1
            continue
        if c.revisor_id not in ids:
            if c.revisor_id:
                r.linhas.append(f"{codigo} → {c.nome}: o responsável não era revisor; o principal passa a ser o 1º da lista")
            c.revisor_id = ids[0]
        contrato_cobranca.definir_revisores(c, ids)
        r.novas += 1
    db.flush()
    return r


# ---------------------------------------------------------------- pagadores do contrato
def ler_pagadores(conteudo: str) -> dict[str, list[tuple[str, Decimal]]]:
    """Contrato → [(código do cliente pagador, %)], na ordem do arquivo; linha idêntica conta uma vez só."""
    linhas = _celulas(conteudo)
    cab = [chave_nome(c) for c in linhas[0]] if linhas else []
    if len(cab) < 3 or cab[0] != "cdcontrato" or not cab[1].startswith("cdpagador") or cab[2] != "vlpctparticipacao":
        raise CadastroInvalido("Esperava as colunas cdContrato, cdPagador e vlPctParticipacao.")
    saida: dict[str, list[tuple[str, Decimal]]] = {}
    for n, ln in enumerate(linhas[1:], start=2):
        cel = [c.strip() for c in ln[:3]]
        if not any(cel):
            continue
        pct = decimal(cel[2]) if len(cel) == 3 else None
        if pct is None or not 0 < pct <= 100 or not cel[0].isdigit() or not cel[1].isdigit():
            raise CadastroInvalido(f"Linha {n}: contrato, pagador ou percentual inválido ({cel}).")
        lista = saida.setdefault(cel[0], [])
        if (cel[1], pct) not in lista:
            lista.append((cel[1], pct))
    if not saida:
        raise CadastroInvalido("Nenhum pagador no arquivo.")
    return saida


def importar_pagadores(db: Session, tenant_id: int, origem: dict[str, list[tuple[str, Decimal]]]) -> Resultado:
    """Não dá commit. `novas` = outro pagador ou divisão gravada; `iguais` = o próprio cliente paga (não se guarda nada)
    ou já estava assim. Divisão que não soma 100% não é adivinhada: o contrato fica como está, com a ressalva."""
    r = Resultado()
    refs = {(x.entidade, x.chave): x.registro_id for x in db.scalars(select(MigReferencia).where(
        MigReferencia.tenant_id == tenant_id, MigReferencia.entidade.in_(("cliente", "contrato"))))}
    contratos = {c.id: c for c in db.scalars(select(Contrato).where(Contrato.tenant_id == tenant_id))}
    nomes = dict(db.execute(select(Tomador.id, Tomador.nome).where(Tomador.tenant_id == tenant_id)).all())
    for codigo, pags in origem.items():
        c = contratos.get(refs.get(("contrato", codigo), 0))
        if c is None:
            r.ressalvas.append(f"contrato {codigo} não importado: pagador {', '.join(p for p, _ in pags)} ficou de fora")
            continue
        if falta := [p for p, _ in pags if ("cliente", p) not in refs]:
            r.ressalvas.append(f"contrato {codigo} {c.nome}: pagador {', '.join(falta)} não é cliente cadastrado; nada mudou")
            continue
        lista = [contrato_cobranca.Pagador(refs[("cliente", p)], pct) for p, pct in pags]
        texto = " + ".join(f"{nomes[x.tomador_id]} {x.percentual.normalize():f}%" for x in lista)
        try:
            lista = contrato_cobranca.validar_pagadores(db, tenant_id, lista)
        except contrato_cobranca.CobrancaInvalida as e:
            r.ressalvas.append(f"contrato {codigo} {c.nome}: {texto}. {e} Nada mudou")
            continue
        if c.cotas() == [(x.tomador_id, x.percentual) for x in lista]:
            r.iguais += 1
            continue
        if c.pagadores:
            r.iguais += 1
            r.ressalvas.append(f"contrato {codigo} {c.nome}: já tinha outro pagador definido no MayaJus; nada mudou")
            continue
        contrato_cobranca.salvar_pagadores(c, lista)
        r.novas += 1
        r.linhas.append(f"{codigo} → {c.nome}: paga {texto}")
    db.flush()
    return r


# ---------------------------------------------------------------- casos
COLUNAS_CASO = ("cdprocesso", "dstitulo", "cdcliente", "cdcontrato", "dtcriacao", "cdarea", "cdresponsavel", "nrsituacao")
SITUACAO_CASO = {"1": StatusCaso.aberto, "2": StatusCaso.encerrado, "3": StatusCaso.encerrado, "99": StatusCaso.excluido}


@dataclass
class CasoOrigem:
    numero: int
    titulo: str
    cliente: str
    contrato: str
    tipo: str
    criacao: date
    area: str
    responsavel: str
    situacao: str


def ler_casos(conteudo: str) -> list[CasoOrigem]:
    """Situação 1 = ativo, 2 e 3 = encerrado, 99 = excluído. O tipo vem na coluna “tipo” ou na única coluna sem nome."""
    linhas = _celulas(conteudo)
    cab = [chave_nome(c) for c in linhas[0]] if linhas else []
    if falta := [c for c in COLUNAS_CASO if c not in cab]:
        raise CadastroInvalido(f"Faltam colunas: {', '.join(falta)}.")
    outras = [c for c in cab if c not in COLUNAS_CASO]
    if len(outras) != 1:
        raise CadastroInvalido("Esperava uma coluna com o tipo do caso além das de código, título, cliente, contrato, data, área e situação.")
    saida: dict[int, CasoOrigem] = {}
    for n, ln in enumerate(linhas[1:], start=2):
        if not any(c.strip() for c in ln):
            continue
        if len(ln) != len(cab):
            raise CadastroInvalido(f"Linha {n}: {len(ln)} colunas, o cabeçalho tem {len(cab)}.")
        x = {k: "" if v.strip().upper() in ("NULL", "NONE") else " ".join(v.split()) for k, v in zip(cab, ln, strict=True)}
        if not x["cdprocesso"].isdigit() or int(x["cdprocesso"]) in saida or not x["dstitulo"] or x["nrsituacao"] not in SITUACAO_CASO:
            raise CadastroInvalido(f"Linha {n}: código (vazio ou repetido), título ou situação inválida.")
        criacao, tipo = data(x["dtcriacao"][:10]), chave_nome(x[outras[0]])
        if criacao is None:
            raise CadastroInvalido(f"Linha {n}: data inválida.")
        if tipo not in ("consultivo", "contencioso", "administrativo"):
            raise CadastroInvalido(f"Linha {n}: tipo “{x[outras[0]]}” desconhecido.")
        saida[int(x["cdprocesso"])] = CasoOrigem(
            numero=int(x["cdprocesso"]), titulo=x["dstitulo"][:250], cliente=x["cdcliente"], contrato=x["cdcontrato"], tipo=tipo,
            criacao=criacao, area=x["cdarea"], responsavel=x["cdresponsavel"], situacao=x["nrsituacao"])
    if not saida:
        raise CadastroInvalido("Nenhum caso no arquivo.")
    return list(saida.values())


def importar_casos(db: Session, tenant_id: int, origem: list[CasoOrigem]) -> Resultado:
    """Não dá commit. O caso fica com o número de origem e entra no contrato do código informado, só se o contrato for
    mesmo do cliente informado. Excluído entra como excluído (só aparece na aba dele, dentro do cliente)."""
    r = Resultado()
    refs = {(x.entidade, x.chave): x.registro_id for x in db.scalars(select(MigReferencia).where(
        MigReferencia.tenant_id == tenant_id, MigReferencia.entidade.in_(("cliente", "usuario", "area", "contrato", "caso"))))}
    inativos = set(db.scalars(select(Usuario.id).where(Usuario.tenant_id == tenant_id, Usuario.ativo.is_(False))))
    contratos = {c.id: c for c in db.scalars(select(Contrato).where(Contrato.tenant_id == tenant_id))}
    usados = set(db.scalars(select(Caso.numero).where(Caso.tenant_id == tenant_id)))
    sem_data = 0
    for o in origem:
        quem = f"{o.numero} → {o.titulo}"
        if ("caso", str(o.numero)) in refs:
            r.iguais += 1
            continue
        contrato = contratos.get(refs.get(("contrato", o.contrato), 0))
        cliente = refs.get(("cliente", o.cliente))
        if contrato is None or contrato.tomador_id != cliente:
            motivo = f"contrato {o.contrato} não importado" if contrato is None else f"o contrato {o.contrato} não é do cliente {o.cliente}"
            r.ressalvas.append(f"{quem}: {motivo}; caso NÃO importado")
            continue
        if o.numero in usados:
            r.ressalvas.append(f"{quem}: já existe um caso com este número; NÃO importado")
            continue
        area, resp = refs.get(("area", o.area)), refs.get(("usuario", o.responsavel))
        if o.area and area is None:
            r.ressalvas.append(f"{quem}: área {o.area} não cadastrada; ficou vazia")
        if o.responsavel and (resp is None or resp in inativos):
            r.ressalvas.append(f"{quem}: responsável {o.responsavel} {'está inativo (mantido no caso)' if resp else 'não cadastrado; ficou vazio'}")
        status = SITUACAO_CASO[o.situacao]
        sem_data += status == StatusCaso.encerrado
        c = Caso(tenant_id=tenant_id, numero=o.numero, contrato_id=contrato.id, titulo=o.titulo, area_id=area, responsavel_id=resp,
                 status=status, data_abertura=o.criacao, tipo_caso=o.tipo)
        db.add(c)
        regras_caso.ao_criar(db, c)  # extensão do tipo e o cliente entre as partes
        db.flush()
        db.add(MigReferencia(tenant_id=tenant_id, entidade="caso", chave=str(o.numero), registro_id=c.id, dados={
            "cliente": o.cliente, "contrato": o.contrato, "area": o.area, "responsavel": o.responsavel, "situacao": o.situacao}))
        r.novas += 1
        r.linhas.append(f"{quem}: contrato {o.contrato}, {status.value}")
    if sem_data:
        r.ressalvas.append(f"{sem_data} casos encerrados sem a data de encerramento (não veio no arquivo)")
    db.flush()
    return r


# ---------------------------------------------------------------- horas
COLUNAS_HORA = ("cdplanilhahoras", "cdcliente", "cdcontrato", "cdfuncionariobeneficiario", "dstitulo", "dtlancamento", "dtexecucao",
                "nrqtdminutos", "dsdescricao")
FUSO = ZoneInfo("America/Sao_Paulo")


@dataclass
class HoraOrigem:
    codigo: str
    cliente: str
    contrato: str
    caso: str  # vazio: o contrato precisa ter um caso só
    profissional: str
    titulo: str
    lancada: datetime
    dia: date
    minutos: int
    descricao: str


def ler_horas(conteudo: str) -> list[HoraOrigem]:
    linhas = _celulas(conteudo)
    cab = [chave_nome(c) for c in linhas[0]] if linhas else []
    if falta := [c for c in COLUNAS_HORA if c not in cab]:
        raise CadastroInvalido(f"Faltam colunas: {', '.join(falta)}.")
    saida: dict[str, HoraOrigem] = {}
    for n, ln in enumerate(linhas[1:], start=2):
        if not any(c.strip() for c in ln):
            continue
        if len(ln) != len(cab):
            raise CadastroInvalido(f"Linha {n}: {len(ln)} colunas, o cabeçalho tem {len(cab)}.")
        x = {k: "" if v.strip().upper() in ("NULL", "NONE") else v.strip() for k, v in zip(cab, ln, strict=True)}
        cod, minutos = x["cdplanilhahoras"], x["nrqtdminutos"]
        if not cod.isdigit() or cod in saida or not x["dsdescricao"] or not minutos.isdigit() or not 0 < int(minutos) <= 1440:
            raise CadastroInvalido(f"Linha {n}: código (vazio ou repetido), descrição ou minutos inválidos.")
        try:
            lancada, dia = datetime.fromisoformat(x["dtlancamento"]), datetime.fromisoformat(x["dtexecucao"]).date()
        except ValueError as e:
            raise CadastroInvalido(f"Linha {n}: data inválida.") from e
        saida[cod] = HoraOrigem(codigo=cod, cliente=x["cdcliente"], contrato=x["cdcontrato"], caso=x.get("cdprocesso", ""),
                                profissional=x["cdfuncionariobeneficiario"], titulo=x["dstitulo"], lancada=lancada.replace(tzinfo=FUSO),
                                dia=dia, minutos=int(minutos), descricao=x["dsdescricao"])
    if not saida:
        raise CadastroInvalido("Nenhuma hora no arquivo.")
    return list(saida.values())


def importar_horas(db: Session, tenant_id: int, origem: list[HoraOrigem]) -> Resultado:
    """Não dá commit. A hora entra no caso informado (cdProcesso) ou, sem ele, no único caso do contrato; contrato com mais
    de um caso fica de fora até o código do caso vir. O caso informado manda: se ele mudou de contrato depois (no mesmo
    cliente), a hora vai com ele. Rodar de novo com o código do caso acerta a hora que estava em outro,
    se ela ainda não foi faturada. Não passa pelo período de lançamento. O título da origem fica em `dados`."""
    r = Resultado()
    refs = {(x.entidade, x.chave): x.registro_id for x in db.scalars(select(MigReferencia).where(
        MigReferencia.tenant_id == tenant_id, MigReferencia.entidade.in_(("cliente", "usuario", "contrato", "caso", "hora"))))}
    contratos = {c.id: c.tomador_id for c in db.scalars(select(Contrato).where(Contrato.tenant_id == tenant_id))}
    do_contrato: dict[int, list[int]] = {}
    casos: dict[int, int] = {}
    for caso_id, contrato_id in db.execute(select(Caso.id, Caso.contrato_id).where(Caso.tenant_id == tenant_id)):
        do_contrato.setdefault(contrato_id, []).append(caso_id)
        casos[caso_id] = contrato_id
    fora: dict[str, list[HoraOrigem]] = {}
    mudou = 0
    novas: list[tuple[HoraOrigem, Timesheet]] = []
    for o in origem:
        contrato = refs.get(("contrato", o.contrato), 0)
        pessoa = refs.get(("usuario", o.profissional))
        do_caso = [refs.get(("caso", o.caso), 0)] if o.caso else do_contrato.get(contrato, [])
        if contrato not in contratos or contratos[contrato] != refs.get(("cliente", o.cliente)):
            motivo = f"contrato {o.contrato} não importado ou de outro cliente"
        elif pessoa is None:
            motivo = f"profissional {o.profissional} não cadastrado"
        elif o.caso and contratos.get(casos.get(do_caso[0], 0)) != contratos[contrato]:
            motivo = f"caso {o.caso} não importado ou de outro cliente"
        elif len(do_caso) != 1:
            motivo = f"contrato {o.contrato} tem {len(do_caso)} casos: falta o código do caso"
        else:
            motivo = None
        if motivo:
            fora.setdefault(motivo, []).append(o)
            continue
        mudou += casos[do_caso[0]] != contrato
        if (ja := refs.get(("hora", o.codigo))) is not None:
            t = db.get(Timesheet, ja) if o.caso else None
            if t is not None and t.caso_id != do_caso[0] and t.fatura_item_id is None:
                t.caso_id = do_caso[0]
                r.ligadas += 1
            else:
                r.iguais += 1
            continue
        novas.append((o, Timesheet(tenant_id=tenant_id, caso_id=do_caso[0], profissional_id=pessoa, data=o.dia, minutos=o.minutos,
                                   descricao=o.descricao, faturavel=True, criado_em=o.lancada, atualizado_em=o.lancada)))
    db.add_all([t for _, t in novas])
    db.flush()
    db.add_all([MigReferencia(tenant_id=tenant_id, entidade="hora", chave=o.codigo, registro_id=t.id,
                              dados={"cliente": o.cliente, "contrato": o.contrato, "caso": o.caso or None, "titulo": o.titulo or None})
                for o, t in novas])
    db.flush()
    r.novas = len(novas)
    r.linhas.append(f"{sum(o.minutos for o, _ in novas)} minutos gravados")
    if mudou:
        r.ressalvas.append(f"{mudou} lançamentos seguem o contrato atual do caso, que mudou depois de lançados (o de origem fica em `dados`)")
    r.ressalvas += [f"{len(hs)} lançamentos ({sum(h.minutos for h in hs)} minutos) NÃO importados: {m}" for m, hs in fora.items()]
    return r


def main(argv: list[str] | None = None) -> list[tuple[str, Resultado]]:
    import app.controle.sincronia  # noqa: F401  (logins novos entram no catálogo do controle)
    from app.core.db import SessionLocal
    from app.modules.migracao.importar import _tenant

    ap = argparse.ArgumentParser(prog="app.modules.migracao.cadastros", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--escritorio", required=True)
    ap.add_argument("--categorias", help="código, nome e valor/hora (com cabeçalho; tabulação ou “;”)")
    ap.add_argument("--tabelas", help="código, tabela, categoria, valor/hora e moeda (com cabeçalho; tabulação ou “;”)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--profissionais", help="funcionários da origem, com cabeçalho (cdFuncionario, dsNome, dsCPF...)")
    ap.add_argument("--clientes", help="clientes da origem, uma linha por contato, com cabeçalho (cdCliente, Nome, CPF, CNPJ...)")
    ap.add_argument("--areas", help="código e nome das áreas de atuação, com cabeçalho")
    ap.add_argument("--so-estas-areas", action="store_true", help="desativa as áreas que não estão no arquivo")
    ap.add_argument("--contratos", help="contratos da origem, com cabeçalho (cdContrato, cdCliente, dsTitulo, cdSituacaoContrato...)")
    ap.add_argument("--sem-emissora", action="store_true", help="deixa a empresa emissora dos contratos vazia (preenche numa próxima rodada)")
    ap.add_argument("--revisores", help="revisores dos contratos: cdContratoRevisor, cdContrato e cdFuncionario, com cabeçalho")
    ap.add_argument("--pagadores", help="pagadores dos contratos: cdContrato, cdPagador (código do cliente) e vlPctParticipacao, com cabeçalho")
    ap.add_argument("--casos", help="casos da origem, com cabeçalho (cdProcesso, dsTitulo, cdCliente, cdContrato, tipo, dtCriacao, cdArea, cdResponsavel, nrSituacao)")
    ap.add_argument("--horas", help="horas lançadas, com cabeçalho (cdPlanilhaHoras, cdCliente, cdContrato, cdProcesso (opcional), cdFuncionarioBeneficiario, "
                                    "dsTitulo, dtLancamento, dtExecucao, nrQtdMinutos, dsDescricao)")
    a = ap.parse_args(argv)
    if not (a.categorias or a.tabelas or a.profissionais or a.clientes or a.areas or a.contratos or a.revisores or a.pagadores
            or a.casos or a.horas):
        ap.error("informe --categorias, --tabelas, --profissionais, --clientes, --areas, --contratos, --revisores, --pagadores, --casos e/ou --horas")
    esc = None
    if tenancy.multi():
        from app.controle import service as controle

        esc = controle.por_slug(a.escritorio)
        if esc is None:
            raise SystemExit(f"Escritório {a.escritorio} não encontrado (ou inativo).")
    feitos: list[tuple[str, Resultado]] = []
    with tenancy.usando(esc), SessionLocal() as db:
        t = _tenant(db, a.escritorio).id
        try:  # tudo ou nada: um erro em qualquer arquivo desfaz todos
            if a.categorias:
                linhas = ler_categorias(Path(a.categorias).read_text(encoding="utf-8"))
                feitos.append(("categorias", importar_categorias(db, t, linhas)))
            if a.tabelas:
                feitos.append(("tabelas de preço", importar_tabelas(db, t, ler_tabelas(Path(a.tabelas).read_text(encoding="utf-8")))))
            if a.profissionais:
                pessoas = ler_profissionais(Path(a.profissionais).read_text(encoding="utf-8"))
                feitos.append(("profissionais", importar_profissionais(db, t, pessoas)))
            if a.clientes:
                feitos.append(("clientes", importar_clientes(db, t, ler_clientes(Path(a.clientes).read_text(encoding="utf-8")))))
            if a.areas:
                linhas_area = ler_areas(Path(a.areas).read_text(encoding="utf-8"))
                feitos.append(("áreas", importar_areas(db, t, linhas_area, a.so_estas_areas)))
            if a.contratos:
                contratos = ler_contratos(Path(a.contratos).read_text(encoding="utf-8"))
                feitos.append(("contratos", importar_contratos(db, t, contratos, not a.sem_emissora)))
            if a.revisores:
                feitos.append(("revisores", importar_revisores(db, t, ler_revisores(Path(a.revisores).read_text(encoding="utf-8")))))
            if a.pagadores:
                feitos.append(("pagadores", importar_pagadores(db, t, ler_pagadores(Path(a.pagadores).read_text(encoding="utf-8")))))
            if a.casos:
                feitos.append(("casos", importar_casos(db, t, ler_casos(Path(a.casos).read_text(encoding="utf-8")))))
            if a.horas:
                feitos.append(("horas", importar_horas(db, t, ler_horas(Path(a.horas).read_text(encoding="utf-8")))))
        except CadastroInvalido as e:
            db.rollback()
            raise SystemExit(f"Nada foi gravado. {e}") from e
        if a.dry_run:
            db.rollback()
        else:
            db.commit()
    for nome, r in feitos:
        print(f"[{a.escritorio}] {'SIMULAÇÃO (nada foi gravado)' if a.dry_run else 'GRAVADO'} · {nome}: "
              f"{r.novas} criadas, {r.ligadas} ligadas, {r.iguais} já importadas")
        print("\n".join([*r.linhas, *(f"ATENÇÃO {x}" for x in r.ressalvas)]))
    return feitos


if __name__ == "__main__":
    main()
