"""Limites da regra por hora: saldos (banco de horas e crédito do cliente), faturado × limite/estimativa e o extrato
dos movimentos, na ficha do contrato/caso. Ajuste manual de saldo só do administrador, com motivo e auditoria.
O cálculo está em limites.py."""

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.deps import Admin, Ctx
from app.core.models import Usuario
from app.modules.faturamento import limites
from app.modules.faturamento.models import RegraCobranca, RegraSaldoMov, TipoRegra
from app.modules.rpa_nfse.models import Fatura

router = APIRouter(prefix="/faturamento", tags=["Faturamento · Limites da regra"])


class MovimentoOut(BaseModel):
    id: int
    tipo: str  # banco | credito
    sentido: str  # entrada | saida
    valor: Decimal
    data: date
    descricao: str
    fatura_id: int | None
    fatura_codigo: str | None
    manual: bool
    estorno: bool
    usuario_nome: str | None


class LimitesRegraOut(BaseModel):
    regra_id: int
    resumo: dict | None
    movimentos: list[MovimentoOut]


class AjusteSaldoIn(BaseModel):
    tipo: str = Field(pattern="^(banco|credito)$")
    sentido: str = Field(pattern="^(entrada|saida)$")
    valor: Decimal = Field(gt=0, le=Decimal("9999999999"))
    motivo: str = Field(min_length=3, max_length=500)


def _regra(ctx, rid: int) -> RegraCobranca:
    r = ctx.db.get(RegraCobranca, rid)
    if not r or r.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Regra não encontrada.")
    if r.tipo != TipoRegra.hora:
        raise HTTPException(400, "Limites, banco de horas e crédito valem só para a regra por hora.")
    return r


def _out(ctx, r: RegraCobranca) -> LimitesRegraOut:
    movs = limites.extrato(ctx.db, r.id)
    faturas = {f.id: f.codigo for f in ctx.db.query(Fatura).filter(
        Fatura.id.in_({m.fatura_id for m in movs if m.fatura_id} or {0}))}
    usuarios = {u.id: u.nome for u in ctx.db.query(Usuario).filter(
        Usuario.id.in_({m.usuario_id for m in movs if m.usuario_id} or {0}))}
    return LimitesRegraOut(regra_id=r.id, resumo=limites.resumo(ctx.db, r), movimentos=[
        MovimentoOut(id=m.id, tipo=m.tipo, sentido=m.sentido, valor=m.valor, data=m.data, descricao=m.descricao,
                     fatura_id=m.fatura_id, fatura_codigo=faturas.get(m.fatura_id), manual=m.manual,
                     estorno=m.estorno_de_id is not None, usuario_nome=usuarios.get(m.usuario_id))
        for m in reversed(movs)])


@router.get("/regras/{rid}/limites", response_model=LimitesRegraOut)
def ler(rid: int, ctx: Ctx):
    return _out(ctx, _regra(ctx, rid))


@router.post("/regras/{rid}/limites/ajuste", response_model=LimitesRegraOut, status_code=201)
def ajustar(rid: int, dados: AjusteSaldoIn, ctx: Admin):
    """Ajuste manual do banco de horas ou do crédito do cliente (entra no extrato como movimento manual)."""
    if not ctx.usuario.administrador:  # o perfil de acesso libera a rota (contratos.editar); o ajuste é só do admin
        raise HTTPException(403, "Só o administrador pode ajustar o saldo do banco de horas ou do crédito.")
    r = _regra(ctx, rid)
    atual = limites.saldo(ctx.db, r.id, dados.tipo)
    nome = limites.ROTULOS[dados.tipo]
    if dados.sentido == "saida" and dados.valor > atual:
        raise HTTPException(400, f"{nome}: o saldo é {limites._brl(atual)}; a saída não pode passar dele.")
    if (dados.tipo == "banco" and dados.sentido == "entrada" and r.limite_banco and r.limite_banco_valor is not None
            and atual + dados.valor > r.limite_banco_valor):
        raise HTTPException(400, f"O banco de horas desta regra tem limite de crédito de "
                                 f"{limites._brl(r.limite_banco_valor)} (saldo {limites._brl(atual)}).")
    m = RegraSaldoMov(tenant_id=ctx.tenant_id, regra_id=r.id, tipo=dados.tipo, sentido=dados.sentido, valor=dados.valor,
                      data=date.today(), descricao=f"Ajuste manual: {dados.motivo}", manual=True, usuario_id=ctx.usuario.id)
    ctx.db.add(m)
    ctx.db.flush()
    novo = limites.saldo(ctx.db, r.id, dados.tipo)
    ctx.auditar("faturamento.regra.saldo_ajuste", "fat_regra", r.id,
                descricao=f"{nome} da regra “{r.descricao[:60]}”: {dados.sentido} de {limites._brl(dados.valor)} "
                          f"({dados.motivo})", antes={"saldo": str(atual)}, depois={"saldo": str(novo)})
    ctx.db.commit()
    return _out(ctx, r)
