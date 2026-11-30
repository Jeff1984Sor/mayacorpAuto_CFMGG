"""Rotas do pacote. `router` (registrado em app/main.py) não tem prefixo: cada assunto tem o seu sub-router.

- /rh/ferias, /rh/ausencias, /rh/tipos-ausencia, /rh/periodos  → rh_ausencias (aprovar/recusar → rh_ausencias.aprovar)
- /rh/beneficios → rh_beneficios · /rh/onboarding → rh_onboarding · /rh/eu → livre (o próprio usuário, Meu RH)
"""

from fastapi import APIRouter

from app.modules.rh_ausencias import routes_beneficios, routes_eu, routes_ferias, routes_onboarding

router = APIRouter(tags=["RH · férias, ausências, benefícios, onboarding e portal"])

for sub in (routes_ferias.ferias_router, routes_ferias.ausencias_router, routes_ferias.tipos_router,
            routes_ferias.periodos_router, routes_beneficios.router, routes_onboarding.router, routes_eu.router):
    router.include_router(sub)
