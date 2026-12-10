"""Configurações › Faturamento › Período de timesheet: períodos de lançamento e exceções por profissional.

Ler: `cfg_faturamento.ver`; gravar: `cfg_faturamento.editar` (core/permissoes.py). `periodo-aberto` é livre para quem está
logado (a tela de lançar horas avisa antes de bater na trava). A regra está em `ts_periodos.exigir_aberto`.
"""

from datetime import date, datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select

from app.core.db import agora
from app.core.deps import Ctx, Operador
from app.core.models import Usuario
from app.core.schemas import Mensagem
from app.modules.faturamento import ts_periodos as tp
from app.modules.faturamento.ts_periodos import TsExcecao, TsPeriodo

router = APIRouter(prefix="/faturamento/timesheet", tags=["Faturamento · Período de timesheet"])


class PeriodoIn(BaseModel):
    data_inicial: date
    data_final: date
    prazo_lancamento: date | None = None

    @model_validator(mode="after")
    def _ordem(self):
        if self.data_final < self.data_inicial:
            raise ValueError("A data final não pode ser antes da inicial.")
        if self.prazo_lancamento and self.prazo_lancamento < self.data_final:
            raise ValueError("O prazo para lançar não pode ser antes da data final.")
        return self


class PeriodoOut(BaseModel):
    id: int
    data_inicial: date
    data_final: date
    prazo_lancamento: date | None
    vigente_de: date
    vigente_ate: date
    vigente: bool
    criado_por: str | None
    criado_em: datetime


class ExcecaoIn(BaseModel):
    profissional_id: int
    data_ts_de: date
    data_ts_ate: date
    disponivel_de: date
    disponivel_ate: date
    motivo: str | None = Field(None, max_length=300)

    @model_validator(mode="after")
    def _ordem(self):
        if self.data_ts_ate < self.data_ts_de:
            raise ValueError("As datas do timesheet liberadas estão invertidas.")
        if self.disponivel_ate < self.disponivel_de:
            raise ValueError("As datas disponíveis para lançamento estão invertidas.")
        return self


class ExcecaoOut(BaseModel):
    id: int
    profissional_id: int
    profissional_nome: str
    data_ts_de: date
    data_ts_ate: date
    disponivel_de: date
    disponivel_ate: date
    motivo: str | None
    ativa: bool
    aberta_hoje: bool
    criado_por: str | None
    criado_em: datetime
    cancelado_por: str | None
    cancelado_em: datetime | None


class JanelaOut(BaseModel):
    de: date
    ate: date
    origem: str


class PeriodoAbertoOut(BaseModel):
    ligado: bool  # há período cadastrado (sem nenhum, o lançamento é livre)
    hoje: date
    vigentes: list[PeriodoOut]
    excecoes: list[ExcecaoOut]  # as que valem hoje para o profissional
    janelas: list[JanelaOut]  # datas de hora que ele pode lançar hoje
    mensagem: str


def _p_out(p: TsPeriodo, hoje: date) -> PeriodoOut:
    return PeriodoOut(id=p.id, data_inicial=p.data_inicial, data_final=p.data_final, prazo_lancamento=p.prazo_lancamento,
                      vigente_de=p.data_inicial, vigente_ate=p.vigente_ate, vigente=p.data_inicial <= hoje <= p.vigente_ate,
                      criado_por=p.criado_por.nome if p.criado_por else None, criado_em=p.criado_em)


def _e_out(e: TsExcecao, hoje: date) -> ExcecaoOut:
    return ExcecaoOut(id=e.id, profissional_id=e.profissional_id, profissional_nome=e.profissional.nome if e.profissional else "?",
                      data_ts_de=e.data_ts_de, data_ts_ate=e.data_ts_ate, disponivel_de=e.disponivel_de,
                      disponivel_ate=e.disponivel_ate, motivo=e.motivo, ativa=e.ativa,
                      aberta_hoje=e.ativa and e.disponivel_de <= hoje <= e.disponivel_ate,
                      criado_por=e.criado_por.nome if e.criado_por else None, criado_em=e.criado_em,
                      cancelado_por=e.cancelado_por.nome if e.cancelado_por else None, cancelado_em=e.cancelado_em)


def _periodo(ctx, pid: int) -> TsPeriodo:
    p = ctx.db.get(TsPeriodo, pid)
    if not p or p.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Período não encontrado.")
    return p


def _excecao(ctx, eid: int) -> TsExcecao:
    e = ctx.db.get(TsExcecao, eid)
    if not e or e.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Exceção não encontrada.")
    return e


def _sem_sobrepor(ctx, dados: PeriodoIn, ignorar: int | None = None) -> None:
    sel = select(TsPeriodo).where(TsPeriodo.tenant_id == ctx.tenant_id, TsPeriodo.data_inicial <= dados.data_final,
                                  TsPeriodo.data_final >= dados.data_inicial)
    if ignorar:
        sel = sel.where(TsPeriodo.id != ignorar)
    if outro := ctx.db.scalars(sel).first():
        raise HTTPException(400, f"Este período se sobrepõe ao de {tp.faixa(outro.data_inicial, outro.data_final)}.")


def _resumo_p(p: TsPeriodo) -> dict:
    return {"data_inicial": p.data_inicial.isoformat(), "data_final": p.data_final.isoformat(),
            "prazo_lancamento": p.prazo_lancamento.isoformat() if p.prazo_lancamento else None}


# ------------------------------------------------------------------------------------------------------- períodos
@router.get("/periodos", response_model=list[PeriodoOut])
def listar_periodos(ctx: Ctx):
    hoje = date.today()
    sel = select(TsPeriodo).where(TsPeriodo.tenant_id == ctx.tenant_id).order_by(TsPeriodo.data_inicial.desc())
    return [_p_out(p, hoje) for p in ctx.db.scalars(sel)]


@router.post("/periodos", response_model=PeriodoOut, status_code=201)
def criar_periodo(dados: PeriodoIn, ctx: Operador):
    _sem_sobrepor(ctx, dados)
    p = TsPeriodo(tenant_id=ctx.tenant_id, criado_por_id=ctx.usuario.id, **dados.model_dump())
    ctx.db.add(p)
    ctx.db.flush()
    ctx.auditar("criar", "ts_periodo", p.id, f"Período de timesheet {tp.faixa(p.data_inicial, p.data_final)}", depois=_resumo_p(p))
    ctx.db.commit()
    return _p_out(p, date.today())


@router.put("/periodos/{pid}", response_model=PeriodoOut)
def alterar_periodo(pid: int, dados: PeriodoIn, ctx: Operador):
    p = _periodo(ctx, pid)
    _sem_sobrepor(ctx, dados, ignorar=p.id)
    antes = _resumo_p(p)
    p.data_inicial, p.data_final, p.prazo_lancamento = dados.data_inicial, dados.data_final, dados.prazo_lancamento
    ctx.auditar("alterar", "ts_periodo", p.id, f"Período de timesheet {tp.faixa(p.data_inicial, p.data_final)}",
                antes=antes, depois=_resumo_p(p))
    ctx.db.commit()
    return _p_out(p, date.today())


@router.delete("/periodos/{pid}", response_model=Mensagem)
def excluir_periodo(pid: int, ctx: Operador):
    """A trava vale só para o que se lança daqui em diante: excluir não mexe em hora nenhuma."""
    p = _periodo(ctx, pid)
    ctx.auditar("excluir", "ts_periodo", p.id, f"Período de timesheet {tp.faixa(p.data_inicial, p.data_final)}", antes=_resumo_p(p))
    ctx.db.delete(p)
    ctx.db.commit()
    return Mensagem(mensagem="Período excluído.")


# ------------------------------------------------------------------------------------------------------- exceções
@router.get("/excecoes", response_model=list[ExcecaoOut])
def listar_excecoes(ctx: Ctx, situacao: str | None = None):
    hoje = date.today()
    sel = select(TsExcecao).where(TsExcecao.tenant_id == ctx.tenant_id)
    if situacao == "ativas":
        sel = sel.where(TsExcecao.ativa)
    elif situacao == "canceladas":
        sel = sel.where(TsExcecao.ativa.is_(False))
    return [_e_out(e, hoje) for e in ctx.db.scalars(sel.order_by(TsExcecao.criado_em.desc(), TsExcecao.id.desc()))]


def _profissional(ctx, uid: int) -> Usuario:
    u = ctx.db.get(Usuario, uid)
    if not u or u.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Profissional não encontrado.")
    return u


def _resumo_e(e: TsExcecao) -> dict:
    return {"profissional_id": e.profissional_id, "data_ts": [e.data_ts_de.isoformat(), e.data_ts_ate.isoformat()],
            "disponivel": [e.disponivel_de.isoformat(), e.disponivel_ate.isoformat()], "motivo": e.motivo, "ativa": e.ativa}


@router.post("/excecoes", response_model=ExcecaoOut, status_code=201)
def conceder_excecao(dados: ExcecaoIn, ctx: Operador):
    u = _profissional(ctx, dados.profissional_id)
    e = TsExcecao(tenant_id=ctx.tenant_id, criado_por_id=ctx.usuario.id, ativa=True, **dados.model_dump())
    ctx.db.add(e)
    ctx.db.flush()
    ctx.auditar("criar", "ts_excecao", e.id, f"Exceção de timesheet para {u.nome}: horas de "
                f"{tp.faixa(e.data_ts_de, e.data_ts_ate)}, lançar até {tp.fmt(e.disponivel_ate)}", depois=_resumo_e(e))
    ctx.db.commit()
    return _e_out(e, date.today())


@router.put("/excecoes/{eid}", response_model=ExcecaoOut)
def alterar_excecao(eid: int, dados: ExcecaoIn, ctx: Operador):
    e = _excecao(ctx, eid)
    if not e.ativa:
        raise HTTPException(400, "Exceção cancelada não pode ser alterada: conceda uma nova.")
    u = _profissional(ctx, dados.profissional_id)
    antes = _resumo_e(e)
    for k, v in dados.model_dump().items():
        setattr(e, k, v)
    ctx.auditar("alterar", "ts_excecao", e.id, f"Exceção de timesheet para {u.nome}", antes=antes, depois=_resumo_e(e))
    ctx.db.commit()
    return _e_out(e, date.today())


@router.post("/excecoes/{eid}/cancelar", response_model=ExcecaoOut)
def cancelar_excecao(eid: int, ctx: Operador):
    e = _excecao(ctx, eid)
    if not e.ativa:
        raise HTTPException(400, "Esta exceção já está cancelada.")
    e.ativa, e.cancelado_por_id, e.cancelado_em = False, ctx.usuario.id, agora()
    ctx.auditar("cancelar", "ts_excecao", e.id, f"Exceção de timesheet de {e.profissional.nome if e.profissional else '?'} cancelada")
    ctx.db.commit()
    return _e_out(e, date.today())


# ------------------------------------------------------------------------------------------------------- quem lança
@router.get("/periodo-aberto", response_model=PeriodoAbertoOut)
def periodo_aberto(ctx: Ctx, profissional_id: int | None = None):
    """O que o profissional (padrão: quem está logado) pode lançar hoje: a tela avisa antes de bater na trava."""
    hoje = date.today()
    pid = _profissional(ctx, profissional_id).id if profissional_id else ctx.usuario.id
    janelas = tp.janelas_abertas(ctx.db, ctx.tenant_id, pid, hoje)
    vig = tp.vigentes(ctx.db, ctx.tenant_id, hoje) if janelas is not None else []
    exc = tp.excecoes_abertas(ctx.db, ctx.tenant_id, pid, hoje) if janelas is not None else []
    if janelas is None:
        msg = "Sem períodos cadastrados: lançamento livre."
    elif not janelas:
        msg = "Nenhum período aberto: lançamento de horas fechado."
    else:
        msg = "Horas de " + ", ".join(tp.faixa(j.de, j.ate) for j in janelas) + " podem ser lançadas hoje."
    return PeriodoAbertoOut(ligado=janelas is not None, hoje=hoje, vigentes=[_p_out(p, hoje) for p in vig],
                            excecoes=[_e_out(e, hoje) for e in exc],
                            janelas=[JanelaOut(de=j.de, ate=j.ate, origem=j.origem) for j in janelas or []], mensagem=msg)
