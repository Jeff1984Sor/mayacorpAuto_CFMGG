"""Regra de retenção de impostos de um cliente (ficha do cliente › aba Casos › Ao faturar). Ver retencao.py."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.deps import Ctx, Operador
from app.modules.faturamento import retencao
from app.modules.rpa_nfse.models import Tomador

router = APIRouter(prefix="/faturamento", tags=["Faturamento · Retenção"])


class RegraRetencaoIn(BaseModel):
    regra_retencao: str | None = Field(default=None, pattern="^(sem|com|gross_up)$")  # vazio = a do escritório


class RegraRetencaoOut(BaseModel):
    tomador_id: int
    regra_retencao: str | None  # a do cliente (vazio = segue o escritório)
    regra_escritorio: str
    regra_valendo: str


def _cliente(ctx, tid: int) -> Tomador:
    t = ctx.db.get(Tomador, tid)
    if not t or t.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Cliente não encontrado.")
    return t


def _out(ctx, t: Tomador) -> RegraRetencaoOut:
    escritorio = retencao.regra_do_escritorio(ctx.db, ctx.tenant_id)
    return RegraRetencaoOut(tomador_id=t.id, regra_retencao=t.regra_retencao, regra_escritorio=escritorio,
                            regra_valendo=t.regra_retencao or escritorio)


@router.get("/clientes/{tid}/regra-retencao", response_model=RegraRetencaoOut)
def ler(tid: int, ctx: Ctx):
    return _out(ctx, _cliente(ctx, tid))


@router.put("/clientes/{tid}/regra-retencao", response_model=RegraRetencaoOut)
def salvar(tid: int, dados: RegraRetencaoIn, ctx: Operador):
    t = _cliente(ctx, tid)
    antes = t.regra_retencao
    if dados.regra_retencao != antes:
        t.regra_retencao = dados.regra_retencao
        ctx.auditar("faturamento.cliente.retencao", "tomador", t.id,
                    descricao=f"Regra de retenção de {t.nome}: "
                              + (retencao.ROTULOS[dados.regra_retencao] if dados.regra_retencao else "padrão do escritório"),
                    antes={"regra_retencao": antes}, depois={"regra_retencao": dados.regra_retencao})
        ctx.db.commit()
    return _out(ctx, t)
