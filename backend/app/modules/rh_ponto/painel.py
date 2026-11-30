"""Indicadores do ponto, do desempenho e do recrutamento para o Painel de RH."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.rh_ponto import ponto
from app.modules.rh_ponto.comum import equipe, hoje
from app.modules.rh_ponto.desempenho.routes import pendencias
from app.modules.rh_ponto.models import PontoAjuste
from app.modules.rh_ponto.recrutamento.models import RecrutCandidatura, RecrutVaga
from app.modules.rh_ponto.recrutamento.routes import vagas_abertas


def indicadores(db: Session, tenant_id: int) -> dict:
    pessoas = equipe(db, tenant_id)
    h = hoje()
    bancos = [ponto.banco_de_horas(db, u.id) for u in pessoas]
    bateram = sum(1 for u in pessoas if ponto.batidas_do_periodo(db, u.id, h, h).get(h, {}).get("entrada"))
    aval = pendencias(db, tenant_id)
    return {
        "ponto": {
            "bateram_hoje": bateram, "colaboradores": len(pessoas),
            "ajustes_pendentes": db.scalar(select(func.count(PontoAjuste.id)).where(
                PontoAjuste.tenant_id == tenant_id, PontoAjuste.status == "pendente")) or 0,
            "banco_horas_positivo_min": sum(b for b in bancos if b > 0),
            "banco_horas_negativo_min": sum(b for b in bancos if b < 0),
        },
        "desempenho": {"avaliacoes_pendentes": aval["pendente_auto"] + aval["pendente_gestor"], **aval},
        "recrutamento": {
            "vagas_abertas": vagas_abertas(db, tenant_id),
            "candidatos_em_processo": db.scalar(select(func.count(RecrutCandidatura.id)).join(RecrutVaga).where(
                RecrutVaga.tenant_id == tenant_id, RecrutVaga.status == "aberta", RecrutCandidatura.status == "em_processo")) or 0,
        },
    }
