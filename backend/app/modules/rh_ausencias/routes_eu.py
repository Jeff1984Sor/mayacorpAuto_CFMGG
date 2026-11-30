"""Meu RH (portal do colaborador): férias, ausências, benefícios e itens de onboarding da própria pessoa.

Rotas `/rh/eu/...` são livres no mapa de permissões: tudo aqui usa `ctx.usuario` e só devolve o que é dele (ou o que
ele decide/é responsável). Decidir pedido pelo portal confere `ferias.pode_decidir` (aprovadores do tipo, do RH,
gestor direto ou quem tem a permissão de aprovar).
"""

from datetime import date
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select

from app.core.deps import Contexto, Ctx
from app.core.schemas import Schema
from app.modules.rh_ausencias import beneficios, ferias, onboarding
from app.modules.rh_ausencias.models import Beneficio, ItemOnboarding, ProcessoOnboarding, TipoAusencia
from app.modules.rh_ausencias.routes_beneficios import BeneficioOut, ben_out
from app.modules.rh_ausencias.routes_ferias import (
    AusenciaDetalhe,
    AusenciaOut,
    DecisaoIn,
    FeriasPessoaOut,
    aus_detalhe,
    aus_out,
    decidir,
    ferias_da_pessoa,
    get_andamento,
    get_ausencia,
    ler_anexo,
    regra,
)
from app.modules.rh_ausencias.routes_onboarding import ItemOut, MarcarIn, ProcessoOut, get_item, itens_out, proc_out

router = APIRouter(prefix="/rh/eu", tags=["RH · Meu RH"])


class TipoParaPedir(Schema):
    id: int
    nome: str
    cor: str
    desconta_ferias: bool
    exige_anexo: bool
    exige_aprovacao: bool
    reserva_de_ferias: bool


class MinhasFeriasOut(Schema):
    ferias: FeriasPessoaOut
    tipos: list[TipoParaPedir]
    aprovacoes: int


def _meu(ctx: Contexto, aid: int):
    a = get_ausencia(ctx, aid)
    if a.usuario_id != ctx.usuario.id:
        raise HTTPException(404, "Pedido não encontrado.")
    return a


@router.get("/ferias", response_model=MinhasFeriasOut)
def minhas_ferias(ctx: Ctx):
    ferias.garantir_tipos(ctx.db, ctx.tenant_id)
    tipos = ctx.db.scalars(select(TipoAusencia).where(TipoAusencia.tenant_id == ctx.tenant_id, TipoAusencia.ativo)
                           .order_by(TipoAusencia.nome))
    aprov = len(ferias.pendentes_para(ctx.db, ctx.tenant_id, ctx.usuario))
    return MinhasFeriasOut(ferias=ferias_da_pessoa(ctx, ctx.usuario), tipos=[TipoParaPedir.model_validate(t) for t in tipos],
                           aprovacoes=aprov)


@router.post("/ausencias", response_model=AusenciaDetalhe, status_code=201)
async def pedir(ctx: Ctx, tipo_id: int = Form(...), data_inicio: date = Form(...), data_fim: date = Form(...),
                meio_periodo: bool = Form(False), observacao: str | None = Form(None),
                substituto_id: int | None = Form(None), anexo: UploadFile | None = File(None)):
    arq = await ler_anexo(anexo)
    with regra():
        a = ferias.criar_pedido(ctx.db, ctx.tenant_id, ctx.usuario, usuario_id=ctx.usuario.id, tipo_id=tipo_id,
                                inicio=data_inicio, fim=data_fim, meio_periodo=meio_periodo, observacao=observacao,
                                anexo=arq, substituto_id=substituto_id)
    ctx.auditar("rh.ausencia.pedir", "rh_ausencia", a.id, descricao=f"{a.tipo.nome} {a.data_inicio:%d/%m/%Y}–{a.data_fim:%d/%m/%Y}")
    ctx.db.commit()
    return aus_detalhe(ctx, a, eh_rh=False)


@router.get("/ausencias/{aid}", response_model=AusenciaDetalhe)
def meu_pedido(aid: int, ctx: Ctx):
    a = get_ausencia(ctx, aid)
    if a.usuario_id != ctx.usuario.id and not ferias.pode_decidir(ctx.db, ctx.tenant_id, ctx.usuario, a):
        raise HTTPException(404, "Pedido não encontrado.")
    return aus_detalhe(ctx, a, eh_rh=False)


@router.post("/ausencias/{aid}/cancelar", response_model=AusenciaDetalhe)
def cancelar(aid: int, body: DecisaoIn, ctx: Ctx):
    a = _meu(ctx, aid)
    with regra():
        ferias.cancelar(ctx.db, ctx.tenant_id, ctx.usuario, a, body.motivo, eh_rh=False)
    ctx.auditar("rh.ausencia.cancelar", "rh_ausencia", a.id, descricao=f"{a.tipo.nome} {a.data_inicio:%d/%m/%Y} (pelo colaborador)")
    ctx.db.commit()
    return aus_detalhe(ctx, a, eh_rh=False)


@router.post("/ausencias/{aid}/mensagens", response_model=AusenciaDetalhe)
async def mensagem(aid: int, ctx: Ctx, texto: str | None = Form(None), anexo: UploadFile | None = File(None)):
    a = get_ausencia(ctx, aid)
    if a.usuario_id != ctx.usuario.id and not ferias.pode_decidir(ctx.db, ctx.tenant_id, ctx.usuario, a):
        raise HTTPException(404, "Pedido não encontrado.")
    arq = await ler_anexo(anexo)
    with regra():
        ferias.mensagem(ctx.db, ctx.tenant_id, ctx.usuario, a, texto, arq)
    ctx.db.commit()
    return aus_detalhe(ctx, a, eh_rh=False)


@router.get("/andamentos/{anid}/anexo")
def baixar_anexo(anid: int, ctx: Ctx):
    an = get_andamento(ctx, anid)
    a = an.ausencia
    if a.usuario_id != ctx.usuario.id and not ferias.pode_decidir(ctx.db, ctx.tenant_id, ctx.usuario, a):
        raise HTTPException(404, "Anexo não encontrado.")
    return FileResponse(an.anexo_path, filename=an.anexo_nome or Path(an.anexo_path).name, content_disposition_type="inline")


# ------------------------------------------------------------------ aprovações (quem decide pelo portal)
@router.get("/aprovacoes", response_model=list[AusenciaOut])
def aprovacoes(ctx: Ctx):
    return aus_out(ctx, ferias.pendentes_para(ctx.db, ctx.tenant_id, ctx.usuario))


@router.post("/aprovacoes/{aid}/aprovar", response_model=AusenciaDetalhe)
def aprovar(aid: int, body: DecisaoIn, ctx: Ctx):
    return decidir(ctx, aid, "aprovar", body, False)


@router.post("/aprovacoes/{aid}/recusar", response_model=AusenciaDetalhe)
def recusar(aid: int, body: DecisaoIn, ctx: Ctx):
    return decidir(ctx, aid, "recusar", body, False)


# ------------------------------------------------------------------ benefícios
class MeusBeneficiosOut(Schema):
    beneficios: list[BeneficioOut]
    valor_mensal: Decimal


@router.get("/beneficios", response_model=MeusBeneficiosOut)
def meus_beneficios(ctx: Ctx):
    lista = list(ctx.db.scalars(select(Beneficio).where(Beneficio.tenant_id == ctx.tenant_id,
                                                        Beneficio.usuario_id == ctx.usuario.id)
                                .order_by(Beneficio.inicio.desc())))
    out = ben_out(ctx, lista)
    for b in out:  # o colaborador vê o benefício, não as contas do Financeiro
        b.contas_abertas = b.contas_pagas = 0
    hoje = date.today()
    valor = sum((b.valor for b in lista if beneficios.vigente(b, hoje) and b.tipo.periodicidade == "mensal"), Decimal(0))
    return MeusBeneficiosOut(beneficios=out, valor_mensal=valor)


# ------------------------------------------------------------------ onboarding
class MeuOnboardingOut(Schema):
    itens: list[ItemOut]  # itens pendentes em que sou responsável
    processos: list[ProcessoOut]  # meus próprios checklists (admissão / desligamento)


@router.get("/onboarding", response_model=MeuOnboardingOut)
def meu_onboarding(ctx: Ctx):
    itens = list(ctx.db.scalars(select(ItemOnboarding).join(ProcessoOnboarding, ProcessoOnboarding.id == ItemOnboarding.processo_id).where(
        ProcessoOnboarding.tenant_id == ctx.tenant_id, ProcessoOnboarding.status == "andamento", ItemOnboarding.responsavel_id == ctx.usuario.id,
        ItemOnboarding.status == "pendente").order_by(ItemOnboarding.prazo)))
    procs = ctx.db.scalars(select(ProcessoOnboarding).where(ProcessoOnboarding.tenant_id == ctx.tenant_id, ProcessoOnboarding.usuario_id == ctx.usuario.id,
                                                  ProcessoOnboarding.status != "cancelado").order_by(ProcessoOnboarding.criado_em.desc()))
    return MeuOnboardingOut(itens=itens_out(ctx, itens), processos=[proc_out(ctx, p) for p in procs])


@router.post("/onboarding/itens/{iid}/{acao}", response_model=ItemOut)
def marcar_item(iid: int, acao: str, body: MarcarIn, ctx: Ctx):
    it = get_item(ctx, iid)
    if it.responsavel_id != ctx.usuario.id:
        raise HTTPException(403, "Só o responsável pelo item (ou o RH) pode alterá-lo.")
    with regra():
        onboarding.marcar_item(ctx.db, ctx.usuario, it, acao.replace("-", "_"), body.observacao)
    ctx.auditar(f"rh.onboarding.item.{acao}", "rh_onb_item", it.id, descricao=f"{it.titulo} (pelo responsável)")
    ctx.db.commit()
    return itens_out(ctx, [it])[0]
