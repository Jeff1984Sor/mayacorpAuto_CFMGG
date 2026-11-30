"""Indicadores dos equipamentos para o Painel de RH."""

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.equipamentos import service
from app.modules.equipamentos import termo as svc_termo
from app.modules.equipamentos.models import Equipamento


def indicadores(db: Session, tenant_id: int) -> dict:
    """{itens, valor_total, sem_dono, garantia_vencendo, pessoas_com_itens, termos_pendentes}.

    termos_pendentes = pessoas com itens cujo termo falta, foi enviado e não respondido, foi contestado ou ficou
    desatualizado (a lista mudou depois)."""
    todos = list(db.scalars(select(Equipamento).where(Equipamento.tenant_id == tenant_id)))
    hoje = date.today()
    limite = hoje + timedelta(days=service.DIAS_GARANTIA)
    por_pessoa: dict[int, list[Equipamento]] = {}
    for e in todos:
        if e.usuario_id:
            por_pessoa.setdefault(e.usuario_id, []).append(e)
    pendentes = sum(1 for uid, itens in por_pessoa.items()
                    if svc_termo.situacao(db, tenant_id, uid, itens)[0] != "aceito")
    return {
        "itens": len(todos),
        "valor_total": sum((e.valor_pago or Decimal(0) for e in todos), Decimal(0)),
        "sem_dono": sum(1 for e in todos if not e.usuario_id),
        "garantia_vencendo": sum(1 for e in todos if e.garantia_ate and hoje <= e.garantia_ate <= limite),
        "pessoas_com_itens": len(por_pessoa),
        "termos_pendentes": pendentes,
    }
