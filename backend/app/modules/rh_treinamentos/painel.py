"""Indicadores dos treinamentos para o Painel de RH."""

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import agora
from app.core.models import Usuario
from app.modules.rh_treinamentos.models import STATUS_ABERTOS, TrnCertificado, TrnCurso, TrnMatricula
from app.modules.rh_treinamentos.service import hoje


def indicadores(db: Session, tenant_id: int) -> dict:
    dia = hoje()
    abertas_obrig = (select(TrnMatricula).join(TrnCurso).join(Usuario, Usuario.id == TrnMatricula.usuario_id)
                     .where(TrnMatricula.tenant_id == tenant_id, TrnMatricula.origem == "obrigatorio", TrnMatricula.status.in_(STATUS_ABERTOS),
                            TrnCurso.ativo.is_(True), Usuario.ativo.is_(True)))
    pendentes = db.scalar(select(func.count()).select_from(abertas_obrig.subquery())) or 0
    atrasados = db.scalar(select(func.count()).select_from(
        abertas_obrig.where(TrnMatricula.prazo.is_not(None), TrnMatricula.prazo < dia).subquery())) or 0
    sub = abertas_obrig.subquery()
    pessoas_pendentes = db.scalar(select(func.count(func.distinct(sub.c.usuario_id)))) or 0
    concluidos = db.scalar(select(func.count(TrnCertificado.id)).where(
        TrnCertificado.tenant_id == tenant_id, TrnCertificado.emitido_em >= agora() - timedelta(days=365))) or 0
    vencendo = db.scalar(select(func.count(TrnMatricula.id)).where(
        TrnMatricula.tenant_id == tenant_id, TrnMatricula.status == "aprovado", TrnMatricula.valido_ate.is_not(None),
        TrnMatricula.valido_ate >= dia, TrnMatricula.valido_ate <= dia + timedelta(days=30))) or 0
    cursos = db.scalar(select(func.count(TrnCurso.id)).where(TrnCurso.tenant_id == tenant_id, TrnCurso.ativo.is_(True))) or 0
    return {
        "cursos_ativos": cursos,
        "pendentes_obrigatorios": pendentes,  # matrículas obrigatórias ainda não concluídas
        "pessoas_com_pendencia": pessoas_pendentes,
        "atrasados": atrasados,  # pendentes com o prazo já vencido
        "concluidos_12_meses": concluidos,  # certificados emitidos nos últimos 12 meses
        "vencendo_30_dias": vencendo,  # aprovações cuja validade acaba nos próximos 30 dias
    }
