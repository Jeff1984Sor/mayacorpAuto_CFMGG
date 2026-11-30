"""Rotas do pacote. `router` (registrado em app/main.py) não tem prefixo: cada assunto tem o seu sub-router.

- /rh/ponto, /rh/eu/ponto, /rh/eu/equipe: ponto e jornada (routes_ponto.py)
- /rh/desempenho, /rh/eu/desempenho: avaliação de desempenho (desempenho/routes.py)
- /rh/recrutamento, /public/vagas: recrutamento e portal público de vagas (recrutamento/routes.py)
"""

from fastapi import APIRouter

from app.modules.rh_ponto import routes_ponto
from app.modules.rh_ponto.desempenho import routes as desempenho
from app.modules.rh_ponto.recrutamento import routes as recrutamento

router = APIRouter(tags=["RH · ponto, desempenho e recrutamento"])
for sub in (routes_ponto.rh, routes_ponto.eu, desempenho.rh, desempenho.eu, recrutamento.rh, recrutamento.publico):
    router.include_router(sub)
