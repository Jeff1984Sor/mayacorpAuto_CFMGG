"""Rotas do desempenho: a tela do RH (/rh/desempenho, permissão rh_desempenho) e o "Meu RH" (/rh/eu/desempenho, livre:
autoavaliação, avaliar a equipe como gestor, metas e feedback)."""

import io
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Query
from openpyxl import Workbook
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from app.core.deps import Contexto, Ctx
from app.core.models import Usuario
from app.core.schemas import Mensagem, Schema
from app.modules.rh_ponto.comum import (
    arquivo,
    avisar,
    equipe,
    equipe_de,
    hoje,
    nome_escritorio,
    obter,
    usuario_do_escritorio,
)
from app.modules.rh_ponto.desempenho import service
from app.modules.rh_ponto.desempenho.models import (
    ESCALA_NOTAS,
    DesempAvaliacao,
    DesempCiclo,
    DesempCompetencia,
    DesempFeedback,
    DesempMeta,
)

rh = APIRouter(prefix="/rh/desempenho", tags=["RH · desempenho"])
eu = APIRouter(prefix="/rh/eu/desempenho", tags=["RH · desempenho"])


# ================================================================ schemas
class CompetenciaIn(BaseModel):
    nome: str = Field(min_length=1, max_length=100)
    descricao: str | None = Field(None, max_length=255)
    ativo: bool = True


class CompetenciaOut(Schema):
    id: int
    nome: str
    descricao: str | None
    ativo: bool


class CicloIn(BaseModel):
    nome: str = Field(min_length=1, max_length=60)
    inicio: date
    fim: date
    prazo_auto: date
    prazo_gestor: date
    competencia_ids: list[int] = []
    incluir_metas: bool = True


class CicloOut(Schema):
    id: int
    nome: str
    inicio: date
    fim: date
    prazo_auto: date
    prazo_gestor: date
    status: str
    competencia_ids: list[int]
    incluir_metas: bool
    total: int = 0
    autoavaliadas: int = 0
    concluidas: int = 0
    media: Decimal | None = None


class NotaIn(BaseModel):
    id: int
    nota: int | None = None
    comentario: str | None = Field(None, max_length=300)


class AutoIn(BaseModel):
    notas: list[NotaIn] = []
    comentario: str | None = None
    enviar: bool = False


class MetaAvaliacaoIn(BaseModel):
    id: int
    avaliacao_gestor: str | None = None


class GestorIn(BaseModel):
    notas: list[NotaIn] = []
    comentario_gestor: str | None = None
    pontos_fortes: str | None = None
    pontos_melhoria: str | None = None
    plano_desenvolvimento: str | None = None
    metas: list[MetaAvaliacaoIn] = []
    concluir: bool = False


class AvaliadorIn(BaseModel):
    avaliador_id: int | None = None


class MetaIn(BaseModel):
    usuario_id: int | None = None  # vazio = a própria pessoa
    titulo: str = Field(min_length=1, max_length=160)
    descricao: str | None = None
    prazo: date | None = None
    peso: int = Field(1, ge=1, le=3)


class MetaPatch(BaseModel):
    progresso: int | None = Field(None, ge=0, le=100)
    status: str | None = Field(None, pattern="^(andamento|concluida|cancelada)$")
    titulo: str | None = Field(None, min_length=1, max_length=160)
    descricao: str | None = None
    prazo: date | None = None
    peso: int | None = Field(None, ge=1, le=3)


class MetaOut(Schema):
    id: int
    usuario_id: int
    usuario: str | None = None
    ciclo_id: int | None
    titulo: str
    descricao: str | None
    prazo: date | None
    peso: int
    progresso: int
    status: str
    avaliacao_gestor: str | None


class FeedbackIn(BaseModel):
    para_id: int
    tipo: str = Field("reconhecimento", pattern="^(reconhecimento|construtivo)$")
    texto: str = Field(min_length=2, max_length=4000)
    visivel: bool = True


class FeedbackOut(Schema):
    id: int
    de_id: int
    de: str | None = None
    para_id: int
    para: str | None = None
    data: date
    tipo: str
    texto: str
    visivel: bool


# ================================================================ ajudantes
def _nomes(ctx: Contexto, ids) -> dict[int, str]:
    ids = {i for i in ids if i}
    return dict(ctx.db.execute(select(Usuario.id, Usuario.nome).where(Usuario.id.in_(ids))).all()) if ids else {}


def _ciclo_out(ctx: Contexto, c: DesempCiclo) -> CicloOut:
    avs = list(ctx.db.scalars(select(DesempAvaliacao).where(DesempAvaliacao.ciclo_id == c.id)))
    notas = [a.nota_final for a in avs if a.nota_final is not None]
    return CicloOut.model_validate(c).model_copy(update={
        "total": len(avs), "autoavaliadas": sum(1 for a in avs if a.status != "pendente_auto"),
        "concluidas": sum(1 for a in avs if a.status == "concluida"),
        "media": (sum(notas) / len(notas)).quantize(Decimal("0.01")) if notas else None})


def _avaliacao(ctx: Contexto, aid: int) -> DesempAvaliacao:
    return obter(ctx.db, ctx.tenant_id, DesempAvaliacao, aid, "Avaliação")


def _av_out(ctx: Contexto, av: DesempAvaliacao, *, ver_gestor: bool = True, resumo: bool = False) -> dict:
    nomes = _nomes(ctx, [av.avaliado_id, av.avaliador_id])
    base = {
        "id": av.id, "ciclo_id": av.ciclo_id, "ciclo": av.ciclo.nome, "ciclo_status": av.ciclo.status,
        "prazo_auto": av.ciclo.prazo_auto, "prazo_gestor": av.ciclo.prazo_gestor,
        "avaliado_id": av.avaliado_id, "avaliado": nomes.get(av.avaliado_id), "avaliador_id": av.avaliador_id,
        "avaliador": nomes.get(av.avaliador_id), "status": av.status, "status_rotulo": service.ROTULO_STATUS[av.status],
        "nota_final": av.nota_final if ver_gestor else None, "travada": service.travada(av),
        "autoavaliada_em": av.autoavaliada_em, "concluida_em": av.concluida_em,
    }
    if resumo:
        return base
    metas = []
    if av.ciclo.incluir_metas:
        metas = [MetaOut.model_validate(m) for m in ctx.db.scalars(select(DesempMeta).where(
            DesempMeta.usuario_id == av.avaliado_id, DesempMeta.ciclo_id == av.ciclo_id,
            DesempMeta.status != "cancelada"))]
        if not ver_gestor:
            metas = [m.model_copy(update={"avaliacao_gestor": None}) for m in metas]
    return {
        **base,
        "notas": [{"id": n.id, "competencia_id": n.competencia_id, "competencia": n.competencia.nome,
                   "descricao": n.competencia.descricao, "nota_auto": n.nota_auto, "comentario_auto": n.comentario_auto,
                   "nota_gestor": n.nota_gestor if ver_gestor else None,
                   "comentario_gestor": n.comentario_gestor if ver_gestor else None} for n in av.notas],
        "comentario_avaliado": av.comentario_avaliado,
        **{k: (getattr(av, k) if ver_gestor else None)
           for k in ("comentario_gestor", "pontos_fortes", "pontos_melhoria", "plano_desenvolvimento")},
        "metas": metas, "escala": ESCALA_NOTAS,
    }


def _salvar_gestor(ctx: Contexto, av: DesempAvaliacao, dados: GestorIn) -> dict:
    service.avaliar_gestor(ctx.db, av, dados.model_dump(), dados.concluir)
    for m in dados.metas:
        meta = ctx.db.get(DesempMeta, m.id)
        if meta and meta.usuario_id == av.avaliado_id and meta.ciclo_id == av.ciclo_id:
            meta.avaliacao_gestor = (m.avaliacao_gestor or "").strip() or None
    ctx.auditar("concluir" if dados.concluir else "alterar", "avaliacao_desempenho", av.id,
                f"Avaliação de desempenho ({av.ciclo.nome}) {'concluída' if dados.concluir else 'salva'} pelo avaliador")
    ctx.db.commit()
    if dados.concluir:
        u = ctx.db.get(Usuario, av.avaliado_id)
        avisar(ctx.db, ctx.tenant_id, [u.email if u else None], f"Sua avaliação do ciclo {av.ciclo.nome} foi concluída",
               "Veja o resultado em Meu RH › Avaliação.")
    return _av_out(ctx, av)


def _pdf(ctx: Contexto, av: DesempAvaliacao):
    nomes = _nomes(ctx, [av.avaliado_id, av.avaliador_id])
    conteudo = service.pdf(av, nomes.get(av.avaliado_id, "?"), nomes.get(av.avaliador_id),
                           nome_escritorio(ctx.db, ctx.tenant_id))
    primeiro = (nomes.get(av.avaliado_id) or "avaliacao").split()[0]
    return arquivo(conteudo, f"avaliacao_{primeiro}_{av.ciclo.nome.replace('/', '-')}.pdf", "application/pdf")


# ================================================================ RH: resumo, competências, ciclos
@rh.get("/resumo")
def resumo(ctx: Ctx):
    ciclos = list(ctx.db.scalars(select(DesempCiclo).where(DesempCiclo.tenant_id == ctx.tenant_id)
                                 .order_by(DesempCiclo.inicio.desc())))
    aberto = next((c for c in ciclos if c.status == "aberto"), None)
    ranking = []
    if aberto:
        avs = ctx.db.scalars(select(DesempAvaliacao).where(DesempAvaliacao.ciclo_id == aberto.id, DesempAvaliacao.status == "concluida")
                             .order_by(DesempAvaliacao.nota_final.desc()).limit(10))
        ranking = [_av_out(ctx, a, resumo=True) for a in avs]
    return {"aberto": _ciclo_out(ctx, aberto) if aberto else None, "ranking": ranking,
            "ciclos": [_ciclo_out(ctx, c) for c in ciclos]}


@rh.get("/competencias", response_model=list[CompetenciaOut])
def listar_competencias(ctx: Ctx):
    return list(ctx.db.scalars(select(DesempCompetencia).where(DesempCompetencia.tenant_id == ctx.tenant_id)
                               .order_by(DesempCompetencia.ativo.desc(), DesempCompetencia.nome)))


@rh.post("/competencias", response_model=CompetenciaOut, status_code=201)
def criar_competencia(dados: CompetenciaIn, ctx: Ctx):
    c = DesempCompetencia(tenant_id=ctx.tenant_id, nome=dados.nome.strip(), descricao=(dados.descricao or "").strip() or None,
                    ativo=dados.ativo)
    ctx.db.add(c)
    ctx.db.flush()
    ctx.auditar("criar", "competencia", c.id, c.nome)
    ctx.db.commit()
    return c


@rh.put("/competencias/{cid}", response_model=CompetenciaOut)
def alterar_competencia(cid: int, dados: CompetenciaIn, ctx: Ctx):
    c = obter(ctx.db, ctx.tenant_id, DesempCompetencia, cid, "Competência")
    c.nome, c.descricao, c.ativo = dados.nome.strip(), (dados.descricao or "").strip() or None, dados.ativo
    ctx.auditar("alterar", "competencia", c.id, c.nome)
    ctx.db.commit()
    return c


@rh.get("/ciclos", response_model=list[CicloOut])
def listar_ciclos(ctx: Ctx):
    cs = ctx.db.scalars(select(DesempCiclo).where(DesempCiclo.tenant_id == ctx.tenant_id)
                        .order_by(DesempCiclo.inicio.desc()))
    return [_ciclo_out(ctx, c) for c in cs]


def _aplicar_ciclo(ctx: Contexto, c: DesempCiclo, d: CicloIn) -> None:
    if d.fim < d.inicio:
        raise HTTPException(400, "O fim do ciclo precisa ser depois do início.")
    if d.prazo_gestor < d.prazo_auto:
        raise HTTPException(400, "O prazo do gestor precisa ser depois do prazo da autoavaliação.")
    validas = set(ctx.db.scalars(select(DesempCompetencia.id).where(DesempCompetencia.tenant_id == ctx.tenant_id,
                                                               DesempCompetencia.id.in_(d.competencia_ids or [0]))))
    c.nome, c.inicio, c.fim, c.prazo_auto, c.prazo_gestor = d.nome.strip(), d.inicio, d.fim, d.prazo_auto, d.prazo_gestor
    c.competencia_ids, c.incluir_metas = sorted(validas), d.incluir_metas


@rh.post("/ciclos", response_model=CicloOut, status_code=201)
def criar_ciclo(dados: CicloIn, ctx: Ctx):
    c = DesempCiclo(tenant_id=ctx.tenant_id, criado_por_id=ctx.usuario.id)
    _aplicar_ciclo(ctx, c, dados)
    ctx.db.add(c)
    ctx.db.flush()
    ctx.auditar("criar", "ciclo_avaliacao", c.id, f"Ciclo {c.nome} (rascunho)")
    ctx.db.commit()
    return _ciclo_out(ctx, c)


@rh.put("/ciclos/{cid}", response_model=CicloOut)
def alterar_ciclo(cid: int, dados: CicloIn, ctx: Ctx):
    c = obter(ctx.db, ctx.tenant_id, DesempCiclo, cid, "Ciclo")
    if c.status == "encerrado":
        raise HTTPException(409, "Ciclo encerrado não muda.")
    competencias_antes = list(c.competencia_ids or [])
    _aplicar_ciclo(ctx, c, dados)
    if c.status == "aberto":
        c.competencia_ids = competencias_antes  # aberto: só datas e nome (as notas já foram criadas)
    ctx.auditar("alterar", "ciclo_avaliacao", c.id, f"Ciclo {c.nome}")
    ctx.db.commit()
    return _ciclo_out(ctx, c)


@rh.delete("/ciclos/{cid}", response_model=Mensagem)
def excluir_ciclo(cid: int, ctx: Ctx):
    c = obter(ctx.db, ctx.tenant_id, DesempCiclo, cid, "Ciclo")
    if c.status != "rascunho":
        raise HTTPException(409, "Só um ciclo em rascunho pode ser excluído.")
    ctx.auditar("excluir", "ciclo_avaliacao", c.id, f"Ciclo {c.nome}")
    ctx.db.delete(c)
    ctx.db.commit()
    return Mensagem(mensagem="Ciclo excluído.")


@rh.post("/ciclos/{cid}/abrir")
def abrir_ciclo(cid: int, ctx: Ctx):
    c = obter(ctx.db, ctx.tenant_id, DesempCiclo, cid, "Ciclo")
    r = service.abrir(ctx.db, c)
    ctx.auditar("abrir", "ciclo_avaliacao", c.id, f"Ciclo {c.nome} aberto com {len(r['criadas'])} avaliação(ões)")
    ctx.db.commit()
    service.avisar_abertura(ctx.db, c, r["criadas"])
    return {"ciclo": _ciclo_out(ctx, c), "criadas": len(r["criadas"]), "sem_gestor": r["sem_gestor"]}


@rh.post("/ciclos/{cid}/encerrar", response_model=CicloOut)
def encerrar_ciclo(cid: int, ctx: Ctx):
    c = obter(ctx.db, ctx.tenant_id, DesempCiclo, cid, "Ciclo")
    if c.status != "aberto":
        raise HTTPException(409, "Só um ciclo aberto pode ser encerrado.")
    c.status = "encerrado"
    ctx.auditar("encerrar", "ciclo_avaliacao", c.id, f"Ciclo {c.nome} encerrado")
    ctx.db.commit()
    return _ciclo_out(ctx, c)


@rh.get("/ciclos/{cid}/avaliacoes")
def avaliacoes_do_ciclo(ctx: Ctx, cid: int, status: str | None = Query(None, pattern="^(pendente_auto|pendente_gestor|concluida)$")):
    c = obter(ctx.db, ctx.tenant_id, DesempCiclo, cid, "Ciclo")
    q = select(DesempAvaliacao).where(DesempAvaliacao.ciclo_id == c.id)
    if status:
        q = q.where(DesempAvaliacao.status == status)
    out = [_av_out(ctx, a, resumo=True) for a in ctx.db.scalars(q)]
    return sorted(out, key=lambda a: a["avaliado"] or "")


@rh.get("/ciclos/{cid}/exportar")
def exportar_ciclo(ctx: Ctx, cid: int):
    c = obter(ctx.db, ctx.tenant_id, DesempCiclo, cid, "Ciclo")
    wb = Workbook()
    ws = wb.active
    ws.title = c.nome.replace("/", "-")[:30] or "Ciclo"
    ws.append(["Avaliado", "Avaliador", "Situação", "Nota final", "Pontos fortes", "Pontos de melhoria", "Plano"])
    avs = list(ctx.db.scalars(select(DesempAvaliacao).where(DesempAvaliacao.ciclo_id == c.id)))
    nomes = _nomes(ctx, [a.avaliado_id for a in avs] + [a.avaliador_id for a in avs])
    for a in sorted(avs, key=lambda a: nomes.get(a.avaliado_id, "")):
        ws.append([nomes.get(a.avaliado_id), nomes.get(a.avaliador_id) or "RH", service.ROTULO_STATUS[a.status],
                   float(a.nota_final) if a.nota_final is not None else None, a.pontos_fortes, a.pontos_melhoria,
                   a.plano_desenvolvimento])
    buf = io.BytesIO()
    wb.save(buf)
    return arquivo(buf.getvalue(), f"avaliacoes_{c.nome.replace('/', '-')}.xlsx")


@rh.get("/avaliacoes/{aid}")
def ver_avaliacao(aid: int, ctx: Ctx):
    return _av_out(ctx, _avaliacao(ctx, aid))


@rh.put("/avaliacoes/{aid}/gestor")
def rh_avalia(aid: int, dados: GestorIn, ctx: Ctx):
    """O RH avalia no lugar do gestor (avaliação sem gestor na ficha)."""
    return _salvar_gestor(ctx, _avaliacao(ctx, aid), dados)


@rh.put("/avaliacoes/{aid}/avaliador")
def trocar_avaliador(aid: int, dados: AvaliadorIn, ctx: Ctx):
    av = _avaliacao(ctx, aid)
    if service.travada(av):
        raise HTTPException(409, "Esta avaliação está concluída (ou o ciclo foi encerrado).")
    if dados.avaliador_id:
        u = usuario_do_escritorio(ctx.db, ctx.tenant_id, dados.avaliador_id, rotulo="Avaliador")
        if u.id == av.avaliado_id:
            raise HTTPException(400, "A pessoa não pode ser avaliadora de si mesma.")
    av.avaliador_id = dados.avaliador_id
    ctx.auditar("alterar", "avaliacao_desempenho", av.id, "Avaliador trocado")
    ctx.db.commit()
    return _av_out(ctx, av, resumo=True)


@rh.get("/avaliacoes/{aid}/pdf")
def pdf_avaliacao(aid: int, ctx: Ctx):
    return _pdf(ctx, _avaliacao(ctx, aid))


@rh.get("/pessoa/{uid}")
def desempenho_da_pessoa(uid: int, ctx: Ctx):
    """Aba da ficha do colaborador: avaliações, metas e feedbacks."""
    u = usuario_do_escritorio(ctx.db, ctx.tenant_id, uid)
    avs = ctx.db.scalars(select(DesempAvaliacao).where(DesempAvaliacao.avaliado_id == u.id).order_by(DesempAvaliacao.id.desc()))
    metas = ctx.db.scalars(select(DesempMeta).where(DesempMeta.usuario_id == u.id)
                           .order_by(DesempMeta.status, DesempMeta.prazo))
    fbs = list(ctx.db.scalars(select(DesempFeedback).where(DesempFeedback.para_id == u.id).order_by(DesempFeedback.data.desc()).limit(50)))
    return {"avaliacoes": [_av_out(ctx, a, resumo=True) for a in avs], "metas": [MetaOut.model_validate(m) for m in metas],
            "feedbacks": _feedbacks_out(ctx, fbs)}


@rh.get("/metas", response_model=list[MetaOut])
def listar_metas(ctx: Ctx, usuario_id: int | None = None, status: str | None = None):
    q = select(DesempMeta).where(DesempMeta.tenant_id == ctx.tenant_id)
    if usuario_id:
        q = q.where(DesempMeta.usuario_id == usuario_id)
    if status:
        q = q.where(DesempMeta.status == status)
    ms = list(ctx.db.scalars(q.order_by(DesempMeta.peso.desc(), DesempMeta.prazo).limit(500)))
    nomes = _nomes(ctx, [m.usuario_id for m in ms])
    return [MetaOut.model_validate(m).model_copy(update={"usuario": nomes.get(m.usuario_id)}) for m in ms]


@rh.post("/metas", response_model=MetaOut, status_code=201)
def rh_cria_meta(dados: MetaIn, ctx: Ctx):
    if not dados.usuario_id:
        raise HTTPException(400, "Escolha o colaborador da meta.")
    return _criar_meta(ctx, dados, usuario_do_escritorio(ctx.db, ctx.tenant_id, dados.usuario_id))


@rh.patch("/metas/{mid}", response_model=MetaOut)
def rh_altera_meta(mid: int, dados: MetaPatch, ctx: Ctx):
    return _alterar_meta(ctx, obter(ctx.db, ctx.tenant_id, DesempMeta, mid, "Meta"), dados)


@rh.get("/feedbacks", response_model=list[FeedbackOut])
def listar_feedbacks(ctx: Ctx, usuario_id: int | None = None):
    q = select(DesempFeedback).where(DesempFeedback.tenant_id == ctx.tenant_id)
    if usuario_id:
        q = q.where(or_(DesempFeedback.para_id == usuario_id, DesempFeedback.de_id == usuario_id))
    return _feedbacks_out(ctx, list(ctx.db.scalars(q.order_by(DesempFeedback.data.desc(), DesempFeedback.id.desc()).limit(300))))


# ================================================================ metas e feedback (comuns)
def _criar_meta(ctx: Contexto, dados: MetaIn, alvo: Usuario) -> MetaOut:
    aberto = ctx.db.scalar(select(DesempCiclo.id).where(DesempCiclo.tenant_id == ctx.tenant_id,
                                                           DesempCiclo.status == "aberto"))
    m = DesempMeta(tenant_id=ctx.tenant_id, usuario_id=alvo.id, ciclo_id=aberto, titulo=dados.titulo.strip(),
                       descricao=(dados.descricao or "").strip() or None, prazo=dados.prazo, peso=dados.peso,
                       criado_por_id=ctx.usuario.id)
    ctx.db.add(m)
    ctx.db.flush()
    ctx.auditar("criar", "meta_desempenho", m.id, f"Meta de {alvo.nome}: {m.titulo}")
    ctx.db.commit()
    return MetaOut.model_validate(m).model_copy(update={"usuario": alvo.nome})


def _alterar_meta(ctx: Contexto, m: DesempMeta, dados: MetaPatch) -> MetaOut:
    for campo in ("titulo", "descricao", "prazo", "peso", "status"):
        v = getattr(dados, campo)
        if v is not None:
            setattr(m, campo, v.strip() if isinstance(v, str) and campo != "status" else v)
    if dados.progresso is not None:
        m.progresso = dados.progresso
        if m.progresso == 100 and m.status == "andamento":
            m.status = "concluida"
    ctx.auditar("alterar", "meta_desempenho", m.id, f"Meta {m.titulo}: {m.progresso}% ({m.status})")
    ctx.db.commit()
    return MetaOut.model_validate(m)


def _feedbacks_out(ctx: Contexto, fbs: list[DesempFeedback]) -> list[FeedbackOut]:
    nomes = _nomes(ctx, [f.de_id for f in fbs] + [f.para_id for f in fbs])
    return [FeedbackOut.model_validate(f).model_copy(update={"de": nomes.get(f.de_id), "para": nomes.get(f.para_id)})
            for f in fbs]


# ================================================================ Meu RH
def _sou_avaliador(ctx: Contexto, av: DesempAvaliacao) -> bool:
    return av.avaliador_id == ctx.usuario.id or ctx.pode("rh_desempenho.editar")


@eu.get("")
def minha_area(ctx: Ctx):
    u = ctx.usuario
    aberta = ctx.db.scalar(select(DesempAvaliacao).join(DesempCiclo).where(
        DesempAvaliacao.avaliado_id == u.id, DesempCiclo.status == "aberto"))
    historico = ctx.db.scalars(select(DesempAvaliacao).where(DesempAvaliacao.avaliado_id == u.id, DesempAvaliacao.status == "concluida")
                               .order_by(DesempAvaliacao.id.desc()))
    a_fazer = ctx.db.scalars(select(DesempAvaliacao).join(DesempCiclo).where(
        DesempAvaliacao.avaliador_id == u.id, DesempCiclo.status == "aberto"))
    metas = ctx.db.scalars(select(DesempMeta).where(DesempMeta.usuario_id == u.id, DesempMeta.status != "cancelada")
                           .order_by(DesempMeta.status, DesempMeta.peso.desc(), DesempMeta.prazo))
    recebidos = list(ctx.db.scalars(select(DesempFeedback).where(DesempFeedback.para_id == u.id, DesempFeedback.visivel.is_(True))
                                    .order_by(DesempFeedback.data.desc()).limit(20)))
    dados = list(ctx.db.scalars(select(DesempFeedback).where(DesempFeedback.de_id == u.id).order_by(DesempFeedback.data.desc()).limit(20)))
    ids_equipe = equipe_de(ctx.db, u.id)
    metas_equipe = list(ctx.db.scalars(select(DesempMeta).where(
        DesempMeta.usuario_id.in_(ids_equipe or {0}), DesempMeta.status != "cancelada")))
    nomes = _nomes(ctx, [m.usuario_id for m in metas_equipe])
    return {
        "aberta": _av_out(ctx, aberta, ver_gestor=aberta.status == "concluida") if aberta else None,
        "historico": [_av_out(ctx, a, resumo=True) for a in historico],
        "a_avaliar": sorted((_av_out(ctx, a, resumo=True) for a in a_fazer), key=lambda a: a["avaliado"] or ""),
        "metas": [MetaOut.model_validate(m) for m in metas],
        "equipe": [{"id": x.id, "nome": x.nome} for x in equipe(ctx.db, ctx.tenant_id) if x.id in ids_equipe],
        "metas_equipe": [MetaOut.model_validate(m).model_copy(update={"usuario": nomes.get(m.usuario_id)}) for m in metas_equipe],
        "feedbacks_recebidos": _feedbacks_out(ctx, recebidos), "feedbacks_dados": _feedbacks_out(ctx, dados),
    }


@eu.get("/colegas")
def colegas(ctx: Ctx):
    return [{"id": x.id, "nome": x.nome} for x in equipe(ctx.db, ctx.tenant_id) if x.id != ctx.usuario.id]


@eu.get("/avaliacoes/{aid}")
def ver_minha(aid: int, ctx: Ctx):
    av = _avaliacao(ctx, aid)
    if av.avaliado_id == ctx.usuario.id:
        return _av_out(ctx, av, ver_gestor=av.status == "concluida" or _sou_avaliador(ctx, av))
    if _sou_avaliador(ctx, av):
        return _av_out(ctx, av)
    raise HTTPException(404, "Avaliação não encontrada.")


@eu.put("/avaliacoes/{aid}/auto")
def autoavaliacao(aid: int, dados: AutoIn, ctx: Ctx):
    av = _avaliacao(ctx, aid)
    if av.avaliado_id != ctx.usuario.id:
        raise HTTPException(404, "Avaliação não encontrada.")
    service.autoavaliar(ctx.db, av, [n.model_dump() for n in dados.notas], dados.comentario, dados.enviar)
    ctx.auditar("enviar" if dados.enviar else "alterar", "avaliacao_desempenho", av.id,
                f"Autoavaliação ({av.ciclo.nome}) {'enviada' if dados.enviar else 'salva'}")
    ctx.db.commit()
    if dados.enviar and av.avaliador_id and (g := ctx.db.get(Usuario, av.avaliador_id)):
        avisar(ctx.db, ctx.tenant_id, [g.email], f"{ctx.usuario.nome} concluiu a autoavaliação",
               f"Avalie até {av.ciclo.prazo_gestor:%d/%m/%Y} em Meu RH › Avaliação › Minha equipe.")
    return _av_out(ctx, av, ver_gestor=False)


@eu.put("/avaliacoes/{aid}/gestor")
def gestor_avalia(aid: int, dados: GestorIn, ctx: Ctx):
    av = _avaliacao(ctx, aid)
    if av.avaliado_id == ctx.usuario.id or not _sou_avaliador(ctx, av):
        raise HTTPException(403, "Só o avaliador (gestor direto) ou o RH avalia esta pessoa.")
    return _salvar_gestor(ctx, av, dados)


@eu.get("/avaliacoes/{aid}/pdf")
def meu_pdf(aid: int, ctx: Ctx):
    av = _avaliacao(ctx, aid)
    if not ((av.avaliado_id == ctx.usuario.id and av.status == "concluida") or _sou_avaliador(ctx, av)):
        raise HTTPException(404, "Avaliação não encontrada.")
    return _pdf(ctx, av)


@eu.post("/metas", response_model=MetaOut, status_code=201)
def criar_minha_meta(dados: MetaIn, ctx: Ctx):
    alvo = ctx.usuario
    if dados.usuario_id and dados.usuario_id != ctx.usuario.id:
        if dados.usuario_id not in equipe_de(ctx.db, ctx.usuario.id) and not ctx.pode("rh_desempenho.editar"):
            raise HTTPException(403, "Você só cria metas para você e para a sua equipe.")
        alvo = usuario_do_escritorio(ctx.db, ctx.tenant_id, dados.usuario_id)
    return _criar_meta(ctx, dados, alvo)


@eu.patch("/metas/{mid}", response_model=MetaOut)
def alterar_minha_meta(mid: int, dados: MetaPatch, ctx: Ctx):
    m = obter(ctx.db, ctx.tenant_id, DesempMeta, mid, "Meta")
    if not (m.usuario_id == ctx.usuario.id or m.usuario_id in equipe_de(ctx.db, ctx.usuario.id)
            or ctx.pode("rh_desempenho.editar")):
        raise HTTPException(404, "Meta não encontrada.")
    return _alterar_meta(ctx, m, dados)


@eu.post("/feedbacks", response_model=FeedbackOut, status_code=201)
def dar_feedback(dados: FeedbackIn, ctx: Ctx):
    para = usuario_do_escritorio(ctx.db, ctx.tenant_id, dados.para_id)
    if para.id == ctx.usuario.id:
        raise HTTPException(400, "O feedback é para outra pessoa.")
    f = DesempFeedback(tenant_id=ctx.tenant_id, de_id=ctx.usuario.id, para_id=para.id, data=hoje(), tipo=dados.tipo,
                 texto=dados.texto.strip(), visivel=dados.visivel)
    ctx.db.add(f)
    ctx.db.flush()
    ctx.auditar("criar", "feedback", f.id, f"Feedback para {para.nome}")
    ctx.db.commit()
    if f.visivel:
        avisar(ctx.db, ctx.tenant_id, [para.email], f"Você recebeu um feedback de {ctx.usuario.nome}", f.texto)
    return _feedbacks_out(ctx, [f])[0]


def pendencias(db, tenant_id: int) -> dict[str, int]:
    """Para o painel: avaliações do ciclo aberto ainda não concluídas."""
    q = select(DesempAvaliacao.status, func.count()).join(DesempCiclo).where(
        DesempAvaliacao.tenant_id == tenant_id, DesempCiclo.status == "aberto").group_by(DesempAvaliacao.status)
    por = dict(db.execute(q).all())
    return {"pendente_auto": por.get("pendente_auto", 0), "pendente_gestor": por.get("pendente_gestor", 0),
            "concluida": por.get("concluida", 0)}

