"""Pedidos de reembolso: o profissional pagou uma despesa do caso do próprio bolso.

A despesa continua indo para o faturamento do cliente (Itens a faturar → ND) como qualquer outra; o reembolso é só o
lado do profissional. Fluxo: pendente → aprovado | recusado (com motivo) | cancelado (pelo próprio, enquanto pendente).
"Pago" não é gravado: é o aprovado cuja conta a pagar foi paga (reabrir/estornar a conta volta para aprovado sozinho).

Aprovar cria a conta a pagar ao profissional (`funcionario_id`, categoria "Reembolso de despesas"), uma por despesa pelo
mesmo caminho de "Encaminhar para Contas a pagar" (despesa_conta.encaminhar), ou uma só por profissional quando
`agrupar` ("Reembolso de <nome> — <n> despesas"). Excluir a conta no Financeiro deixa o pedido aprovado sem conta: a
tela de reembolsos gera de novo (`gerar_contas`).

Quem aprova (ou recusa): SÓ o administrador (decisão do dono), de qualquer pedido, inclusive o próprio. A permissão
`reembolsos` é para ver a tela unificada e pagar. O limite por pedido é só um alerta na tela; o comprovante pode ser
exigido para aprovar.
"""

import logging
from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import agora
from app.core.models import Usuario
from app.modules.faturamento import despesa_conta
from app.modules.faturamento.models import ConfigFaturamento, Despesa
from app.modules.financas import service as fin
from app.modules.financas.models import ContaPagar, GrupoDre, TipoCategoria

log = logging.getLogger(__name__)

CATEGORIA = "Reembolso de despesas"  # tipo despesa (a de mesmo nome do tipo receita é o reembolso que o cliente paga na ND)
SITUACOES = ("pendente", "aprovado", "pago", "recusado", "cancelado")
SO_ADMIN = "Só administradores aprovam reembolsos."


class RegraReembolso(ValueError):
    pass


def config(db: Session, tenant_id: int) -> ConfigFaturamento:
    cfg = db.get(ConfigFaturamento, tenant_id)
    if not cfg:
        cfg = ConfigFaturamento(tenant_id=tenant_id)
        db.add(cfg)
        db.flush()
    return cfg


def categoria(db: Session, tenant_id: int):
    fin.garantir_categorias_padrao(db, tenant_id)
    cat, _ = fin.categoria_por_nome(db, tenant_id, CATEGORIA, TipoCategoria.despesa)
    if cat.grupo_dre is None:
        cat.grupo_dre = GrupoDre.custos  # custo do caso que o cliente reembolsa na ND
    return cat


def situacao(db: Session, d: Despesa) -> str | None:
    if not d.reembolso_status:
        return None
    if d.reembolso_status == "aprovado":
        conta = despesa_conta.conta_da(db, d)
        if conta and conta.data_pagamento:
            return "pago"
    return d.reembolso_status


# ---------------------------------------------------------------- pedido
def marcar_pedido(d: Despesa, usuario_id: int) -> None:
    d.reembolso_usuario_id = usuario_id
    d.reembolso_status = "pendente"
    d.reembolso_motivo = d.reembolso_decidido_por_id = d.reembolso_decidido_em = None


def cancelar(d: Despesa, usuario: Usuario) -> None:
    if d.reembolso_status != "pendente":
        raise RegraReembolso("Só o pedido pendente pode ser cancelado.")
    if d.reembolso_usuario_id != usuario.id and not usuario.administrador:
        raise RegraReembolso("Só quem pediu o reembolso pode cancelar o pedido.")
    d.reembolso_status = "cancelado"
    d.reembolso_decidido_por_id, d.reembolso_decidido_em = usuario.id, agora()


# ---------------------------------------------------------------- quem aprova
def motivo_sem_aprovacao(db: Session, d: Despesa, usuario: Usuario) -> str | None:
    """None = este usuário pode aprovar/recusar o pedido; senão, o motivo."""
    return None if usuario.administrador else SO_ADMIN


def _exigir_aprovador(db: Session, d: Despesa, usuario: Usuario) -> None:
    if d.reembolso_status != "pendente":
        raise RegraReembolso(f"O pedido está {situacao(db, d)}: só o pendente pode ser aprovado ou recusado.")
    if motivo := motivo_sem_aprovacao(db, d, usuario):
        raise RegraReembolso(motivo)


def aprovar(db: Session, tenant_id: int, usuario: Usuario, despesas: list[Despesa], agrupar: bool) -> list[ContaPagar]:
    cfg = config(db, tenant_id)
    for d in despesas:
        _exigir_aprovador(db, d, usuario)
        if cfg.reembolso_exige_comprovante and not d.comprovante_path:
            raise RegraReembolso(f"“{d.descricao}” está sem comprovante: anexe antes de aprovar.")
    for d in despesas:
        d.reembolso_status = "aprovado"
        d.reembolso_motivo = None
        d.reembolso_decidido_por_id, d.reembolso_decidido_em = usuario.id, agora()
    db.flush()
    return gerar_contas(db, tenant_id, usuario, despesas, agrupar)


def recusar(db: Session, usuario: Usuario, d: Despesa, motivo: str) -> None:
    if not (motivo or "").strip():
        raise RegraReembolso("Informe o motivo da recusa.")
    _exigir_aprovador(db, d, usuario)
    d.reembolso_status = "recusado"
    d.reembolso_motivo = motivo.strip()
    d.reembolso_decidido_por_id, d.reembolso_decidido_em = usuario.id, agora()


def gerar_contas(db: Session, tenant_id: int, usuario: Usuario, despesas: list[Despesa], agrupar: bool) -> list[ContaPagar]:
    """Contas a pagar dos pedidos aprovados que ainda não têm conta (uma por despesa, ou uma por profissional)."""
    sem_conta = [d for d in despesas if d.reembolso_status == "aprovado" and not despesa_conta.conta_da(db, d)]
    cat = categoria(db, tenant_id)
    grupos: dict[int, list[Despesa]] = defaultdict(list)
    for d in sem_conta:
        grupos[d.reembolso_usuario_id].append(d)
    contas = []
    for uid, lista in grupos.items():
        if not agrupar or len(lista) == 1:
            for d in lista:
                try:
                    contas.append(despesa_conta.encaminhar(db, tenant_id, usuario, d, {
                        "funcionario_id": uid, "categoria_id": cat.id, "data_vencimento": date.today()}, de_reembolso=True))
                except despesa_conta.DespesaConta as e:
                    raise RegraReembolso(str(e)) from e
            continue
        nome = (db.get(Usuario, uid).nome if uid else "") or "profissional"
        total = sum((d.valor for d in lista), Decimal(0))
        detalhe = "\n".join(f"{d.data:%d/%m/%Y} · Caso #{d.caso.numero} · {d.descricao} · R$ {d.valor}" for d in lista)
        try:
            conta = fin.criar_contas(db, tenant_id, usuario, {
                "descricao": f"Reembolso de {nome} — {len(lista)} despesas"[:255], "funcionario_id": uid,
                "data_vencimento": date.today(), "data_competencia": max(d.data for d in lista), "observacao": detalhe,
            }, [{"categoria_id": cat.id, "subcategoria_id": None, "valor": total}])[0]
        except fin.RegraFinanceiro as e:
            raise RegraReembolso(str(e)) from e
        for d in lista:
            d.conta_pagar_id = conta.id
        contas.append(conta)
    db.flush()
    return contas


def pagar(db: Session, usuario: Usuario, despesas: list[Despesa], data: date, conta_bancaria) -> tuple[list[ContaPagar], list[str]]:
    """Baixa das contas dos pedidos aprovados (a mesma baixa de Contas a pagar). Cada conta é paga uma vez só."""
    pagas, falhas, vistas = [], [], set()
    for d in despesas:
        conta = despesa_conta.conta_da(db, d)
        if d.reembolso_status != "aprovado" or not conta:
            falhas.append(f"{d.descricao}: o pedido precisa estar aprovado e com a conta a pagar gerada.")
            continue
        if conta.id in vistas or conta.data_pagamento:
            continue
        vistas.add(conta.id)
        fin.pagar(db, conta, usuario, data=data, conta_bancaria=conta_bancaria)
        pagas.append(conta)
    return pagas, falhas


# ---------------------------------------------------------------- avisos por e-mail (só com SMTP configurado)
def avisar(db: Session, tenant_id: int, para: list[str], assunto: str, corpo: str) -> None:
    from app.core import email as mail
    from app.core.models import ConfigNotificacao

    para = sorted({p for p in para if p})
    cfg = db.get(ConfigNotificacao, tenant_id)
    if not para or not (cfg and cfg.smtp_host):
        return
    try:
        mail.enviar(para, f"Reembolso: {assunto}", corpo, config=cfg)
    except Exception:  # noqa: BLE001
        log.warning("Reembolso: não consegui avisar %s (%s)", para, assunto, exc_info=True)


def emails_aprovadores(db: Session, tenant_id: int, d: Despesa) -> list[str]:
    """Os administradores do escritório (quem aprova)."""
    usuarios = db.scalars(select(Usuario).where(Usuario.tenant_id == tenant_id, Usuario.ativo, Usuario.equipe_mayacorp.is_(False)))
    return [u.email for u in usuarios if u.email and u.administrador]
