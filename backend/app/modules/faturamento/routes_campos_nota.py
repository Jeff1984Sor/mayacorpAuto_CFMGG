"""Campos da fatura e da nota (por cliente): configuração na ficha do cliente e valores na revisão / na fatura."""

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.deps import Ctx, Operador
from app.modules.faturamento import campos_nota
from app.modules.faturamento.models import Revisao, StatusRevisao
from app.modules.rpa_nfse import fatura as faturas
from app.modules.rpa_nfse.models import Fatura, StatusFatura, Tomador
from app.modules.rpa_nfse.service import config_nfse

router = APIRouter(prefix="/faturamento", tags=["Faturamento · Campos da fatura e da nota"])

Fonte = Literal["livre", "caso_titulo", "caso_numero", "caso_processo", "campo_caso", "valor_liquido", "contrato_numero"]


class CampoNotaIn(BaseModel):
    id: str | None = Field(default=None, max_length=10)  # vazio = campo novo
    rotulo: str = Field(max_length=60)
    fonte: Fonte = "livre"
    campo_id: int | None = None  # fonte "campo_caso"
    saida: Literal["ambos", "nh", "nota"] = "ambos"
    obrigatorio: bool = False


class CampoNotaOut(BaseModel):
    id: str
    rotulo: str
    fonte: str
    campo_id: int | None = None
    saida: str
    obrigatorio: bool = False


class ConfigCamposOut(BaseModel):
    tomador_id: int
    campos: list[CampoNotaOut]
    fontes: dict[str, str] = campos_nota.FONTES
    saidas: dict[str, str] = campos_nota.SAIDAS


class ConfigCamposIn(BaseModel):
    campos: list[CampoNotaIn] = Field(default_factory=list)


class CampoValorOut(CampoNotaOut):
    valor: str = ""  # digitado (livre) ou calculado (automático)


class ValoresOut(BaseModel):
    editavel: bool
    motivo: str | None = None  # por que não dá para editar
    campos: list[CampoValorOut]
    faltando: list[str] = []  # livres obrigatórios em branco


class ValoresIn(BaseModel):
    valores: dict[str, str | None] = Field(default_factory=dict)  # id do campo → valor


def _tomador(ctx, tid: int) -> Tomador:
    t = ctx.db.get(Tomador, tid)
    if not t or t.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Cliente não encontrado.")
    return t


def _invalido(e: campos_nota.CampoInvalido):
    raise HTTPException(400, str(e)) from e


# ================================================================ configuração (ficha do cliente)
@router.get("/clientes/{tid}/campos-nota", response_model=ConfigCamposOut)
def ler_config(tid: int, ctx: Ctx):
    t = _tomador(ctx, tid)
    return ConfigCamposOut(tomador_id=t.id, campos=campos_nota.config(t))


@router.put("/clientes/{tid}/campos-nota", response_model=ConfigCamposOut)
def salvar_config(tid: int, dados: ConfigCamposIn, ctx: Operador):
    t = _tomador(ctx, tid)
    antes = campos_nota.config(t)
    try:
        novos = campos_nota.normalizar(ctx.db, ctx.tenant_id, [c.model_dump() for c in dados.campos], antes)
    except campos_nota.CampoInvalido as e:
        _invalido(e)
    t.campos_nota = novos or None
    ctx.auditar("tomador.campos_nota", "tomador", t.id, descricao=f"{t.nome}: {len(novos)} campo(s) da fatura e da nota",
                antes={"campos": antes}, depois={"campos": novos})
    ctx.db.commit()
    return ConfigCamposOut(tomador_id=t.id, campos=novos)


# ================================================================ valores na revisão
def _rev(ctx, rid: int) -> Revisao:
    r = ctx.db.get(Revisao, rid)
    if not r or r.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Revisão não encontrada.")
    return r


def _out_rev(ctx, r: Revisao) -> ValoresOut:
    campos = campos_nota.valores_da_revisao(ctx.db, r)
    aberta = r.status == StatusRevisao.em_revisao
    falta = campos_nota.faltando(campos_nota.config(campos_nota.cliente_da_revisao(r)), r.campos_valores,
                                 "nh" if r.aba == "despesas" else None)
    return ValoresOut(editavel=aberta, motivo=None if aberta else "A revisão já foi concluída: altere na fatura.",
                      campos=campos, faltando=falta)


@router.get("/revisoes/{rid}/campos-nota", response_model=ValoresOut)
def ler_valores_revisao(rid: int, ctx: Ctx):
    return _out_rev(ctx, _rev(ctx, rid))


@router.put("/revisoes/{rid}/campos-nota", response_model=ValoresOut)
def salvar_valores_revisao(rid: int, dados: ValoresIn, ctx: Operador):
    r = _rev(ctx, rid)
    if r.status != StatusRevisao.em_revisao:
        raise HTTPException(400, "Esta revisão já foi concluída: altere os campos na fatura.")
    campos = campos_nota.config(campos_nota.cliente_da_revisao(r))
    try:
        novos = campos_nota.limpar_valores(campos, dados.valores)
    except campos_nota.CampoInvalido as e:
        _invalido(e)
    antes = dict(r.campos_valores or {})
    r.campos_valores = novos or None
    r.evento("Campos da fatura preenchidos.", ctx.usuario.nome)
    ctx.auditar("faturamento.revisao.campos", "fat_revisao", r.id, descricao=f"Revisão #{r.numero}",
                antes=antes, depois=novos)
    ctx.db.commit()
    return _out_rev(ctx, r)


# ================================================================ valores na fatura (enquanto não tiver NFS-e)
def _fatura(ctx, fid: int) -> Fatura:
    f = ctx.db.get(Fatura, fid)
    if not f or f.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Fatura não encontrada.")
    return f


def _bloqueio(f: Fatura) -> str | None:
    if f.origem != "faturamento":
        return "Fatura gerada a partir da nota do arquivo: não tem campos do cliente."
    if f.nfse_id:
        return "A NFS-e já foi emitida: os campos não mudam mais."
    if f.status == StatusFatura.cancelada:
        return "Fatura cancelada."
    return None


def _out_fat(ctx, f: Fatura) -> ValoresOut:
    motivo = _bloqueio(f)
    campos = campos_nota.valores_da_fatura(ctx.db, f)
    cfg = campos_nota.config(campos_nota.cliente_da_fatura(ctx.db, f)) if f.origem == "faturamento" else []
    falta = campos_nota.faltando(cfg, f.campos_valores, "nh" if f.tipo.value == "despesas" else None)
    return ValoresOut(editavel=motivo is None, motivo=motivo, campos=campos, faltando=falta)


@router.get("/faturas/{fid}/campos-nota", response_model=ValoresOut)
def ler_valores_fatura(fid: int, ctx: Ctx):
    return _out_fat(ctx, _fatura(ctx, fid))


@router.put("/faturas/{fid}/campos-nota", response_model=ValoresOut)
def salvar_valores_fatura(fid: int, dados: ValoresIn, ctx: Operador):
    f = _fatura(ctx, fid)
    if motivo := _bloqueio(f):
        raise HTTPException(400, motivo)
    campos = campos_nota.config(campos_nota.cliente_da_fatura(ctx.db, f))
    try:
        novos = campos_nota.limpar_valores(campos, dados.valores)
    except campos_nota.CampoInvalido as e:
        _invalido(e)
    antes = dict(f.campos_valores or {})
    f.campos_valores = novos or None
    faturas.salvar_pdf(ctx.db, f, config_nfse(ctx.db, ctx.tenant_id))  # o PDF já sai com os valores novos
    ctx.auditar("faturamento.fatura.campos", "fatura", f.id, descricao=f.codigo, antes=antes, depois=novos)
    ctx.db.commit()
    return _out_fat(ctx, f)
