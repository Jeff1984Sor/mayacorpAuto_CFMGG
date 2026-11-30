"""Rotas do pacote. `router` (registrado em app/main.py) não tem prefixo: cada assunto tem o seu sub-router.

- routes_colaboradores: /rh/colaboradores, /rh/documentos, /rh/pastas, /rh/opcoes, /rh/organograma, /rh/painel,
  /rh/configuracoes
- routes_remuneracao: /rh/colaboradores/{id}/(pagamentos|recibos|emails), /rh/pagamentos, /rh/recibos,
  /rh/modelos-recibo, /rh/modelos-email, /rh/agendamento-email
- routes_eu: /rh/eu (Meu RH)
"""

from fastapi import APIRouter

from app.modules.rh import painel_extras, routes_colaboradores, routes_eu, routes_remuneracao

router = APIRouter(tags=["RH · colaboradores"])
router.include_router(routes_eu.router)
router.include_router(painel_extras.router)  # antes do /rh/painel do núcleo
router.include_router(routes_colaboradores.router)
router.include_router(routes_remuneracao.router)
