"""Histórico de versões da revisão: lista, consulta de uma versão (com o que mudou) e restaurar."""

from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select

from app.core.deps import Ctx, Operador
from app.modules.faturamento import revisao_versoes as rv
from app.modules.faturamento import service
from app.modules.faturamento.models import Revisao, RevisaoVersao, StatusRevisao
from app.modules.rpa_nfse.models import Fatura

router = APIRouter(prefix="/faturamento", tags=["Faturamento · Revisão"])


class VersaoResumoOut(BaseModel):
    numero: int
    tipo: str
    rotulo: str
    criado_em: datetime
    atualizado_em: datetime
    usuario_nome: str | None = None
    resumo: list[str] = []
    total: Decimal
    qtd_itens: int
    fatura_id: int | None = None
    fatura_codigo: str | None = None
    reconstruida: bool = False
    atual: bool = False


class VersaoItemOut(BaseModel):
    id: int | None = None
    chave: str
    tipo: str
    data: str | None = None
    descricao: str | None = None
    profissional: str | None = None
    caso_id: int | None = None
    caso_numero: int | None = None
    caso_titulo: str | None = None
    parcela: str | None = None
    quantidade: Decimal | None = None
    valor_unitario: Decimal | None = None
    valor: Decimal
    valor_original: Decimal | None = None
    excluido: bool = False
    manual: bool = False
    detalhe: str | None = None
    mudanca: str | None = None  # novo | alterado | excluido | reincluido | removido
    campos: list[str] = []  # o que foi alterado
    anterior: dict = {}  # valor anterior dos campos alterados


class VersaoOut(VersaoResumoOut):
    observacao: str | None = None
    observacao_anterior: str | None = None
    comparada_com: int | None = None
    itens: list[VersaoItemOut]
    pode_restaurar: bool = False


class RestaurarOut(BaseModel):
    mensagem: str
    versao: int | None = None
    avisos: list[str] = []


def _rev(ctx, rid: int) -> Revisao:
    r = ctx.db.get(Revisao, rid)
    if not r or r.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Revisão não encontrada.")
    return r


def _resumo(ctx, v: RevisaoVersao, ultima: int) -> dict:
    fat = ctx.db.get(Fatura, v.fatura_id) if v.fatura_id else None
    return dict(numero=v.numero, tipo=v.tipo, rotulo=rv.ROTULOS.get(v.tipo, v.tipo), criado_em=v.criado_em,
                atualizado_em=v.atualizado_em, usuario_nome=v.usuario_nome, resumo=v.resumo or [], total=v.total,
                qtd_itens=v.qtd_itens, fatura_id=v.fatura_id, fatura_codigo=fat.codigo if fat else None,
                reconstruida=v.reconstruida, atual=v.numero == ultima)


def _lista(ctx, r: Revisao) -> list[RevisaoVersao]:
    vs = rv.versoes(ctx.db, r)
    if not vs:  # revisão de antes do histórico: reconstrói na primeira leitura
        rv.garantir_original(ctx.db, r, com_atual=True)
        ctx.db.commit()
        vs = rv.versoes(ctx.db, r)
    return vs


@router.get("/revisoes/{rid}/versoes", response_model=list[VersaoResumoOut])
def listar_versoes(rid: int, ctx: Ctx):
    r = _rev(ctx, rid)
    vs = _lista(ctx, r)
    ultima = vs[-1].numero if vs else 0
    return [_resumo(ctx, v, ultima) for v in reversed(vs)]


@router.get("/revisoes/{rid}/versoes/{numero}", response_model=VersaoOut)
def ler_versao(rid: int, numero: int, ctx: Ctx,
               comparar: str = Query("anterior", pattern="^(anterior|original|nenhuma)$")):
    """Os lançamentos como estavam na versão, com o que mudou em relação à anterior (ou à original)."""
    r = _rev(ctx, rid)
    vs = {v.numero: v for v in _lista(ctx, r)}
    v = vs.get(numero)
    if not v:
        raise HTTPException(404, "Versão não encontrada.")
    base = None
    if comparar == "original" and numero != min(vs):
        base = vs[min(vs)]
    elif comparar == "anterior":
        base = max((x for n, x in vs.items() if n < numero), key=lambda x: x.numero, default=None)
    ultima = max(vs)
    return VersaoOut(**_resumo(ctx, v, ultima), observacao=v.observacao,
                     observacao_anterior=base.observacao if base else None, comparada_com=base.numero if base else None,
                     itens=rv.comparar(base.itens if base else None, v.itens or []),
                     pode_restaurar=r.status == StatusRevisao.em_revisao and numero != ultima)


@router.post("/revisoes/{rid}/versoes/{numero}/restaurar", response_model=RestaurarOut)
def restaurar_versao(rid: int, numero: int, ctx: Operador):
    r = _rev(ctx, rid)
    v = ctx.db.scalar(select(RevisaoVersao).where(RevisaoVersao.revisao_id == r.id, RevisaoVersao.numero == numero))
    if not v:
        raise HTTPException(404, "Versão não encontrada.")
    try:
        nova, avisos = rv.restaurar(ctx.db, r, v, ctx.usuario)
    except service.RegraFaturamento as e:
        ctx.db.rollback()
        raise HTTPException(400, str(e)) from e
    if not nova:
        ctx.db.rollback()
        return RestaurarOut(mensagem="A revisão já está igual a esta versão.", avisos=avisos)
    r.evento(f"Restaurada a versão {numero}." + (f" {len(avisos)} item(ns) não voltaram." if avisos else ""), ctx.usuario.nome)
    ctx.auditar("faturamento.revisao.restaurar_versao", "fat_revisao", r.id,
                descricao=f"Revisão #{r.numero}: versão {numero} restaurada (nova versão {nova.numero})")
    ctx.db.commit()
    return RestaurarOut(mensagem=f"Versão {numero} restaurada.", versao=nova.numero, avisos=avisos)
