"""Regras do RH núcleo: ficha, remuneração (itens de pagamento → contas a pagar), verbas do mês e o contexto dos
marcadores de e-mail e recibo.

Remuneração: cada item de pagamento gera a sua série de contas a pagar no Financeiro (`financas.service.criar_contas`),
com `funcionario_id` = o colaborador e o `grupo_recorrencia` do item. Editar o item apaga só as contas da série ainda
não pagas e gera de novo a partir da próxima data da agenda depois da última paga (sem repetir nem pular mês);
excluir o item apaga as não pagas. O que já foi pago nunca é tocado.
"""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import Identidade, Usuario
from app.modules.financas import service as fin
from app.modules.financas.models import CategoriaFinanceira, ContaPagar, Subcategoria
from app.modules.rh import textos
from app.modules.rh.models import (
    ESTADOS_CIVIS,
    RECORRENCIAS,
    TIPOS_CONTRATO,
    FichaRH,
    RhConfig,
    RhItemPagamento,
)

ZERO = Decimal(0)


class RegraRH(ValueError):
    pass


# ---------------------------------------------------------------- ficha e configuração
def ficha(db: Session, u: Usuario) -> FichaRH:
    """A ficha de RH do usuário (criada vazia na primeira vez)."""
    f = db.scalar(select(FichaRH).where(FichaRH.usuario_id == u.id))
    if not f:
        f = FichaRH(tenant_id=u.tenant_id, usuario_id=u.id)
        db.add(f)
        db.flush()
    return f


def fichas(db: Session, tenant_id: int) -> dict[int, FichaRH]:
    return {f.usuario_id: f for f in db.scalars(select(FichaRH).where(FichaRH.tenant_id == tenant_id))}


def config(db: Session, tenant_id: int) -> RhConfig:
    cfg = db.get(RhConfig, tenant_id)
    if not cfg:
        cfg = RhConfig(tenant_id=tenant_id, email_copia=[], departamentos=[])
        db.add(cfg)
        db.flush()
    return cfg


def colaboradores(db: Session, tenant_id: int) -> list[Usuario]:
    """Toda a equipe do escritório (a equipe MayaCorp não é colaborador)."""
    return list(db.scalars(select(Usuario).where(Usuario.tenant_id == tenant_id, Usuario.equipe_mayacorp.is_(False))
                           .order_by(Usuario.nome)))


def gestor_valido(db: Session, u: Usuario, gestor_id: int | None) -> None:
    """O gestor é alguém do escritório e a cadeia não pode dar volta (A reporta a B que reporta a A)."""
    if not gestor_id:
        return
    if gestor_id == u.id:
        raise RegraRH("A pessoa não pode ser gestora de si mesma.")
    g = db.get(Usuario, gestor_id)
    if not g or g.tenant_id != u.tenant_id:
        raise RegraRH("Gestor não encontrado.")
    gestores = {f.usuario_id: f.gestor_id for f in fichas(db, u.tenant_id).values()}
    atual, vistos = gestor_id, set()
    while atual and atual not in vistos:
        if atual == u.id:
            raise RegraRH("Esse gestor já responde a esta pessoa (o organograma daria uma volta).")
        vistos.add(atual)
        atual = gestores.get(atual)


def saida(u: Usuario, f: FichaRH | None) -> date | None:
    """Data em que a pessoa deixou o escritório: a do desligamento; inativo sem data, a última alteração."""
    if f and f.data_demissao:
        return f.data_demissao
    if not u.ativo:
        return (u.atualizado_em or u.criado_em).date()
    return None


def entrada(u: Usuario) -> date:
    return u.data_admissao or u.criado_em.date()


# ---------------------------------------------------------------- remuneração
def ocorrencias(item: RhItemPagamento, ate: date) -> list[date]:
    """Vencimentos da agenda do item até a data (inclusive)."""
    passo = RECORRENCIAS.get(item.recorrencia, 1)
    d0 = item.data_vencimento
    if not passo:
        return [d0] if d0 <= ate else []
    saida_, k = [], 0
    while True:
        d = fin.somar_meses(d0, passo * k, d0.day)
        if d > ate or (not item.indeterminada and k >= item.repeticoes):
            return saida_
        saida_.append(d)
        k += 1


def no_mes(item: RhItemPagamento, competencia: date) -> bool:
    """O item tem vencimento no mês da competência?"""
    fim = fin.fim_do_mes(competencia)
    return any(d >= competencia.replace(day=1) for d in ocorrencias(item, fim))


def itens(db: Session, usuario_id: int, *, so_ativos: bool = False) -> list[RhItemPagamento]:
    sel = select(RhItemPagamento).where(RhItemPagamento.usuario_id == usuario_id)
    if so_ativos:
        sel = sel.where(RhItemPagamento.ativo)
    return list(db.scalars(sel.order_by(RhItemPagamento.id)))


def custo_mensal(lista: list[RhItemPagamento]) -> Decimal:
    """Quanto a pessoa custa por mês: cada item recorrente ativo dividido pelo intervalo (anual ÷ 12). Único não entra."""
    total = ZERO
    for i in lista:
        passo = RECORRENCIAS.get(i.recorrencia, 0)
        if i.ativo and passo:
            total += Decimal(i.valor) / passo
    return fin.q2(total)


def salario_atual(f: FichaRH | None, lista: list[RhItemPagamento]) -> Decimal | None:
    """O salário que vale: a soma dos itens mensais ativos (são eles que viram conta a pagar); sem item, o da ficha."""
    mensais = [i for i in lista if i.ativo and i.recorrencia == "mensal"]
    if mensais:
        return fin.q2(sum((Decimal(i.valor) for i in mensais), ZERO))
    return f.salario if f else None


def validar_rateio(db: Session, tenant_id: int, linhas: list[dict]) -> tuple[Decimal, list[dict]]:
    """Confere categorias (de despesa) e devolve o total e as linhas limpas, na ordem."""
    try:
        total, _ = fin.montar_rateio(db, tenant_id, linhas)
    except fin.RegraFinanceiro as e:
        raise RegraRH(str(e)) from None
    limpas = [{"categoria_id": int(lin["categoria_id"]), "subcategoria_id": int(lin["subcategoria_id"]) if lin.get("subcategoria_id") else None,
               "valor": str(fin.q2(Decimal(str(lin["valor"]))))} for lin in linhas]
    return total, limpas


def _contas_do_item(db: Session, item: RhItemPagamento, pagas: bool) -> list[ContaPagar]:
    sel = select(ContaPagar).where(ContaPagar.tenant_id == item.tenant_id, ContaPagar.grupo_recorrencia == item.grupo_recorrencia)
    sel = sel.where(ContaPagar.data_pagamento.is_not(None) if pagas else ContaPagar.data_pagamento.is_(None))
    return list(db.scalars(sel.order_by(ContaPagar.data_vencimento, ContaPagar.id)))


def _apagar_abertas(db: Session, item: RhItemPagamento, depois_de: date | None = None) -> int:
    n = 0
    for c in _contas_do_item(db, item, pagas=False):
        if depois_de and c.data_vencimento <= depois_de:
            continue
        fin.excluir_conta(db, c, "ocorrencia")
        n += 1
    db.flush()
    return n


def gerar_contas(db: Session, autor: Usuario, item: RhItemPagamento, colaborador: Usuario) -> int:
    """Gera (ou refaz) as contas a pagar em aberto do item. Devolve quantas foram criadas."""
    _apagar_abertas(db, item)
    if not item.ativo:
        return 0
    passo = RECORRENCIAS.get(item.recorrencia, 0)
    d0 = item.data_vencimento
    pagas = _contas_do_item(db, item, pagas=True)
    k = 0  # posições da agenda já ocupadas por contas pagas
    if pagas:
        if not passo:
            return 0  # pagamento único já pago
        ultima = max(c.data_vencimento for c in pagas)
        while fin.somar_meses(d0, passo * k, d0.day) <= ultima:
            k += 1
    restantes = None if (item.indeterminada and passo) else ((item.repeticoes if passo else 1) - k)
    if restantes is not None and restantes <= 0:
        return 0
    inicio = fin.somar_meses(d0, passo * k, d0.day) if passo else d0
    dados = {"descricao": f"{item.descricao} — {colaborador.nome}"[:255], "funcionario_id": colaborador.id,
             "data_vencimento": inicio, "observacao": f"Pagamento RH: {colaborador.nome} (item #{item.id})",
             "recorrencia_meses": passo, "recorrencia_indeterminada": bool(item.indeterminada and passo),
             "repeticoes": restantes or 1}
    try:
        contas = fin.criar_contas(db, item.tenant_id, autor, dados, [dict(lin) for lin in item.rateio])
    except fin.RegraFinanceiro as e:
        raise RegraRH(str(e)) from None
    for i, c in enumerate(contas):
        c.grupo_recorrencia = item.grupo_recorrencia
        if passo:
            c.data_vencimento = fin.somar_meses(d0, passo * (k + i), d0.day)
            c.parcela = k + i + 1
            c.parcelas_total = None if item.indeterminada else item.repeticoes
    db.flush()
    return len(contas)


def novo_grupo() -> str:
    return uuid.uuid4().hex


def excluir_item(db: Session, item: RhItemPagamento) -> int:
    n = _apagar_abertas(db, item)
    db.delete(item)
    db.flush()
    return n


def encerrar_pagamentos(db: Session, usuario_id: int, depois_de: date) -> int:
    """Desligamento: os itens ficam inativos e as contas em aberto que vencem depois da data saem do Financeiro."""
    n = 0
    for item in itens(db, usuario_id, so_ativos=True):
        n += _apagar_abertas(db, item, depois_de)
        item.ativo = False
    db.flush()
    return n


def nomes_rateio(db: Session, item: RhItemPagamento) -> list[tuple[str, Decimal]]:
    """As verbas do item: com rateio em várias linhas, cada linha é uma verba (nome da subcategoria, ou da categoria);
    com uma linha só, a verba é o próprio item."""
    linhas = item.rateio or []
    if len(linhas) <= 1:
        return [(item.descricao, Decimal(item.valor))]
    out = []
    for lin in linhas:
        nome = None
        if lin.get("subcategoria_id") and (s := db.get(Subcategoria, lin["subcategoria_id"])):
            nome = s.nome
        elif c := db.get(CategoriaFinanceira, lin["categoria_id"]):
            nome = c.nome
        out.append((nome or item.descricao, Decimal(str(lin["valor"]))))
    return out


def verbas_do_mes(db: Session, usuario_id: int, competencia: date) -> tuple[list[tuple[str, Decimal]], Decimal]:
    """As verbas que vencem no mês (itens ativos) e o total."""
    verbas: list[tuple[str, Decimal]] = []
    for item in itens(db, usuario_id, so_ativos=True):
        if no_mes(item, competencia):
            verbas += nomes_rateio(db, item)
    return verbas, fin.q2(sum((v for _, v in verbas), ZERO))


def competencia_anterior(hoje: date) -> date:
    """O extrato é do mês que acabou: em 05/06 sai o pagamento de maio."""
    return fin.somar_meses(hoje.replace(day=1), -1, 1)


# ---------------------------------------------------------------- marcadores
def _endereco(u: Usuario, f: FichaRH | None) -> str:
    if f and f.endereco_documentos:
        return f.endereco_documentos
    partes = u.logradouro or ""
    if u.numero_endereco:
        partes += f", {u.numero_endereco}"
    if u.complemento:
        partes += f" - {u.complemento}"
    if u.bairro:
        partes += f", {u.bairro}"
    if u.cidade:
        partes += f", {u.cidade}"
    if u.uf:
        partes += f"/{u.uf}"
    if u.cep:
        partes += f" - CEP {u.cep[:5]}-{u.cep[5:]}"
    return partes.strip(" ,-")


def _cpf(v: str | None) -> str:
    d = "".join(ch for ch in v or "" if ch.isdigit())
    return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}" if len(d) == 11 else (v or "")


def contexto(db: Session, u: Usuario, competencia: date, hoje: date | None = None) -> tuple[dict[str, str], list, Decimal]:
    """Valores dos marcadores para a pessoa e a competência. Devolve (contexto, verbas, total)."""
    hoje = hoje or date.today()
    f = db.scalar(select(FichaRH).where(FichaRH.usuario_id == u.id))
    verbas, total = verbas_do_mes(db, u.id, competencia)
    nome = (f.nome_documentos if f and f.nome_documentos else None) or u.nome or ""
    sexo = (f.sexo if f else "") or ""
    ident = db.get(Identidade, u.tenant_id)
    salario = salario_atual(f, itens(db, u.id))
    ctx = {
        "nome": nome, "primeiro_nome": (u.nome or "").split(" ")[0],
        "trato": "Caro" if sexo == "M" else ("Cara" if sexo == "F" else "Prezado(a)"),
        "nacionalidade": (f.nacionalidade if f else None) or "", "profissao": (f.profissao if f else None) or "",
        "cpf": _cpf(u.cpf), "rg": (f.rg if f else None) or "", "rg_orgao": (f.rg_orgao if f else None) or "",
        "oab": u.oab or "", "data_nascimento": textos.data_br(f.data_nascimento if f else None),
        "estado_civil": ESTADOS_CIVIS.get((f.estado_civil if f else None) or "", ""), "email": u.email or "",
        "telefone": u.telefone or "", "endereco": _endereco(u, f), "cidade": u.cidade or "", "uf": u.uf or "",
        "cargo": (f.cargo_documentos if f and f.cargo_documentos else None) or (u.cargo.nome if u.cargo else ""),
        "departamento": (f.departamento if f else None) or "",
        "tipo_contrato": TIPOS_CONTRATO.get((f.tipo_contrato if f else None) or "", ""),
        "data_admissao": textos.data_br(u.data_admissao), "data_demissao": textos.data_br(f.data_demissao if f else None),
        "salario": textos.brl(salario) if salario else "0,00", "jornada": (f.jornada if f else None) or "",
        "pix": (f.pix if f else None) or "", "banco": (f.banco if f else None) or "",
        "agencia": (f.agencia if f else None) or "", "conta": (f.conta if f else None) or "",
        "competencia": textos.competencia_extenso(competencia), "mes_ano": f"{competencia:%m/%Y}",
        "mes": textos.MESES[competencia.month], "ano": str(competencia.year), "data_hoje": textos.data_br(hoje),
        "data_extenso": textos.data_extenso(hoje), "valor": textos.brl(total), "total_pagamentos": textos.brl(total),
        "total_extenso": textos.valor_por_extenso(total), "qtd_itens": str(len(verbas)),
        "lista_pagamentos": "\n".join(f"{n} — R$ {textos.brl(v)}" for n, v in verbas),
        "tabela_pagamentos": textos.tabela_texto(verbas, total),
        "escritorio": ident.nome_exibicao if ident else "",
    }
    return ctx, verbas, total
