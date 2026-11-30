"""Meu RH (`/rh/eu/...`, livre para qualquer usuário logado): a própria ficha (leitura), os contatos de emergência e
os dados de saúde (editáveis pela pessoa), os próprios recibos e documentos. Sempre `ctx.usuario`, nunca um id vindo
do pedido.
"""

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select

from app.core.deps import Ctx
from app.modules.rh import service
from app.modules.rh.models import DocumentoRH, RhRecibo
from app.modules.rh.routes_colaboradores import documentos_de, ficha_out, salvar_contatos
from app.modules.rh.routes_remuneracao import arquivo_recibo, recibo_out
from app.modules.rh.schemas import ColaboradorOut, DocumentosOut, EmergenciaIn, ReciboOut

router = APIRouter(prefix="/rh/eu", tags=["RH · Meu RH"])


@router.get("", response_model=ColaboradorOut)
def meus_dados(ctx: Ctx):
    out = ficha_out(ctx, ctx.usuario, remuneracao=False)
    out.equipe = []
    ctx.db.commit()
    return out


@router.put("/emergencia", response_model=ColaboradorOut)
def minha_emergencia(dados: EmergenciaIn, ctx: Ctx):
    u = ctx.usuario
    f = service.ficha(ctx.db, u)
    salvar_contatos(ctx, u, dados.contatos)
    f.alergias = (dados.alergias or "").strip() or None
    f.reside_sozinho = dados.reside_sozinho
    ctx.auditar("rh.eu.emergencia", "usuario", u.id, descricao=f"{u.nome} atualizou os dados de emergência")
    ctx.db.commit()
    return meus_dados(ctx)


@router.get("/recibos", response_model=list[ReciboOut])
def meus_recibos(ctx: Ctx):
    return [recibo_out(r) for r in ctx.db.scalars(select(RhRecibo).where(RhRecibo.usuario_id == ctx.usuario.id)
                                                  .order_by(RhRecibo.competencia.desc()))]


@router.get("/recibos/{rid}")
def meu_recibo(rid: int, ctx: Ctx, assinado: bool | None = None):
    r = ctx.db.get(RhRecibo, rid)
    if not r or r.usuario_id != ctx.usuario.id:
        raise HTTPException(404, "Recibo não encontrado.")
    return arquivo_recibo(r, ctx.usuario, assinado)


@router.get("/documentos", response_model=DocumentosOut)
def meus_documentos(ctx: Ctx):
    return documentos_de(ctx, ctx.usuario.id)


@router.get("/documentos/{did}")
def meu_documento(did: int, ctx: Ctx, download: bool = False):
    d = ctx.db.get(DocumentoRH, did)
    if not d or d.usuario_id != ctx.usuario.id or not Path(d.caminho).exists():
        raise HTTPException(404, "Documento não encontrado.")
    return FileResponse(d.caminho, filename=d.nome, media_type=d.mime or None,
                        content_disposition_type="attachment" if download else "inline")
