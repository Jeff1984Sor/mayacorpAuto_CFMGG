"""Rotas de onboarding e desligamento (tela RH › Onboarding). Permissão: rh_onboarding (ver / editar)."""

from datetime import date, datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.deps import Contexto, Ctx
from app.core.models import Cargo
from app.core.schemas import Mensagem, Schema
from app.modules.rh_ausencias import comum, onboarding
from app.modules.rh_ausencias.models import ItemModeloChecklist, ItemOnboarding, ModeloChecklist, ProcessoOnboarding
from app.modules.rh_ausencias.routes_ferias import PessoaOut, pessoas, regra

router = APIRouter(prefix="/rh/onboarding", tags=["RH · onboarding e desligamento"])

TIPO = "^(onboarding|desligamento)$"
RESP = "^(rh|gestor|ti|colaborador|outro)$"


class ItemModeloIO(Schema):
    id: int | None = None
    titulo: str = Field(min_length=1, max_length=160)
    descricao: str | None = None
    responsavel_tipo: str = Field("rh", pattern=RESP)
    responsavel_id: int | None = None
    prazo_dias: int = Field(0, ge=-365, le=365)
    obrigatorio: bool = True


class ModeloOut(Schema):
    id: int
    nome: str
    tipo: str
    cargo_id: int | None
    cargo_nome: str | None = None
    ativo: bool
    itens: list[ItemModeloIO]
    em_uso: int = 0


class ModeloIn(BaseModel):
    nome: str = Field(min_length=1, max_length=120)
    tipo: str = Field("onboarding", pattern=TIPO)
    cargo_id: int | None = None
    ativo: bool = True
    itens: list[ItemModeloIO] = []


class ItemOut(Schema):
    id: int
    processo_id: int
    ordem: int
    titulo: str
    descricao: str | None
    responsavel_id: int | None
    responsavel_nome: str | None = None
    prazo: date
    obrigatorio: bool
    status: str
    concluido_por_nome: str | None = None
    concluido_em: datetime | None
    observacao: str | None
    atrasado: bool = False
    colaborador_id: int | None = None
    colaborador_nome: str | None = None
    processo_tipo: str | None = None


class ProcessoOut(Schema):
    id: int
    usuario_id: int
    usuario_nome: str = ""
    tipo: str
    nome: str
    data_referencia: date
    status: str
    progresso: int = 0
    pode_concluir: bool = False
    atrasados: int = 0
    total_itens: int = 0
    iniciado_por_nome: str | None = None
    criado_em: datetime
    concluido_em: datetime | None
    itens: list[ItemOut] = []


def itens_out(ctx: Contexto, itens: list[ItemOnboarding]) -> list[ItemOut]:
    hoje = date.today()
    nomes = comum.nomes(ctx.db, {x for i in itens for x in (i.responsavel_id, i.concluido_por_id, i.processo.usuario_id)})
    return [ItemOut.model_validate(i).model_copy(update={
        "responsavel_nome": nomes.get(i.responsavel_id), "concluido_por_nome": nomes.get(i.concluido_por_id),
        "atrasado": i.status == "pendente" and i.prazo < hoje, "colaborador_id": i.processo.usuario_id,
        "colaborador_nome": nomes.get(i.processo.usuario_id), "processo_tipo": i.processo.tipo}) for i in itens]


def proc_out(ctx: Contexto, p: ProcessoOnboarding, *, com_itens: bool = True) -> ProcessoOut:
    hoje = date.today()
    nomes = comum.nomes(ctx.db, {p.usuario_id, p.iniciado_por_id})
    return ProcessoOut.model_validate(p, from_attributes=True).model_copy(update={
        "usuario_nome": nomes.get(p.usuario_id, ""), "iniciado_por_nome": nomes.get(p.iniciado_por_id),
        "progresso": onboarding.progresso(p), "pode_concluir": onboarding.pode_concluir(p),
        "atrasados": sum(1 for i in p.itens if i.status == "pendente" and i.prazo < hoje), "total_itens": len(p.itens),
        "itens": itens_out(ctx, list(p.itens)) if com_itens else []})


def _modelo_out(ctx: Contexto, m: ModeloChecklist) -> ModeloOut:
    cargo = ctx.db.get(Cargo, m.cargo_id) if m.cargo_id else None
    uso = len(ctx.db.scalars(select(ProcessoOnboarding.id).where(ProcessoOnboarding.modelo_id == m.id)).all())
    return ModeloOut(id=m.id, nome=m.nome, tipo=m.tipo, cargo_id=m.cargo_id, cargo_nome=cargo.nome if cargo else None,
                     ativo=m.ativo, itens=[ItemModeloIO.model_validate(i) for i in m.itens], em_uso=uso)


def _get_proc(ctx: Contexto, pid: int) -> ProcessoOnboarding:
    p = ctx.db.get(ProcessoOnboarding, pid)
    if not p or p.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Checklist não encontrado.")
    return p


def get_item(ctx: Contexto, iid: int) -> ItemOnboarding:
    it = ctx.db.get(ItemOnboarding, iid)
    if not it or it.processo.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Item não encontrado.")
    return it


@router.get("/pessoas", response_model=list[PessoaOut])
def listar_pessoas(ctx: Ctx, todos: bool = False):
    return pessoas(ctx, todos)


class CargoOut(Schema):
    id: int
    nome: str


@router.get("/cargos", response_model=list[CargoOut])
def cargos(ctx: Ctx):
    return list(ctx.db.scalars(select(Cargo).where(Cargo.tenant_id == ctx.tenant_id).order_by(Cargo.nome)))


# ------------------------------------------------------------------ configuração
class ConfigOnbOut(Schema):
    responsavel_rh_id: int | None
    responsavel_ti_id: int | None


@router.get("/config", response_model=ConfigOnbOut)
def ler_config(ctx: Ctx):
    cfg = comum.config(ctx.db, ctx.tenant_id)
    ctx.db.commit()
    return cfg


@router.put("/config", response_model=ConfigOnbOut)
def salvar_config(body: ConfigOnbOut, ctx: Ctx):
    cfg = comum.config(ctx.db, ctx.tenant_id)
    for campo in ("responsavel_rh_id", "responsavel_ti_id"):
        v = getattr(body, campo)
        if v and not comum.usuario(ctx.db, ctx.tenant_id, v):
            raise HTTPException(400, "Pessoa não encontrada.")
        setattr(cfg, campo, v)
    ctx.auditar("rh.onboarding.config", "rh_aus_config", ctx.tenant_id, depois=body.model_dump())
    ctx.db.commit()
    return cfg


# ------------------------------------------------------------------ modelos
@router.get("/modelos", response_model=list[ModeloOut])
def listar_modelos(ctx: Ctx, ativos: bool = False):
    onboarding.garantir_modelos(ctx.db, ctx.tenant_id)
    q = select(ModeloChecklist).where(ModeloChecklist.tenant_id == ctx.tenant_id)
    if ativos:
        q = q.where(ModeloChecklist.ativo)
    out = [_modelo_out(ctx, m) for m in ctx.db.scalars(q.order_by(ModeloChecklist.tipo, ModeloChecklist.nome))]
    ctx.db.commit()
    return out


def _aplicar_modelo(ctx: Contexto, m: ModeloChecklist, body: ModeloIn) -> None:
    if body.cargo_id:
        c = ctx.db.get(Cargo, body.cargo_id)
        if not c or c.tenant_id != ctx.tenant_id:
            raise HTTPException(400, "Categoria do profissional não encontrada.")
    m.nome, m.tipo, m.cargo_id, m.ativo = body.nome.strip(), body.tipo, body.cargo_id, body.ativo
    atuais = {i.id: i for i in m.itens}
    novos = []
    for n, it in enumerate(body.itens, 1):
        if it.responsavel_tipo == "outro" and not comum.usuario(ctx.db, ctx.tenant_id, it.responsavel_id):
            raise HTTPException(400, f"Item {n}: escolha a pessoa responsável.")
        im = atuais.get(it.id) if it.id else None
        im = im or ItemModeloChecklist()
        im.ordem, im.titulo, im.descricao = n, it.titulo.strip(), (it.descricao or "").strip() or None
        im.responsavel_tipo, im.prazo_dias, im.obrigatorio = it.responsavel_tipo, it.prazo_dias, it.obrigatorio
        im.responsavel_id = it.responsavel_id if it.responsavel_tipo == "outro" else None
        novos.append(im)
    m.itens = novos  # o que saiu da lista é apagado (delete-orphan); checklists já iniciados guardam a cópia


@router.post("/modelos", response_model=ModeloOut, status_code=201)
def criar_modelo(body: ModeloIn, ctx: Ctx):
    m = ModeloChecklist(tenant_id=ctx.tenant_id)
    _aplicar_modelo(ctx, m, body)
    ctx.db.add(m)
    ctx.db.flush()
    ctx.auditar("rh.onboarding.modelo.criar", "rh_onb_modelo", m.id, descricao=m.nome)
    ctx.db.commit()
    return _modelo_out(ctx, m)


def _get_modelo(ctx: Contexto, mid: int) -> ModeloChecklist:
    m = ctx.db.get(ModeloChecklist, mid)
    if not m or m.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Modelo não encontrado.")
    return m


@router.put("/modelos/{mid}", response_model=ModeloOut)
def editar_modelo(mid: int, body: ModeloIn, ctx: Ctx):
    m = _get_modelo(ctx, mid)
    _aplicar_modelo(ctx, m, body)
    ctx.auditar("rh.onboarding.modelo.editar", "rh_onb_modelo", m.id, descricao=m.nome)
    ctx.db.commit()
    return _modelo_out(ctx, m)


@router.delete("/modelos/{mid}", response_model=Mensagem)
def excluir_modelo(mid: int, ctx: Ctx):
    m = _get_modelo(ctx, mid)
    ctx.auditar("rh.onboarding.modelo.excluir", "rh_onb_modelo", m.id, descricao=m.nome)
    ctx.db.delete(m)  # os checklists iniciados com ele ficam (cópia própria dos itens)
    ctx.db.commit()
    return Mensagem(mensagem="Modelo excluído.")


# ------------------------------------------------------------------ checklists (processos)
class IniciarIn(BaseModel):
    usuario_id: int
    modelo_id: int
    data_referencia: date | None = None


@router.get("/processos", response_model=list[ProcessoOut])
def listar_processos(ctx: Ctx, status: str | None = "andamento", tipo: str | None = None, usuario_id: int | None = None):
    q = select(ProcessoOnboarding).where(ProcessoOnboarding.tenant_id == ctx.tenant_id)
    if status and status != "todos":
        q = q.where(ProcessoOnboarding.status == status)
    if tipo:
        q = q.where(ProcessoOnboarding.tipo == tipo)
    if usuario_id:
        q = q.where(ProcessoOnboarding.usuario_id == usuario_id)
    return [proc_out(ctx, p, com_itens=False) for p in ctx.db.scalars(q.order_by(ProcessoOnboarding.criado_em.desc()).limit(300))]


@router.post("/processos", response_model=ProcessoOut, status_code=201)
def iniciar(body: IniciarIn, ctx: Ctx):
    with regra():
        p = onboarding.iniciar(ctx.db, ctx.tenant_id, ctx.usuario, usuario_id=body.usuario_id, modelo_id=body.modelo_id,
                               data_referencia=body.data_referencia)
    ctx.auditar("rh.onboarding.iniciar", "rh_onb_processo", p.id, descricao=f"{p.nome} · usuário {p.usuario_id}")
    ctx.db.commit()
    return proc_out(ctx, p)


@router.get("/processos/{pid}", response_model=ProcessoOut)
def detalhe(pid: int, ctx: Ctx):
    return proc_out(ctx, _get_proc(ctx, pid))


@router.post("/processos/{pid}/concluir", response_model=ProcessoOut)
def concluir(pid: int, ctx: Ctx):
    p = _get_proc(ctx, pid)
    with regra():
        onboarding.concluir(ctx.db, ctx.tenant_id, p)
    ctx.auditar("rh.onboarding.concluir", "rh_onb_processo", p.id, descricao=p.nome)
    ctx.db.commit()
    return proc_out(ctx, p)


@router.post("/processos/{pid}/cancelar", response_model=ProcessoOut)
def cancelar(pid: int, ctx: Ctx):
    p = _get_proc(ctx, pid)
    if p.status != "andamento":
        raise HTTPException(400, "Este checklist já foi encerrado.")
    p.status = "cancelado"
    ctx.auditar("rh.onboarding.cancelar", "rh_onb_processo", p.id, descricao=p.nome)
    ctx.db.commit()
    return proc_out(ctx, p)


@router.get("/atrasados", response_model=list[ItemOut])
def atrasados(ctx: Ctx):
    return itens_out(ctx, onboarding.atrasados(ctx.db, ctx.tenant_id))


class MarcarIn(BaseModel):
    observacao: str | None = Field(None, max_length=255)


class ItemEdit(BaseModel):
    responsavel_id: int | None = None
    prazo: date


@router.post("/itens/{iid}/{acao}", response_model=ItemOut)
def marcar(iid: int, acao: str, body: MarcarIn, ctx: Ctx):
    it = get_item(ctx, iid)
    with regra():
        onboarding.marcar_item(ctx.db, ctx.usuario, it, acao.replace("-", "_"), body.observacao)
    ctx.auditar(f"rh.onboarding.item.{acao}", "rh_onb_item", it.id, descricao=it.titulo)
    ctx.db.commit()
    return itens_out(ctx, [it])[0]


@router.put("/itens/{iid}", response_model=ItemOut)
def editar_item(iid: int, body: ItemEdit, ctx: Ctx):
    it = get_item(ctx, iid)
    if body.responsavel_id and not comum.usuario(ctx.db, ctx.tenant_id, body.responsavel_id):
        raise HTTPException(400, "Responsável não encontrado.")
    it.responsavel_id, it.prazo = body.responsavel_id, body.prazo
    ctx.auditar("rh.onboarding.item.editar", "rh_onb_item", it.id, descricao=it.titulo)
    ctx.db.commit()
    return itens_out(ctx, [it])[0]
