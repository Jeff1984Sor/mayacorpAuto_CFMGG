"""Rotinas automáticas de todos os módulos do RH, chamadas pelo worker no banco de cada escritório.

- `a_cada_ciclo`: RH núcleo (e-mail de pagamento agendado no dia/hora configurados e avisos de aniversário/tempo de
  casa). A própria rotina confere dia e hora e não repete (competência enviada e AvisoComemoracao), então pode rodar
  várias vezes por dia; o worker chama a cada 10 minutos.
- `uma_vez_por_dia`: férias/benefícios/onboarding, ponto/desempenho/recrutamento e treinamentos. Essas mandam
  lembretes sem marcar "já enviado", então rodam uma vez por dia por escritório (o worker guarda o dia), a partir das 8h.
Um módulo com erro não impede os outros (cada um em sua sessão). Módulo fora do plano do escritório não roda
(`tenancy.tem_recurso`; um banco só e o admin da MayaCorp têm tudo).
"""

import logging
from collections.abc import Callable

from sqlalchemy import select

from app.core import tenancy
from app.core.db import SessionLocal
from app.core.models import Tenant

log = logging.getLogger("rh.rotinas")


def _rodar(nome: str, fn: Callable) -> None:
    with SessionLocal() as db:
        tenants = list(db.scalars(select(Tenant.id)))
    for tid in tenants:
        try:
            with SessionLocal() as db:
                r = fn(db, tid)
                db.commit()
            if r:
                log.info("RH · %s (tenant %s): %s", nome, tid, r)
        except Exception:
            log.exception("RH · %s falhou (tenant %s)", nome, tid)


def a_cada_ciclo() -> None:
    from app.modules.rh import rotina as rh

    if tenancy.tem_recurso("rh"):
        _rodar("e-mails agendados e avisos", rh.rotina_diaria)


def uma_vez_por_dia() -> None:
    from app.modules.rh_ausencias import rotina as ausencias
    from app.modules.rh_ponto import rotina as ponto
    from app.modules.rh_treinamentos import rotina as treinamentos

    if tenancy.tem_recurso("rh_ferias"):
        _rodar("férias, benefícios e onboarding", ausencias.rotina_diaria)
    if tenancy.tem_recurso("rh_ponto") or tenancy.tem_recurso("rh_talentos"):  # a rotina leva ponto, desempenho e recrutamento
        _rodar("ponto, desempenho e recrutamento", ponto.rotina_diaria)
    if tenancy.tem_recurso("rh_talentos"):
        _rodar("treinamentos", treinamentos.rotina_diaria)
