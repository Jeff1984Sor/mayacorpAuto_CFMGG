"""Rotas do pacote. `router` (registrado em app/main.py) não tem prefixo: cada assunto tem o seu sub-router.

- `/rh/treinamentos/...`: gestão (permissão rh_treinamentos);
- `/rh/eu/treinamentos/...`: a própria pessoa fazendo os cursos (Meu RH);
- `/public/treinamentos/certificado`: validação do certificado, sem login (link do QR Code).
"""

import jwt
from fastapi import APIRouter
from fastapi.responses import HTMLResponse
from sqlalchemy import select

from app.core.deps import DB
from app.modules.rh_treinamentos import certificado as cert_mod
from app.modules.rh_treinamentos import routes_eu, routes_gestao
from app.modules.rh_treinamentos.models import TrnCertificado

router = APIRouter(tags=["RH · treinamentos"])
publico = APIRouter(prefix="/public/treinamentos", tags=["público"])


@publico.get("/certificado", response_class=HTMLResponse)
def validar_certificado(token: str, db: DB):
    try:
        codigo = cert_mod.codigo_do_token(token)
    except jwt.PyJWTError:
        return HTMLResponse(cert_mod.pagina_validacao(db, None), status_code=404)
    cert = db.scalar(select(TrnCertificado).where(TrnCertificado.codigo == codigo))
    return HTMLResponse(cert_mod.pagina_validacao(db, cert), status_code=200 if cert else 404)


router.include_router(routes_gestao.router)
router.include_router(routes_eu.router)
router.include_router(publico)
