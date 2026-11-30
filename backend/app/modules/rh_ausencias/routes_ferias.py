"""Rotas de férias e ausências (tela RH › Férias e ausências). Permissão: rh_ausencias (ver / editar / aprovar)."""

import io
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.core.deps import Contexto, Ctx
from app.core.models import Usuario
from app.core.schemas import Mensagem, Schema
from app.modules.rh_ausencias import comum, ferias
from app.modules.rh_ausencias.comum import RegraRH
from app.modules.rh_ausencias.feriados import Calendario
from app.modules.rh_ausencias.models import (
    ABERTAS,
    APROVADA,
    STATUS_AUSENCIA,
    AndamentoAusencia,
    Ausencia,
    FeriadoAusencias,
    PeriodoAquisitivo,
    TipoAusencia,
)

ferias_router = APIRouter(prefix="/rh/ferias", tags=["RH · férias e ausências"])
ausencias_router = APIRouter(prefix="/rh/ausencias", tags=["RH · férias e ausências"])
tipos_router = APIRouter(prefix="/rh/tipos-ausencia", tags=["RH · férias e ausências"])
periodos_router = APIRouter(prefix="/rh/periodos", tags=["RH · férias e ausências"])


@contextmanager
def regra():
    try:
        yield
    except RegraRH as e:
        raise HTTPException(400, str(e)) from e


# ------------------------------------------------------------------ schemas
class PessoaOut(Schema):
    id: int
    nome: str
    email: str
    cargo_nome: str | None = None
    data_admissao: date | None = None
    ativo: bool
    acesso_sistema: bool


def pessoas(ctx: Contexto, todos: bool = False) -> list[PessoaOut]:
    return [PessoaOut(id=u.id, nome=u.nome, email=u.email, cargo_nome=u.cargo.nome if u.cargo else None,
                      data_admissao=u.data_admissao, ativo=u.ativo, acesso_sistema=u.acesso_sistema)
            for u in comum.colaboradores(ctx.db, ctx.tenant_id, so_ativos=not todos)]


class AndamentoOut(Schema):
    id: int
    tipo: str
    autor_id: int | None
    autor_nome: str | None = None
    texto: str | None
    anexo_nome: str | None
    quando: datetime


class AusenciaOut(Schema):
    id: int
    usuario_id: int
    usuario_nome: str = ""
    tipo_id: int
    tipo_nome: str = ""
    tipo_cor: str = ""
    desconta_ferias: bool = False
    data_inicio: date
    data_fim: date
    meio_periodo: bool
    dias_corridos: int
    dias_uteis: int
    observacao: str | None
    status: str
    solicitado_por_id: int | None
    solicitado_por_nome: str | None = None
    decidido_por_id: int | None
    decidido_por_nome: str | None = None
    decidido_em: datetime | None
    motivo_decisao: str | None
    substituto_id: int | None
    substituto_nome: str | None = None
    criado_em: datetime


class AusenciaDetalhe(AusenciaOut):
    andamentos: list[AndamentoOut] = []
    pode_decidir: bool = False
    pode_cancelar: bool = False


def aus_out(ctx: Contexto, lista: list[Ausencia]) -> list[AusenciaOut]:
    nomes = comum.nomes(ctx.db, {x for a in lista for x in (a.usuario_id, a.solicitado_por_id, a.decidido_por_id,
                                                             a.substituto_id)})
    return [AusenciaOut.model_validate(a).model_copy(update={
        "usuario_nome": nomes.get(a.usuario_id, ""), "tipo_nome": a.tipo.nome, "tipo_cor": a.tipo.cor,
        "desconta_ferias": a.tipo.desconta_ferias, "solicitado_por_nome": nomes.get(a.solicitado_por_id),
        "decidido_por_nome": nomes.get(a.decidido_por_id), "substituto_nome": nomes.get(a.substituto_id)}) for a in lista]


def aus_detalhe(ctx: Contexto, a: Ausencia, *, eh_rh: bool) -> AusenciaDetalhe:
    base = aus_out(ctx, [a])[0]
    nomes = comum.nomes(ctx.db, {an.autor_id for an in a.andamentos})
    ands = [AndamentoOut.model_validate(an).model_copy(update={"autor_nome": nomes.get(an.autor_id)}) for an in a.andamentos]
    hoje = date.today()
    pode_cancelar = a.status in ABERTAS and (eh_rh or (a.usuario_id == ctx.usuario.id and not (
        a.status == APROVADA and a.data_inicio <= hoje)))
    return AusenciaDetalhe(**base.model_dump(), andamentos=ands, pode_cancelar=pode_cancelar,
                           pode_decidir=a.status == "pendente" and ferias.pode_decidir(ctx.db, ctx.tenant_id, ctx.usuario, a))


def get_ausencia(ctx: Contexto, aid: int) -> Ausencia:
    a = ctx.db.get(Ausencia, aid)
    if not a or a.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Pedido não encontrado.")
    return a


def get_andamento(ctx: Contexto, anid: int) -> AndamentoAusencia:
    an = ctx.db.get(AndamentoAusencia, anid)
    if not an or an.ausencia.tenant_id != ctx.tenant_id or not an.anexo_path or not Path(an.anexo_path).exists():
        raise HTTPException(404, "Anexo não encontrado.")
    return an


async def ler_anexo(arquivo: UploadFile | None) -> tuple[str, bytes] | None:
    if arquivo is None or not arquivo.filename:
        return None
    return arquivo.filename, await arquivo.read()


class DecisaoIn(BaseModel):
    motivo: str | None = Field(None, max_length=255)
    substituto_id: int | None = None


# ------------------------------------------------------------------ pessoas, resumo e saldos
@ferias_router.get("/pessoas", response_model=list[PessoaOut])
def listar_pessoas(ctx: Ctx, todos: bool = False):
    return pessoas(ctx, todos)


class VencendoOut(Schema):
    usuario_id: int
    nome: str
    saldo: int
    limite: date
    status: str


class ResumoOut(Schema):
    pendentes: list[AusenciaOut]
    fora_hoje: list[AusenciaOut]
    proximas: list[AusenciaOut]
    vencendo: list[VencendoOut]


def vencendo(ctx: Contexto, hoje: date) -> list[VencendoOut]:
    alerta = comum.config(ctx.db, ctx.tenant_id).dias_alerta_vencimento
    out = []
    for u in comum.colaboradores(ctx.db, ctx.tenant_id):
        if not u.data_admissao:
            continue
        ferias.recalcular(ctx.db, ctx.tenant_id, u, hoje)
        for p in ctx.db.scalars(select(PeriodoAquisitivo).where(PeriodoAquisitivo.usuario_id == u.id)
                                .order_by(PeriodoAquisitivo.inicio)):
            st = ferias.status_periodo(p, hoje, alerta)
            if st in ("vencendo", "vencido"):
                out.append(VencendoOut(usuario_id=u.id, nome=u.nome, saldo=p.saldo, limite=ferias.limite_concessivo(p),
                                       status=st))
    return sorted(out, key=lambda v: v.limite)


@ferias_router.get("/resumo", response_model=ResumoOut)
def resumo(ctx: Ctx):
    hoje = date.today()
    db, t = ctx.db, ctx.tenant_id
    ferias.garantir_tipos(db, t)
    proximas = [a for a in ferias.no_intervalo(db, t, hoje + timedelta(days=1), hoje + timedelta(days=30), com_pendentes=False)
                if a.data_inicio > hoje]
    out = ResumoOut(pendentes=aus_out(ctx, ferias.pendentes_para(db, t, ctx.usuario)),
                    fora_hoje=aus_out(ctx, ferias.fora_em(db, t, hoje)), proximas=aus_out(ctx, proximas),
                    vencendo=vencendo(ctx, hoje))
    db.commit()
    return out


class SaldoLinha(Schema):
    usuario_id: int
    nome: str
    data_admissao: date | None
    saldo: int
    disponivel_para_pedir: int
    proximo_vencimento: date | None
    em_aquisicao_fim: date | None
    alerta: bool
    vencido: bool
    meses: list[int]
    total_ano: int


class SaldosOut(Schema):
    ano: int
    dias_por_periodo: int
    contagem: str
    linhas: list[SaldoLinha]
    totais: list[int]


@ferias_router.get("/saldos", response_model=SaldosOut)
def saldos(ctx: Ctx, ano: int | None = None):
    """Uma linha por pessoa: dias de férias aprovadas em cada mês do ano, o saldo de hoje e o que vence primeiro."""
    hoje = date.today()
    ano = ano or hoje.year
    db, t = ctx.db, ctx.tenant_id
    cal = Calendario(db, t)
    dias, contagem = ferias._regra(db, t)
    linhas, totais = [], [0] * 12
    for u in comum.colaboradores(db, t):
        r = ferias.resumo_pessoa(db, t, u, hoje)
        meses = [0] * 12
        lista = db.scalars(select(Ausencia).join(TipoAusencia, TipoAusencia.id == Ausencia.tipo_id).where(
            Ausencia.usuario_id == u.id, Ausencia.status == APROVADA, TipoAusencia.desconta_ferias,
            Ausencia.data_inicio <= date(ano, 12, 31), Ausencia.data_fim >= date(ano, 1, 1)))
        for a in lista:
            for m in range(12):
                ini = max(a.data_inicio, date(ano, m + 1, 1))
                fim_mes = (date(ano + (m == 11), (m + 1) % 12 + 1, 1) - timedelta(days=1))
                fim = min(a.data_fim, fim_mes)
                if fim >= ini:
                    meses[m] += cal.dias_uteis(ini, fim) if contagem == "uteis" else (fim - ini).days + 1
        for m in range(12):
            totais[m] += meses[m]
        linhas.append(SaldoLinha(usuario_id=u.id, nome=u.nome, data_admissao=u.data_admissao, saldo=r["saldo"],
                                 disponivel_para_pedir=r["disponivel_para_pedir"], proximo_vencimento=r["proximo_vencimento"],
                                 em_aquisicao_fim=r["em_aquisicao"]["fim"] if r["em_aquisicao"] else None,
                                 alerta=r["alerta"], vencido=r["vencido"], meses=meses, total_ano=sum(meses)))
    db.commit()
    return SaldosOut(ano=ano, dias_por_periodo=dias, contagem=contagem, linhas=linhas, totais=totais)


class PeriodoOut(Schema):
    id: int
    inicio: date
    fim: date
    dias_direito: int
    dias_usados: int
    saldo: int
    limite: date
    status: str
    status_rotulo: str


class FeriasPessoaOut(Schema):
    usuario_id: int
    nome: str
    data_admissao: date | None
    saldo: int
    disponivel_para_pedir: int
    proximo_vencimento: date | None
    alerta: bool
    vencido: bool
    dias_por_periodo: int
    contagem: str
    periodos: list[PeriodoOut]
    ausencias: list[AusenciaOut] = []


def ferias_da_pessoa(ctx: Contexto, u: Usuario) -> FeriasPessoaOut:
    r = ferias.resumo_pessoa(ctx.db, ctx.tenant_id, u)
    lista = list(ctx.db.scalars(select(Ausencia).where(Ausencia.usuario_id == u.id).order_by(Ausencia.data_inicio.desc())
                                .limit(200)))
    out = FeriasPessoaOut(**{k: v for k, v in r.items() if k in FeriasPessoaOut.model_fields and k != "periodos"},
                          periodos=[PeriodoOut(**p) for p in r["periodos"]], ausencias=aus_out(ctx, lista))
    ctx.db.commit()
    return out


@ferias_router.get("/pessoa/{uid}", response_model=FeriasPessoaOut)
def ferias_pessoa(uid: int, ctx: Ctx):
    u = comum.usuario(ctx.db, ctx.tenant_id, uid)
    if not u:
        raise HTTPException(404, "Colaborador não encontrado.")
    return ferias_da_pessoa(ctx, u)


class LinhaJaTirada(BaseModel):
    inicio: date
    fim: date
    observacao: str | None = Field(None, max_length=500)


class JaTiradasIn(BaseModel):
    linhas: list[LinhaJaTirada] = Field(min_length=1, max_length=50)


class JaTiradasOut(Schema):
    criadas: int
    erros: list[str]
    sobra: int


@ferias_router.post("/pessoa/{uid}/ja-tiradas", response_model=JaTiradasOut)
def ja_tiradas(uid: int, body: JaTiradasIn, ctx: Ctx):
    """Lança as férias que a pessoa tirou antes do sistema (entram aprovadas, sem e-mail)."""
    with regra():
        r = ferias.lancar_ja_tiradas(ctx.db, ctx.tenant_id, ctx.usuario, uid, [x.model_dump() for x in body.linhas])
    ctx.auditar("rh.ferias.ja_tiradas", "usuario", uid, descricao=f"{r['criadas']} férias lançadas (antes do sistema)")
    ctx.db.commit()
    return r


# ------------------------------------------------------------------ calendário
class EventoOut(Schema):
    id: int
    usuario_id: int
    nome: str
    tipo_nome: str
    cor: str
    data_inicio: date
    data_fim: date
    status: str
    meio_periodo: bool


class DiaNomeado(Schema):
    data: date
    nome: str
    usuario_id: int | None = None


class CalendarioOut(Schema):
    eventos: list[EventoOut]
    feriados: list[DiaNomeado]
    aniversarios: list[DiaNomeado]


@ferias_router.get("/calendario", response_model=CalendarioOut)
def calendario(ctx: Ctx, de: date = Query(...), ate: date = Query(...)):
    if ate < de or (ate - de).days > 400:
        raise HTTPException(400, "Intervalo inválido (máximo de um ano).")
    db, t = ctx.db, ctx.tenant_id
    lista = ferias.no_intervalo(db, t, de, ate)
    nomes = comum.nomes(db, {a.usuario_id for a in lista})
    return CalendarioOut(
        eventos=[EventoOut(id=a.id, usuario_id=a.usuario_id, nome=nomes.get(a.usuario_id, ""), tipo_nome=a.tipo.nome,
                           cor=a.tipo.cor, data_inicio=a.data_inicio, data_fim=a.data_fim, status=a.status,
                           meio_periodo=a.meio_periodo) for a in lista],
        feriados=[DiaNomeado(data=d, nome=n) for d, n in Calendario(db, t).entre(de, ate).items()],
        aniversarios=[DiaNomeado(data=x["data"], nome=x["nome"], usuario_id=x["usuario_id"])
                      for x in ferias.aniversarios(db, t, de, ate)])


# ------------------------------------------------------------------ feriados do escritório
class FeriadoOut(Schema):
    id: int | None = None
    data: date
    nome: str
    proprio: bool


class FeriadoIn(BaseModel):
    data: date
    nome: str = Field(min_length=1, max_length=80)


@ferias_router.get("/feriados", response_model=list[FeriadoOut])
def listar_feriados(ctx: Ctx, ano: int | None = None):
    ano = ano or date.today().year
    proprios = {f.data: f for f in ctx.db.scalars(select(FeriadoAusencias).where(
        FeriadoAusencias.tenant_id == ctx.tenant_id, FeriadoAusencias.data >= date(ano, 1, 1), FeriadoAusencias.data <= date(ano, 12, 31)))}
    todos = Calendario(ctx.db, ctx.tenant_id).do_ano(ano)
    return [FeriadoOut(id=proprios[d].id if d in proprios else None, data=d, nome=n, proprio=d in proprios)
            for d, n in sorted(todos.items())]


@ferias_router.post("/feriados", response_model=FeriadoOut, status_code=201)
def criar_feriado(body: FeriadoIn, ctx: Ctx):
    if ctx.db.scalar(select(FeriadoAusencias.id).where(FeriadoAusencias.tenant_id == ctx.tenant_id, FeriadoAusencias.data == body.data)):
        raise HTTPException(400, "Já existe feriado do escritório nesta data.")
    f = FeriadoAusencias(tenant_id=ctx.tenant_id, data=body.data, nome=body.nome.strip())
    ctx.db.add(f)
    ctx.db.flush()
    _recalcular_todos(ctx)
    ctx.auditar("rh.feriado.criar", "rh_aus_feriado", f.id, descricao=f"{f.data:%d/%m/%Y} {f.nome}")
    ctx.db.commit()
    return FeriadoOut(id=f.id, data=f.data, nome=f.nome, proprio=True)


@ferias_router.delete("/feriados/{fid}", response_model=Mensagem)
def excluir_feriado(fid: int, ctx: Ctx):
    f = ctx.db.get(FeriadoAusencias, fid)
    if not f or f.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "FeriadoAusencias não encontrado.")
    ctx.auditar("rh.feriado.excluir", "rh_aus_feriado", f.id, descricao=f"{f.data:%d/%m/%Y} {f.nome}")
    ctx.db.delete(f)
    ctx.db.flush()
    _recalcular_todos(ctx)
    ctx.db.commit()
    return Mensagem(mensagem="FeriadoAusencias excluído.")


def _recalcular_todos(ctx: Contexto) -> None:
    cal = Calendario(ctx.db, ctx.tenant_id)
    for u in comum.colaboradores(ctx.db, ctx.tenant_id, so_ativos=False):
        if u.data_admissao:
            ferias.recalcular(ctx.db, ctx.tenant_id, u, cal=cal)


# ------------------------------------------------------------------ configuração (quem recebe os pedidos)
class ConfigFeriasOut(Schema):
    aprovadores_ids: list[int]
    emails_avisos: list[str]
    dias_alerta_vencimento: int


class ConfigFeriasIn(BaseModel):
    aprovadores_ids: list[int] = []
    emails_avisos: list[str] = []
    dias_alerta_vencimento: int = Field(60, ge=0, le=365)


@ferias_router.get("/config", response_model=ConfigFeriasOut)
def ler_config(ctx: Ctx):
    cfg = comum.config(ctx.db, ctx.tenant_id)
    ctx.db.commit()
    return cfg


@ferias_router.put("/config", response_model=ConfigFeriasOut)
def salvar_config(body: ConfigFeriasIn, ctx: Ctx):
    cfg = comum.config(ctx.db, ctx.tenant_id)
    ids = [i for i in dict.fromkeys(body.aprovadores_ids) if comum.usuario(ctx.db, ctx.tenant_id, i)]
    cfg.aprovadores_ids = ids
    cfg.emails_avisos = [e.strip() for e in body.emails_avisos if e.strip()]
    cfg.dias_alerta_vencimento = body.dias_alerta_vencimento
    ctx.auditar("rh.ferias.config", "rh_aus_config", ctx.tenant_id, depois=body.model_dump())
    ctx.db.commit()
    return cfg


# ------------------------------------------------------------------ pedidos
@ausencias_router.get("", response_model=list[AusenciaOut])
def listar(ctx: Ctx, usuario_id: int | None = None, tipo_id: int | None = None, status: str | None = None,
           de: date | None = None, ate: date | None = None):
    q = select(Ausencia).where(Ausencia.tenant_id == ctx.tenant_id)
    if usuario_id:
        q = q.where(Ausencia.usuario_id == usuario_id)
    if tipo_id:
        q = q.where(Ausencia.tipo_id == tipo_id)
    if status in STATUS_AUSENCIA:
        q = q.where(Ausencia.status == status)
    if de:
        q = q.where(Ausencia.data_fim >= de)
    if ate:
        q = q.where(Ausencia.data_inicio <= ate)
    return aus_out(ctx, list(ctx.db.scalars(q.order_by(Ausencia.data_inicio.desc(), Ausencia.id.desc()).limit(500))))


@ausencias_router.get("/exportar")
def exportar(ctx: Ctx, usuario_id: int | None = None, tipo_id: int | None = None, status: str | None = None,
             de: date | None = None, ate: date | None = None):
    from openpyxl import Workbook
    from openpyxl.styles import Font

    lista = listar(ctx, usuario_id, tipo_id, status, de, ate)
    wb = Workbook()
    ws = wb.active
    ws.title = "Ausências"
    ws.append(["Colaborador", "Tipo", "Início", "Fim", "Dias corridos", "Dias úteis", "Situação", "Decidido por", "Observação"])
    for c in ws[1]:
        c.font = Font(bold=True)
    for a in lista:
        ws.append([a.usuario_nome, a.tipo_nome, a.data_inicio, a.data_fim, a.dias_corridos, a.dias_uteis,
                   a.status.capitalize(), a.decidido_por_nome or "", a.observacao or ""])
        ws.cell(ws.max_row, 3).number_format = ws.cell(ws.max_row, 4).number_format = "DD/MM/YYYY"
    for col, larg in zip("ABCDEFGHI", (30, 28, 12, 12, 8, 8, 12, 24, 40), strict=True):
        ws.column_dimensions[col].width = larg
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": 'attachment; filename="ausencias.xlsx"'})


@ausencias_router.post("", response_model=AusenciaDetalhe, status_code=201)
async def criar(ctx: Ctx, usuario_id: int = Form(...), tipo_id: int = Form(...), data_inicio: date = Form(...),
                data_fim: date = Form(...), meio_periodo: bool = Form(False), observacao: str | None = Form(None),
                substituto_id: int | None = Form(None), anexo: UploadFile | None = File(None)):
    """O RH registra o pedido em nome do colaborador (segue o mesmo fluxo de aprovação)."""
    arq = await ler_anexo(anexo)
    with regra():
        a = ferias.criar_pedido(ctx.db, ctx.tenant_id, ctx.usuario, usuario_id=usuario_id, tipo_id=tipo_id,
                                inicio=data_inicio, fim=data_fim, meio_periodo=meio_periodo, observacao=observacao,
                                anexo=arq, substituto_id=substituto_id)
    ctx.auditar("rh.ausencia.criar", "rh_ausencia", a.id, descricao=f"{a.tipo.nome} {a.data_inicio:%d/%m/%Y}–{a.data_fim:%d/%m/%Y}")
    ctx.db.commit()
    return aus_detalhe(ctx, a, eh_rh=True)


@ausencias_router.get("/andamentos/{anid}/anexo")
def baixar_anexo(anid: int, ctx: Ctx):
    an = get_andamento(ctx, anid)
    return FileResponse(an.anexo_path, filename=an.anexo_nome or Path(an.anexo_path).name, content_disposition_type="inline")


@ausencias_router.get("/{aid}", response_model=AusenciaDetalhe)
def detalhe(aid: int, ctx: Ctx):
    return aus_detalhe(ctx, get_ausencia(ctx, aid), eh_rh=ctx.pode("rh_ausencias.editar"))


def decidir(ctx: Contexto, aid: int, acao: str, body: DecisaoIn, eh_rh: bool) -> AusenciaDetalhe:
    a = get_ausencia(ctx, aid)
    if not ferias.pode_decidir(ctx.db, ctx.tenant_id, ctx.usuario, a):
        raise HTTPException(403, "Você não decide este pedido.")
    with regra():
        if acao == "aprovar":
            ferias.aprovar(ctx.db, ctx.tenant_id, ctx.usuario, a, body.motivo, substituto_id=body.substituto_id)
        else:
            ferias.recusar(ctx.db, ctx.tenant_id, ctx.usuario, a, body.motivo or "")
    ctx.auditar(f"rh.ausencia.{acao}", "rh_ausencia", a.id, descricao=f"{a.tipo.nome} {a.data_inicio:%d/%m/%Y}",
                depois={"motivo": body.motivo})
    ctx.db.commit()
    return aus_detalhe(ctx, a, eh_rh=eh_rh)


@ausencias_router.post("/{aid}/aprovar", response_model=AusenciaDetalhe)
def aprovar(aid: int, body: DecisaoIn, ctx: Ctx):
    return decidir(ctx, aid, "aprovar", body, ctx.pode("rh_ausencias.editar"))


@ausencias_router.post("/{aid}/recusar", response_model=AusenciaDetalhe)
def recusar(aid: int, body: DecisaoIn, ctx: Ctx):
    return decidir(ctx, aid, "recusar", body, ctx.pode("rh_ausencias.editar"))


@ausencias_router.post("/{aid}/cancelar", response_model=AusenciaDetalhe)
def cancelar(aid: int, body: DecisaoIn, ctx: Ctx):
    a = get_ausencia(ctx, aid)
    with regra():
        ferias.cancelar(ctx.db, ctx.tenant_id, ctx.usuario, a, body.motivo, eh_rh=True)
    ctx.auditar("rh.ausencia.cancelar", "rh_ausencia", a.id, descricao=f"{a.tipo.nome} {a.data_inicio:%d/%m/%Y}")
    ctx.db.commit()
    return aus_detalhe(ctx, a, eh_rh=True)


@ausencias_router.post("/{aid}/mensagens", response_model=AusenciaDetalhe)
async def enviar_mensagem(aid: int, ctx: Ctx, texto: str | None = Form(None), anexo: UploadFile | None = File(None)):
    a = get_ausencia(ctx, aid)
    arq = await ler_anexo(anexo)
    with regra():
        ferias.mensagem(ctx.db, ctx.tenant_id, ctx.usuario, a, texto, arq)
    ctx.db.commit()
    return aus_detalhe(ctx, a, eh_rh=True)


# ------------------------------------------------------------------ tipos de ausência
class TipoOut(Schema):
    id: int
    nome: str
    codigo: str
    cor: str
    desconta_ferias: bool
    exige_anexo: bool
    exige_aprovacao: bool
    reserva_de_ferias: bool
    dias_por_periodo: int
    contagem: str
    aprovadores_ids: list[int]
    ativo: bool
    sistema: bool
    em_uso: int = 0


class TipoIn(BaseModel):
    nome: str = Field(min_length=1, max_length=80)
    cor: str = Field("#7C8FFF", pattern="^#[0-9A-Fa-f]{6}$")
    desconta_ferias: bool = False
    exige_anexo: bool = False
    exige_aprovacao: bool = True
    reserva_de_ferias: bool = False
    dias_por_periodo: int = Field(30, ge=1, le=60)
    contagem: str = Field("corridos", pattern="^(corridos|uteis)$")
    aprovadores_ids: list[int] = []
    ativo: bool = True


def _tipos_out(ctx: Contexto, tipos: list[TipoAusencia]) -> list[TipoOut]:
    uso = dict(ctx.db.execute(select(Ausencia.tipo_id, func.count()).where(Ausencia.tenant_id == ctx.tenant_id)
                              .group_by(Ausencia.tipo_id)).all())
    return [TipoOut.model_validate(t).model_copy(update={"em_uso": uso.get(t.id, 0)}) for t in tipos]


@tipos_router.get("", response_model=list[TipoOut])
def listar_tipos(ctx: Ctx, ativos: bool = False):
    ferias.garantir_tipos(ctx.db, ctx.tenant_id)
    q = select(TipoAusencia).where(TipoAusencia.tenant_id == ctx.tenant_id)
    if ativos:
        q = q.where(TipoAusencia.ativo)
    out = _tipos_out(ctx, list(ctx.db.scalars(q.order_by(TipoAusencia.nome))))
    ctx.db.commit()
    return out


def _slug(nome: str) -> str:
    import re
    import unicodedata

    s = unicodedata.normalize("NFKD", nome.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")[:24] or "tipo"


def _aplicar_tipo(ctx: Contexto, t: TipoAusencia, body: TipoIn) -> bool:
    if body.desconta_ferias and body.reserva_de_ferias:
        raise HTTPException(400, "A reserva de férias não desconta na hora do pedido: desmarque uma das opções.")
    regra_antes = (t.desconta_ferias, t.dias_por_periodo, t.contagem, t.ativo)
    dados = body.model_dump()
    dados["aprovadores_ids"] = [i for i in dict.fromkeys(body.aprovadores_ids) if comum.usuario(ctx.db, ctx.tenant_id, i)]
    dados["nome"] = body.nome.strip()
    for k, v in dados.items():
        setattr(t, k, v)
    return t.desconta_ferias != regra_antes[0] or (t.desconta_ferias and (t.dias_por_periodo, t.contagem, t.ativo)
                                                    != regra_antes[1:])


@tipos_router.post("", response_model=TipoOut, status_code=201)
def criar_tipo(body: TipoIn, ctx: Ctx):
    ferias.garantir_tipos(ctx.db, ctx.tenant_id)
    base, n = _slug(body.nome), 1
    codigo = base
    while ctx.db.scalar(select(TipoAusencia.id).where(TipoAusencia.tenant_id == ctx.tenant_id, TipoAusencia.codigo == codigo)):
        n += 1
        codigo = f"{base}_{n}"
    t = TipoAusencia(tenant_id=ctx.tenant_id, codigo=codigo, sistema=False)
    mudou = _aplicar_tipo(ctx, t, body)
    ctx.db.add(t)
    ctx.db.flush()
    if mudou:
        _recalcular_todos(ctx)
    ctx.auditar("rh.tipo_ausencia.criar", "rh_aus_tipo", t.id, descricao=t.nome)
    ctx.db.commit()
    return _tipos_out(ctx, [t])[0]


def _get_tipo(ctx: Contexto, tid: int) -> TipoAusencia:
    t = ctx.db.get(TipoAusencia, tid)
    if not t or t.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Tipo não encontrado.")
    return t


@tipos_router.put("/{tid}", response_model=TipoOut)
def editar_tipo(tid: int, body: TipoIn, ctx: Ctx):
    t = _get_tipo(ctx, tid)
    antes = TipoOut.model_validate(t).model_dump()
    mudou = _aplicar_tipo(ctx, t, body)
    ctx.db.flush()
    if mudou:
        _recalcular_todos(ctx)  # mudou a regra do direito: o saldo de todos é refeito
    ctx.auditar("rh.tipo_ausencia.editar", "rh_aus_tipo", t.id, descricao=t.nome, antes=antes, depois=body.model_dump())
    ctx.db.commit()
    return _tipos_out(ctx, [t])[0]


@tipos_router.delete("/{tid}", response_model=Mensagem)
def excluir_tipo(tid: int, ctx: Ctx):
    t = _get_tipo(ctx, tid)
    usado = ctx.db.scalar(select(Ausencia.id).where(Ausencia.tipo_id == t.id).limit(1))
    ctx.auditar("rh.tipo_ausencia.excluir", "rh_aus_tipo", t.id, descricao=t.nome)
    if usado or t.sistema:
        t.ativo = False
        msg = "Tipo desativado (tem pedidos ou é do sistema; o histórico fica)."
    else:
        ctx.db.delete(t)
        msg = "Tipo excluído."
    ctx.db.commit()
    return Mensagem(mensagem=msg)


# ------------------------------------------------------------------ períodos aquisitivos
@periodos_router.get("", response_model=list[PeriodoOut])
def listar_periodos(ctx: Ctx, usuario_id: int = Query(...)):
    u = comum.usuario(ctx.db, ctx.tenant_id, usuario_id)
    if not u:
        raise HTTPException(404, "Colaborador não encontrado.")
    r = ferias.resumo_pessoa(ctx.db, ctx.tenant_id, u)
    ctx.db.commit()
    return [PeriodoOut(**p) for p in r["periodos"]]


@periodos_router.post("/recalcular", response_model=Mensagem)
def recalcular_todos(ctx: Ctx):
    _recalcular_todos(ctx)
    ctx.auditar("rh.ferias.recalcular", "rh_aus_periodo", None, descricao="saldo de férias refeito para todos")
    ctx.db.commit()
    return Mensagem(mensagem="Saldo de férias refeito para todos os colaboradores.")
