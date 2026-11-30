"""Rotina diária dos treinamentos (o worker chama uma vez por dia, por escritório)."""

from sqlalchemy.orm import Session

from app.modules.rh_treinamentos import service


def rotina_diaria(db: Session, tenant_id: int) -> dict:
    """Vence os cursos com validade expirada (novo ciclo), matricula nos obrigatórios quem entrou ou mudou de cargo,
    manda as boas-vindas pendentes e os lembretes (comum e de prazo). Idempotente no mesmo dia."""
    vencidas = service.vencer(db, tenant_id)
    novas = service.matricular_obrigatorios(db, tenant_id)
    avisos = service.avisar_novas(db, tenant_id)
    enviados = service.lembretes(db, tenant_id)
    db.commit()
    return {"vencidas": vencidas, "matriculas_obrigatorias": len(novas), "boas_vindas": avisos, **enviados}
