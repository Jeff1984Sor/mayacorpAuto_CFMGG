"""Rotina diária do ponto, do desempenho e do recrutamento (o worker chama uma vez por dia, por escritório).

- Desempenho: lembra quem ainda não fez a autoavaliação (3 dias antes do prazo e no dia) e o avaliador que ainda não
  avaliou (3 dias antes do prazo do gestor e no dia).
- Ponto: no dia 1º, lembra o RH dos ajustes de ponto pendentes do mês que terminou (eles impedem o fechamento).
- Recrutamento: lembra o entrevistador das entrevistas de amanhã.
"""

from datetime import date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.models import Usuario
from app.modules.rh_ponto.comum import BRASILIA, avisar, hoje
from app.modules.rh_ponto.desempenho.models import DesempAvaliacao, DesempCiclo
from app.modules.rh_ponto.models import PontoAjuste
from app.modules.rh_ponto.recrutamento.models import RecrutCandidato, RecrutCandidatura, RecrutEntrevista, RecrutVaga

ANTECEDENCIA = 3


def _no_dia(prazo: date, dia: date) -> bool:
    return (prazo - dia).days in (ANTECEDENCIA, 0)


def rotina_diaria(db: Session, tenant_id: int, dia: date | None = None) -> dict:
    dia = dia or hoje()
    r = {"lembretes_autoavaliacao": 0, "lembretes_gestor": 0, "lembretes_entrevista": 0, "aviso_ajustes": 0}

    for c in db.scalars(select(DesempCiclo).where(DesempCiclo.tenant_id == tenant_id, DesempCiclo.status == "aberto")):
        if _no_dia(c.prazo_auto, dia):
            for av in db.scalars(select(DesempAvaliacao).where(DesempAvaliacao.ciclo_id == c.id, DesempAvaliacao.status == "pendente_auto")):
                u = db.get(Usuario, av.avaliado_id)
                if u and u.acesso_sistema and avisar(db, tenant_id, [u.email], f"Lembrete: autoavaliação do ciclo {c.nome}",
                                                     f"Olá, {u.nome}.\n\nO prazo da sua autoavaliação é {c.prazo_auto:%d/%m/%Y}. "
                                                     "Faça em Meu RH › Avaliação."):
                    r["lembretes_autoavaliacao"] += 1
        if _no_dia(c.prazo_gestor, dia):
            pend: dict[int, int] = {}
            for av in db.scalars(select(DesempAvaliacao).where(DesempAvaliacao.ciclo_id == c.id, DesempAvaliacao.status != "concluida",
                                                         DesempAvaliacao.avaliador_id.is_not(None))):
                pend[av.avaliador_id] = pend.get(av.avaliador_id, 0) + 1
            for uid, n in pend.items():
                g = db.get(Usuario, uid)
                if g and avisar(db, tenant_id, [g.email], f"Lembrete: {n} avaliação(ões) da sua equipe ({c.nome})",
                                f"Olá, {g.nome}.\n\nO prazo para avaliar a sua equipe é {c.prazo_gestor:%d/%m/%Y}. "
                                "Avalie em Meu RH › Avaliação › Minha equipe."):
                    r["lembretes_gestor"] += 1

    if dia.day == 1:
        fim = dia - timedelta(days=1)
        n = db.scalar(select(func.count(PontoAjuste.id)).where(
            PontoAjuste.tenant_id == tenant_id, PontoAjuste.status == "pendente",
            PontoAjuste.data >= fim.replace(day=1), PontoAjuste.data <= fim)) or 0
        if n:
            from app.core.models import ConfigNotificacao

            cfg = db.get(ConfigNotificacao, tenant_id)
            destinos = list(getattr(cfg, "avisos_destinatarios", None) or [])
            if avisar(db, tenant_id, destinos, f"{n} ajuste(s) de ponto pendente(s) de {fim:%m/%Y}",
                      f"Há {n} pedido(s) de ajuste de ponto de {fim:%m/%Y} esperando decisão. Eles impedem o fechamento "
                      "do mês em RH › Ponto."):
                r["aviso_ajustes"] = n

    amanha = dia + timedelta(days=1)
    ini = datetime.combine(amanha, time.min, BRASILIA)
    for e, nome, titulo in db.execute(
            select(RecrutEntrevista, RecrutCandidato.nome, RecrutVaga.titulo).join(RecrutCandidatura, RecrutCandidatura.id == RecrutEntrevista.candidatura_id)
            .join(RecrutCandidato, RecrutCandidato.id == RecrutCandidatura.candidato_id).join(RecrutVaga, RecrutVaga.id == RecrutCandidatura.vaga_id)
            .where(RecrutEntrevista.tenant_id == tenant_id, RecrutEntrevista.realizada.is_(False), RecrutEntrevista.entrevistador_id.is_not(None),
                   RecrutEntrevista.data_hora >= ini, RecrutEntrevista.data_hora < ini + timedelta(days=1))):
        u = db.get(Usuario, e.entrevistador_id)
        local = e.data_hora.astimezone(BRASILIA)
        if u and avisar(db, tenant_id, [u.email], f"Entrevista amanhã: {nome} ({titulo})",
                        f"Olá, {u.nome}.\n\nAmanhã às {local:%H:%M} você entrevista {nome} para a vaga {titulo}."
                        + (f"\n\nLocal / link: {e.local_ou_link}" if e.local_ou_link else "")):
            r["lembretes_entrevista"] += 1
    return r
