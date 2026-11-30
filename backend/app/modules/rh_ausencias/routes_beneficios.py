"""Rotas de benefícios (tela RH › Benefícios). Permissão: rh_beneficios (ver / editar)."""

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.core.deps import Contexto, Ctx
from app.core.schemas import Mensagem, Schema
from app.modules.financas.models import CategoriaFinanceira, ContaPagar, Subcategoria, TipoCategoria
from app.modules.rh_ausencias import beneficios as service
from app.modules.rh_ausencias import comum
from app.modules.rh_ausencias.models import Beneficio, TipoBeneficio
from app.modules.rh_ausencias.routes_ferias import PessoaOut, pessoas, regra

router = APIRouter(prefix="/rh/beneficios", tags=["RH · benefícios"])


class TipoBenOut(Schema):
    id: int
    nome: str
    descricao: str | None
    periodicidade: str
    valor_padrao: Decimal
    gera_conta_pagar: bool
    categoria_id: int | None
    subcategoria_id: int | None
    ativo: bool
    em_uso: int = 0
    custo_mensal: Decimal = Decimal(0)


class TipoBenIn(BaseModel):
    nome: str = Field(min_length=1, max_length=80)
    descricao: str | None = Field(None, max_length=200)
    periodicidade: str = Field("mensal", pattern="^(mensal|anual|unico)$")
    valor_padrao: Decimal = Field(Decimal(0), ge=0, max_digits=12, decimal_places=2)
    gera_conta_pagar: bool = True
    categoria_id: int | None = None
    subcategoria_id: int | None = None
    ativo: bool = True


class BeneficioOut(Schema):
    id: int
    usuario_id: int
    usuario_nome: str = ""
    tipo_id: int
    tipo_nome: str = ""
    periodicidade: str = ""
    valor: Decimal
    desconto_colaborador: Decimal
    custo_mensal: Decimal = Decimal(0)
    inicio: date
    fim: date | None
    ativo: bool
    vigente: bool = False
    observacao: str | None
    contas_abertas: int = 0
    contas_pagas: int = 0


class BeneficioIn(BaseModel):
    usuario_id: int
    tipo_id: int
    valor: Decimal | None = Field(None, ge=0, max_digits=12, decimal_places=2)
    desconto_colaborador: Decimal = Field(Decimal(0), ge=0, max_digits=12, decimal_places=2)
    inicio: date
    fim: date | None = None
    primeiro_vencimento: date | None = None
    observacao: str | None = Field(None, max_length=200)


class BeneficioEdit(BaseModel):
    valor: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    desconto_colaborador: Decimal = Field(Decimal(0), ge=0, max_digits=12, decimal_places=2)
    observacao: str | None = Field(None, max_length=200)


class EncerrarIn(BaseModel):
    fim: date | None = None


class ConcedidoOut(Schema):
    beneficio: BeneficioOut
    contas: int
    mensagem: str


def ben_out(ctx: Contexto, lista: list[Beneficio]) -> list[BeneficioOut]:
    nomes = comum.nomes(ctx.db, {b.usuario_id for b in lista})
    grupos = {b.grupo_recorrencia for b in lista if b.grupo_recorrencia}
    contas: dict[str, tuple[int, int]] = {}
    if grupos:
        for g, pago, n in ctx.db.execute(select(ContaPagar.grupo_recorrencia, ContaPagar.data_pagamento.is_not(None),
                                                func.count()).where(ContaPagar.grupo_recorrencia.in_(grupos))
                                         .group_by(ContaPagar.grupo_recorrencia, ContaPagar.data_pagamento.is_not(None))):
            ab, pg = contas.get(g, (0, 0))
            contas[g] = (ab, pg + n) if pago else (ab + n, pg)
    hoje = date.today()
    out = []
    for b in lista:
        ab, pg = contas.get(b.grupo_recorrencia or "", (0, 0))
        if not b.grupo_recorrencia and b.conta_pagar_id and (c := ctx.db.get(ContaPagar, b.conta_pagar_id)):
            ab, pg = (0, 1) if c.data_pagamento else (1, 0)
        out.append(BeneficioOut.model_validate(b).model_copy(update={
            "usuario_nome": nomes.get(b.usuario_id, ""), "tipo_nome": b.tipo.nome, "periodicidade": b.tipo.periodicidade,
            "custo_mensal": service.custo_mensal(b), "vigente": service.vigente(b, hoje), "contas_abertas": ab,
            "contas_pagas": pg}))
    return out


def _get(ctx: Contexto, bid: int) -> Beneficio:
    b = ctx.db.get(Beneficio, bid)
    if not b or b.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Benefício não encontrado.")
    return b


@router.get("/pessoas", response_model=list[PessoaOut])
def listar_pessoas(ctx: Ctx, todos: bool = False):
    return pessoas(ctx, todos)


class CategoriaOut(Schema):
    id: int
    nome: str
    subcategorias: list[dict] = []


@router.get("/categorias", response_model=list[CategoriaOut])
def categorias(ctx: Ctx):
    """Categorias de despesa do Financeiro (para as contas a pagar dos benefícios)."""
    cats = list(ctx.db.scalars(select(CategoriaFinanceira).where(
        CategoriaFinanceira.tenant_id == ctx.tenant_id, CategoriaFinanceira.tipo == TipoCategoria.despesa,
        CategoriaFinanceira.ativo).order_by(CategoriaFinanceira.nome)))
    subs: dict[int, list[dict]] = {}
    if cats:
        for s in ctx.db.scalars(select(Subcategoria).where(Subcategoria.categoria_id.in_([c.id for c in cats]))
                                .order_by(Subcategoria.nome)):
            subs.setdefault(s.categoria_id, []).append({"id": s.id, "nome": s.nome})
    return [CategoriaOut(id=c.id, nome=c.nome, subcategorias=subs.get(c.id, [])) for c in cats]


class ResumoBenOut(Schema):
    custo_mensal: Decimal
    beneficiados: int
    concessoes: int
    por_tipo: list[dict]


@router.get("/resumo", response_model=ResumoBenOut)
def resumo(ctx: Ctx):
    return service.resumo(ctx.db, ctx.tenant_id)


@router.get("", response_model=list[BeneficioOut])
def listar(ctx: Ctx, usuario_id: int | None = None, tipo_id: int | None = None, situacao: str = "ativos"):
    q = select(Beneficio).where(Beneficio.tenant_id == ctx.tenant_id)
    if usuario_id:
        q = q.where(Beneficio.usuario_id == usuario_id)
    if tipo_id:
        q = q.where(Beneficio.tipo_id == tipo_id)
    lista = list(ctx.db.scalars(q.order_by(Beneficio.inicio.desc(), Beneficio.id.desc())))
    hoje = date.today()
    if situacao == "ativos":
        lista = [b for b in lista if b.ativo and (b.fim is None or b.fim >= hoje)]
    elif situacao == "encerrados":
        lista = [b for b in lista if not (b.ativo and (b.fim is None or b.fim >= hoje))]
    return sorted(ben_out(ctx, lista), key=lambda b: (b.usuario_nome, b.tipo_nome))


@router.post("", response_model=ConcedidoOut, status_code=201)
def conceder(body: BeneficioIn, ctx: Ctx):
    with regra():
        b, n = service.conceder(ctx.db, ctx.tenant_id, ctx.usuario, usuario_id=body.usuario_id, tipo_id=body.tipo_id,
                                valor=body.valor, desconto_colaborador=body.desconto_colaborador, inicio=body.inicio,
                                fim=body.fim, observacao=body.observacao, primeiro_vencimento=body.primeiro_vencimento)
    ctx.auditar("rh.beneficio.conceder", "rh_beneficio", b.id, descricao=f"{b.tipo.nome} · R$ {b.valor}",
                depois={"usuario_id": b.usuario_id, "contas": n})
    ctx.db.commit()
    msg = f"{b.tipo.nome} concedido." + (f" {n} conta(s) a pagar gerada(s) no Financeiro." if n else "")
    return ConcedidoOut(beneficio=ben_out(ctx, [b])[0], contas=n, mensagem=msg)


@router.put("/{bid}", response_model=BeneficioOut)
def editar(bid: int, body: BeneficioEdit, ctx: Ctx):
    b = _get(ctx, bid)
    if body.desconto_colaborador > body.valor:
        raise HTTPException(400, "O desconto do colaborador não pode ser maior que o valor.")
    antes = {"valor": str(b.valor), "desconto_colaborador": str(b.desconto_colaborador)}
    mudou = (b.valor, b.desconto_colaborador) != (body.valor, body.desconto_colaborador)
    b.valor, b.desconto_colaborador = body.valor, body.desconto_colaborador
    b.observacao = (body.observacao or "").strip() or None
    ctx.db.flush()
    if mudou:
        service.atualizar_valor(ctx.db, ctx.tenant_id, b)
    ctx.auditar("rh.beneficio.editar", "rh_beneficio", b.id, descricao=b.tipo.nome, antes=antes,
                depois={"valor": str(b.valor), "desconto_colaborador": str(b.desconto_colaborador)})
    ctx.db.commit()
    return ben_out(ctx, [b])[0]


@router.post("/{bid}/encerrar", response_model=Mensagem)
def encerrar(bid: int, body: EncerrarIn, ctx: Ctx):
    b = _get(ctx, bid)
    fim = body.fim or date.today()
    if fim < b.inicio:
        raise HTTPException(400, "O fim não pode ser antes do início.")
    n = service.encerrar(ctx.db, b, fim)
    ctx.auditar("rh.beneficio.encerrar", "rh_beneficio", b.id, descricao=f"{b.tipo.nome} até {fim:%d/%m/%Y}")
    ctx.db.commit()
    return Mensagem(mensagem=f"{b.tipo.nome} encerrado em {fim:%d/%m/%Y}." + (f" {n} conta(s) em aberto apagada(s)." if n else ""))


@router.delete("/{bid}", response_model=Mensagem)
def excluir(bid: int, ctx: Ctx):
    """Só para lançamento errado: apaga o benefício e as contas em aberto. Com conta paga, use Encerrar."""
    b = _get(ctx, bid)
    if ben_out(ctx, [b])[0].contas_pagas:
        raise HTTPException(400, "O benefício tem conta paga: encerre em vez de excluir (o histórico fica).")
    n = 0
    for c in service._contas_abertas(ctx.db, b):
        n += service.financas.excluir_conta(ctx.db, c, "uma")
    ctx.auditar("rh.beneficio.excluir", "rh_beneficio", b.id, descricao=f"{b.tipo.nome} · R$ {b.valor}")
    ctx.db.delete(b)
    ctx.db.commit()
    return Mensagem(mensagem="Benefício excluído." + (f" {n} conta(s) em aberto apagada(s)." if n else ""))


# ------------------------------------------------------------------ tipos
@router.get("/tipos", response_model=list[TipoBenOut])
def listar_tipos(ctx: Ctx, ativos: bool = False):
    q = select(TipoBeneficio).where(TipoBeneficio.tenant_id == ctx.tenant_id)
    if ativos:
        q = q.where(TipoBeneficio.ativo)
    tipos = list(ctx.db.scalars(q.order_by(TipoBeneficio.nome)))
    vigentes = service.ativos(ctx.db, ctx.tenant_id)
    return [TipoBenOut.model_validate(t).model_copy(update={
        "em_uso": sum(1 for b in vigentes if b.tipo_id == t.id),
        "custo_mensal": sum((service.custo_mensal(b) for b in vigentes if b.tipo_id == t.id), Decimal(0))}) for t in tipos]


def _aplicar_tipo(ctx: Contexto, t: TipoBeneficio, body: TipoBenIn) -> None:
    if body.categoria_id:
        c = ctx.db.get(CategoriaFinanceira, body.categoria_id)
        if not c or c.tenant_id != ctx.tenant_id:
            raise HTTPException(400, "Categoria não encontrada.")
    if body.subcategoria_id:
        s = ctx.db.get(Subcategoria, body.subcategoria_id)
        if not s or s.categoria_id != body.categoria_id:
            raise HTTPException(400, "A subcategoria não pertence à categoria escolhida.")
    for k, v in body.model_dump().items():
        setattr(t, k, v.strip() if isinstance(v, str) else v)


@router.post("/tipos", response_model=TipoBenOut, status_code=201)
def criar_tipo(body: TipoBenIn, ctx: Ctx):
    t = TipoBeneficio(tenant_id=ctx.tenant_id)
    _aplicar_tipo(ctx, t, body)
    ctx.db.add(t)
    ctx.db.flush()
    ctx.auditar("rh.tipo_beneficio.criar", "rh_ben_tipo", t.id, descricao=t.nome)
    ctx.db.commit()
    return TipoBenOut.model_validate(t)


def _get_tipo(ctx: Contexto, tid: int) -> TipoBeneficio:
    t = ctx.db.get(TipoBeneficio, tid)
    if not t or t.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Tipo não encontrado.")
    return t


@router.put("/tipos/{tid}", response_model=TipoBenOut)
def editar_tipo(tid: int, body: TipoBenIn, ctx: Ctx):
    t = _get_tipo(ctx, tid)
    _aplicar_tipo(ctx, t, body)
    ctx.auditar("rh.tipo_beneficio.editar", "rh_ben_tipo", t.id, descricao=t.nome, depois=body.model_dump(mode="json"))
    ctx.db.commit()
    return TipoBenOut.model_validate(t)


@router.delete("/tipos/{tid}", response_model=Mensagem)
def excluir_tipo(tid: int, ctx: Ctx):
    t = _get_tipo(ctx, tid)
    ctx.auditar("rh.tipo_beneficio.excluir", "rh_ben_tipo", t.id, descricao=t.nome)
    if ctx.db.scalar(select(Beneficio.id).where(Beneficio.tipo_id == t.id).limit(1)):
        t.ativo = False
        msg = "Tipo desativado (já foi concedido; o histórico fica)."
    else:
        ctx.db.delete(t)
        msg = "Tipo excluído."
    ctx.db.commit()
    return Mensagem(mensagem=msg)
