"""Benefícios por colaborador e o custo mensal; as contas a pagar saem pelo Financeiro (`financas.service`).

Como no RCA, conceder um benefício com valor gera as contas a pagar dele (mensal = série mensal, anual = série anual,
único = uma conta), com `funcionario_id` = o colaborador. Encerrar apaga as contas ainda em aberto que vencem depois
do fim; contas pagas nunca são tocadas. Mudar o valor atualiza as contas em aberto da série.
"""

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import Usuario
from app.modules.financas import service as financas
from app.modules.financas.models import ContaPagar, GrupoDre, TipoCategoria
from app.modules.rh_ausencias import comum
from app.modules.rh_ausencias.comum import RegraRH
from app.modules.rh_ausencias.models import Beneficio, TipoBeneficio

ZERO = Decimal(0)
CATEGORIA_PADRAO = "Benefícios"
PASSO = {"mensal": 1, "anual": 12, "unico": 0}


def custo_mensal(b: Beneficio) -> Decimal:
    """Custo do escritório por mês: mensal = valor, anual = valor / 12, único = não entra no mês a mês."""
    liquido = max((b.valor or ZERO) - (b.desconto_colaborador or ZERO), ZERO)
    per = b.tipo.periodicidade
    if per == "mensal":
        return liquido
    if per == "anual":
        return (liquido / 12).quantize(Decimal("0.01"))
    return ZERO


def vigente(b: Beneficio, dia: date) -> bool:
    return b.ativo and b.inicio <= dia and (b.fim is None or b.fim >= dia)


def ativos(db: Session, tenant_id: int, dia: date | None = None, usuario_id: int | None = None) -> list[Beneficio]:
    dia = dia or date.today()
    q = select(Beneficio).where(Beneficio.tenant_id == tenant_id, Beneficio.ativo)
    if usuario_id:
        q = q.where(Beneficio.usuario_id == usuario_id)
    return [b for b in db.scalars(q) if vigente(b, dia)]


def resumo(db: Session, tenant_id: int, dia: date | None = None) -> dict:
    lista = ativos(db, tenant_id, dia)
    por_tipo: dict[int, dict] = {}
    for b in lista:
        t = por_tipo.setdefault(b.tipo_id, {"tipo_id": b.tipo_id, "nome": b.tipo.nome, "qtd": 0, "custo_mensal": ZERO})
        t["qtd"] += 1
        t["custo_mensal"] += custo_mensal(b)
    return {"custo_mensal": sum((custo_mensal(b) for b in lista), ZERO), "beneficiados": len({b.usuario_id for b in lista}),
            "concessoes": len(lista), "por_tipo": sorted(por_tipo.values(), key=lambda x: -x["custo_mensal"])}


def _categoria(db: Session, tenant_id: int, t: TipoBeneficio) -> tuple[int, int | None]:
    if t.categoria_id:
        return t.categoria_id, t.subcategoria_id
    financas.garantir_categorias_padrao(db, tenant_id)
    novas: list[str] = []
    cat, _ = financas.categoria_por_nome(db, tenant_id, CATEGORIA_PADRAO, TipoCategoria.despesa, novas=novas)
    if novas:
        cat.grupo_dre = GrupoDre.pessoal
    return cat.id, None


def _meses_entre(ini: date, fim: date) -> int:
    return (fim.year - ini.year) * 12 + fim.month - ini.month


def gerar_contas(db: Session, tenant_id: int, user: Usuario, b: Beneficio, primeiro_vencimento: date | None = None) -> int:
    """Gera as contas a pagar do benefício (só se o tipo pede e há valor). Devolve quantas contas criou."""
    t = b.tipo
    liquido = max(b.valor - (b.desconto_colaborador or ZERO), ZERO)
    if not t.gera_conta_pagar or liquido <= 0:
        return 0
    venc = primeiro_vencimento or b.inicio
    passo = PASSO[t.periodicidade]
    colaborador = db.get(Usuario, b.usuario_id)
    cat, sub = _categoria(db, tenant_id, t)
    dados = {"descricao": f"{t.nome} — {colaborador.nome}"[:255], "funcionario_id": colaborador.id,
             "data_vencimento": venc, "data_competencia": venc,
             "observacao": f"Benefício #{b.id} ({t.nome}) concedido no RH."}
    if passo:
        dados["recorrencia_meses"] = passo
        if b.fim:
            if b.fim < venc:
                return 0
            dados["repeticoes"] = _meses_entre(venc, b.fim) // passo + 1
        else:
            dados["recorrencia_indeterminada"] = True
    contas = financas.criar_contas(db, tenant_id, user, dados, [{"categoria_id": cat, "subcategoria_id": sub, "valor": liquido}])
    b.grupo_recorrencia = contas[0].grupo_recorrencia
    b.conta_pagar_id = contas[0].id
    return len(contas)


def _contas_abertas(db: Session, b: Beneficio, depois_de: date | None = None) -> list[ContaPagar]:
    if b.grupo_recorrencia:
        q = select(ContaPagar).where(ContaPagar.grupo_recorrencia == b.grupo_recorrencia)
    elif b.conta_pagar_id:
        q = select(ContaPagar).where(ContaPagar.id == b.conta_pagar_id)
    else:
        return []
    q = q.where(ContaPagar.data_pagamento.is_(None))
    if depois_de:
        q = q.where(ContaPagar.data_vencimento > depois_de)
    return list(db.scalars(q.order_by(ContaPagar.data_vencimento)))


def encerrar(db: Session, b: Beneficio, fim: date | None = None) -> int:
    """Encerra o benefício e apaga as contas em aberto que vencem depois do fim. Devolve quantas apagou."""
    b.fim = fim or date.today()
    b.ativo = b.fim >= date.today() and b.ativo  # encerrado no futuro continua valendo até lá
    apagadas = 0
    for c in _contas_abertas(db, b, depois_de=b.fim):
        apagadas += financas.excluir_conta(db, c, "uma")
    db.flush()
    return apagadas


def atualizar_valor(db: Session, tenant_id: int, b: Beneficio) -> int:
    """Valor mudou: as contas em aberto da série passam a ter o valor novo (pagas ficam como estão)."""
    abertas = _contas_abertas(db, b)
    if not abertas:
        return 0
    liquido = max(b.valor - (b.desconto_colaborador or ZERO), ZERO)
    if liquido <= 0:
        n = 0
        for c in abertas:
            n += financas.excluir_conta(db, c, "uma")
        return n
    cat, sub = _categoria(db, tenant_id, b.tipo)
    rateio = [{"categoria_id": cat, "subcategoria_id": sub, "valor": liquido}]
    for c in abertas:
        financas.editar_conta(db, c, {}, rateio, "uma")
    return len(abertas)


def validar_tipo(db: Session, tenant_id: int, tipo_id: int) -> TipoBeneficio:
    t = db.get(TipoBeneficio, tipo_id)
    if not t or t.tenant_id != tenant_id:
        raise RegraRH("Tipo de benefício não encontrado.")
    return t


def conceder(db: Session, tenant_id: int, user: Usuario, *, usuario_id: int, tipo_id: int, valor: Decimal | None,
             desconto_colaborador: Decimal | None, inicio: date, fim: date | None, observacao: str | None,
             primeiro_vencimento: date | None = None) -> tuple[Beneficio, int]:
    if not comum.usuario(db, tenant_id, usuario_id):
        raise RegraRH("Colaborador não encontrado.")
    t = validar_tipo(db, tenant_id, tipo_id)
    if not t.ativo:
        raise RegraRH("Este tipo de benefício está desativado.")
    if fim and fim < inicio:
        raise RegraRH("O fim não pode ser antes do início.")
    b = Beneficio(tenant_id=tenant_id, usuario_id=usuario_id, tipo=t, tipo_id=t.id,
                  valor=valor if valor is not None else t.valor_padrao, desconto_colaborador=desconto_colaborador or ZERO,
                  inicio=inicio, fim=fim, ativo=True, observacao=(observacao or "").strip() or None, criado_por_id=user.id)
    if b.desconto_colaborador > b.valor:
        raise RegraRH("O desconto do colaborador não pode ser maior que o valor.")
    db.add(b)
    db.flush()
    try:
        n = gerar_contas(db, tenant_id, user, b, primeiro_vencimento)
    except financas.RegraFinanceiro as e:
        raise RegraRH(str(e)) from e
    return b, n
