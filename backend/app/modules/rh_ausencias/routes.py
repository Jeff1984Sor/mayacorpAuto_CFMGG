"""Rotas do pacote. `router` (registrado em app/main.py) não tem prefixo: crie sub-routers com o prefixo de cada
assunto (ex.: APIRouter(prefix="/rh/ferias")) e inclua com router.include_router(sub).
"""

from fastapi import APIRouter

router = APIRouter(tags=["RH · férias, ausências, benefícios, onboarding e portal"])
