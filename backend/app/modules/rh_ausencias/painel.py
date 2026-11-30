"""Indicadores deste pacote para o Painel de RH (o agente do painel chama `indicadores`)."""

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.rh_ausencias import beneficios, comum, ferias, onboarding
from app.modules.rh_ausencias.feriados import Calendario
from app.modules.rh_ausencias.models import (
    APROVADA,
    PENDENTE,
    Ausencia,
    PeriodoAquisitivo,
    ProcessoOnboarding,
    TipoAusencia,
)


def indicadores(db: Session, tenant_id: int, hoje: date | None = None) -> dict:
    """Fora hoje, pedidos pendentes, férias vencendo/vencidas, absenteísmo do mês, custo de benefícios e onboarding.

    Absenteísmo = dias úteis de ausência aprovada que não é férias, home office, folga nem day off, no mês corrente,
    sobre (colaboradores ativos × dias úteis do mês até hoje). Não grava nada.
    """
    hoje = hoje or date.today()
    nomes = comum.nomes
    fora = ferias.fora_em(db, tenant_id, hoje)
    pessoas = nomes(db, {a.usuario_id for a in fora})
    alerta = comum.config(db, tenant_id).dias_alerta_vencimento
    ativos = comum.colaboradores(db, tenant_id)
    ids_ativos = {u.id for u in ativos}

    vencendo = vencidos = 0
    for p in db.scalars(select(PeriodoAquisitivo).where(PeriodoAquisitivo.tenant_id == tenant_id)):
        if p.usuario_id not in ids_ativos:
            continue
        st = ferias.status_periodo(p, hoje, alerta)
        vencendo += st == "vencendo"
        vencidos += st == "vencido"

    cal = Calendario(db, tenant_id)
    ini = hoje.replace(day=1)
    uteis_mes = cal.dias_uteis(ini, hoje)
    nao_conta = ("ferias", "reserva_ferias", "home_office", "folga", "day_off")
    ausentes = db.scalars(select(Ausencia).join(TipoAusencia, TipoAusencia.id == Ausencia.tipo_id).where(
        Ausencia.tenant_id == tenant_id, Ausencia.status == APROVADA, TipoAusencia.desconta_ferias.is_(False),
        TipoAusencia.codigo.not_in(nao_conta), Ausencia.data_inicio <= hoje, Ausencia.data_fim >= ini))
    dias_ausencia = sum(cal.dias_uteis(max(a.data_inicio, ini), min(a.data_fim, hoje)) * (0.5 if a.meio_periodo else 1)
                        for a in ausentes if a.usuario_id in ids_ativos)
    base = len(ativos) * uteis_mes
    ben = beneficios.resumo(db, tenant_id, hoje)
    return {
        "fora_hoje": len(fora),
        "fora_hoje_lista": [{"usuario_id": a.usuario_id, "nome": pessoas.get(a.usuario_id, ""), "tipo": a.tipo.nome,
                             "cor": a.tipo.cor, "ate": a.data_fim.isoformat()} for a in fora],
        "proximos_30_dias": len([a for a in ferias.no_intervalo(db, tenant_id, hoje + timedelta(days=1),
                                                                hoje + timedelta(days=30), com_pendentes=False)
                                 if a.data_inicio > hoje]),
        "pedidos_pendentes": db.scalar(select(func.count()).select_from(Ausencia).where(
            Ausencia.tenant_id == tenant_id, Ausencia.status == PENDENTE)) or 0,
        "ferias_vencendo": vencendo,
        "ferias_vencidas": vencidos,
        "absenteismo_percentual": round(dias_ausencia * 100 / base, 2) if base else 0.0,
        "absenteismo_dias": dias_ausencia,
        "custo_beneficios_mensal": str(ben["custo_mensal"].quantize(Decimal("0.01"))),
        "beneficiados": ben["beneficiados"],
        "onboarding_em_andamento": db.scalar(select(func.count()).select_from(ProcessoOnboarding).where(
            ProcessoOnboarding.tenant_id == tenant_id, ProcessoOnboarding.status == "andamento", ProcessoOnboarding.tipo == "onboarding")) or 0,
        "desligamentos_em_andamento": db.scalar(select(func.count()).select_from(ProcessoOnboarding).where(
            ProcessoOnboarding.tenant_id == tenant_id, ProcessoOnboarding.status == "andamento", ProcessoOnboarding.tipo == "desligamento")) or 0,
        "itens_onboarding_atrasados": len(onboarding.atrasados(db, tenant_id, hoje)),
    }
