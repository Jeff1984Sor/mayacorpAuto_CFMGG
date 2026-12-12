"""Recrutamento: a tela do RH (/rh/recrutamento, permissão rh_recrutamento) e o portal público de vagas (/public/vagas).

O portal não tem login: o link leva um token (JWT do sistema, tipo "vagas") com o escritório dentro. No modo um banco
por escritório, o middleware lê o `?token=` e escolhe o banco pelo claim `cli`; o claim `t` diz o escritório (tenant).
A triagem por IA do RCA ficou de fora (custa); a decisão é sempre humana.
"""

import io
import re
import secrets
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import jwt
from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from openpyxl import Workbook
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from app.core import tenancy
from app.core.config import settings
from app.core.deps import DB, Contexto, Ctx
from app.core.models import Cargo, Usuario
from app.core.schemas import Mensagem, Schema
from app.modules.rh_ponto.comum import BRASILIA, arquivo, avisar, hoje, nome_escritorio, obter, usuario_do_escritorio
from app.modules.rh_ponto.recrutamento.models import (
    ETAPAS_PADRAO,
    MODALIDADES,
    ORIGENS,
    TIPOS_CONTRATO,
    RecrutCandidato,
    RecrutCandidatura,
    RecrutEntrevista,
    RecrutEtapa,
    RecrutHistorico,
    RecrutVaga,
)

rh = APIRouter(prefix="/rh/recrutamento", tags=["RH · recrutamento"])
publico = APIRouter(prefix="/public/vagas", tags=["RH · recrutamento (portal público)"])

LIMITE_CV = 5 * 1024 * 1024
ROTULO_STATUS_VAGA = {"rascunho": "Rascunho", "aberta": "Aberta", "pausada": "Pausada", "encerrada": "Encerrada"}
ROTULO_STATUS_CAND = {"em_processo": "Em processo", "aprovado": "Contratado", "reprovado": "Reprovado", "desistiu": "Desistiu"}
TIPOS_ENTREVISTA = {"rh": "RH", "tecnica": "Técnica", "gestor": "Gestor"}


# ================================================================ schemas
class VagaIn(BaseModel):
    titulo: str = Field(min_length=1, max_length=160)
    cargo_id: int | None = None
    departamento: str | None = Field(None, max_length=120)
    descricao: str = ""
    requisitos: str | None = None
    tipo_contrato: str = Field("clt", pattern="^(clt|pj|estagio|autonomo|temporario)$")
    modalidade: str = Field("hibrido", pattern="^(presencial|hibrido|remoto)$")
    cidade: str | None = Field(None, max_length=100)
    salario_min: Decimal | None = Field(None, ge=0)
    salario_max: Decimal | None = Field(None, ge=0)
    exibir_salario: bool = False
    quantidade: int = Field(1, ge=1, le=999)
    gestor_id: int | None = None
    publica: bool = True


class VagaOut(Schema):
    id: int
    titulo: str
    cargo_id: int | None
    cargo: str | None = None
    departamento: str | None
    descricao: str
    requisitos: str | None
    tipo_contrato: str
    modalidade: str
    cidade: str | None
    salario_min: Decimal | None
    salario_max: Decimal | None
    exibir_salario: bool
    quantidade: int
    gestor_id: int | None
    gestor: str | None = None
    status: str
    publica: bool
    aberta_em: date | None
    encerrada_em: date | None
    dias_aberta: int = 0
    em_processo: int = 0
    total_candidaturas: int = 0
    contratados: int = 0
    etapas: list[dict] = []


class EtapaIn(BaseModel):
    id: int | None = None
    nome: str = Field(min_length=1, max_length=60)


class CandidatoIn(BaseModel):
    nome: str = Field(min_length=1, max_length=160)
    email: str = Field(min_length=3, max_length=200)
    telefone: str | None = Field(None, max_length=40)
    cidade: str | None = Field(None, max_length=100)
    linkedin: str | None = Field(None, max_length=300)
    oab: str | None = Field(None, max_length=30)
    origem: str = Field("indicacao", pattern="^(portal|indicacao|linkedin|outro)$")
    observacoes: str | None = None


class CandidatoOut(Schema):
    id: int
    nome: str
    email: str
    telefone: str | None
    cidade: str | None
    linkedin: str | None
    oab: str | None
    origem: str
    consentimento_lgpd: bool
    observacoes: str | None
    tem_curriculo: bool = False
    curriculo_nome: str | None
    criado_em: datetime
    candidaturas: list[dict] = []


class CandidaturaIn(BaseModel):
    vaga_id: int
    candidato_id: int


class CandidaturaPatch(BaseModel):
    avaliacao_interna: int | None = Field(None, ge=0, le=5)
    observacoes: str | None = None
    responsavel_id: int | None = None


class MoverIn(BaseModel):
    etapa_id: int
    comentario: str | None = Field(None, max_length=255)
    avisar_candidato: bool = True


class SituacaoIn(BaseModel):
    status: str = Field(pattern="^(em_processo|reprovado|desistiu)$")
    motivo: str | None = Field(None, max_length=200)


class EntrevistaIn(BaseModel):
    data_hora: datetime
    entrevistador_id: int | None = None
    tipo: str = Field("rh", pattern="^(rh|tecnica|gestor)$")
    local_ou_link: str | None = Field(None, max_length=200)
    avisar_candidato: bool = True


class EntrevistaPatch(BaseModel):
    feedback: str | None = None
    nota: int | None = Field(None, ge=0, le=5)
    realizada: bool = True


# ================================================================ ajudantes
def _nomes(ctx: Contexto, ids) -> dict[int, str]:
    ids = {i for i in ids if i}
    return dict(ctx.db.execute(select(Usuario.id, Usuario.nome).where(Usuario.id.in_(ids))).all()) if ids else {}


def _etapas(db, vaga_id: int) -> list[RecrutEtapa]:
    return list(db.scalars(select(RecrutEtapa).where(RecrutEtapa.vaga_id == vaga_id).order_by(RecrutEtapa.ordem, RecrutEtapa.id)))


def dias_aberta(v: RecrutVaga) -> int:
    return ((v.encerrada_em or hoje()) - v.aberta_em).days if v.aberta_em else 0


def _vaga_out(ctx: Contexto, v: RecrutVaga) -> VagaOut:
    contagem = dict(ctx.db.execute(select(RecrutCandidatura.status, func.count()).where(RecrutCandidatura.vaga_id == v.id)
                                   .group_by(RecrutCandidatura.status)).all())
    cargo = ctx.db.get(Cargo, v.cargo_id) if v.cargo_id else None
    return VagaOut.model_validate(v).model_copy(update={
        "cargo": cargo.nome if cargo else None, "gestor": _nomes(ctx, [v.gestor_id]).get(v.gestor_id),
        "dias_aberta": dias_aberta(v), "em_processo": contagem.get("em_processo", 0),
        "total_candidaturas": sum(contagem.values()), "contratados": contagem.get("aprovado", 0),
        "etapas": [{"id": e.id, "nome": e.nome, "ordem": e.ordem} for e in _etapas(ctx.db, v.id)]})


def _candidato_out(ctx: Contexto, c: RecrutCandidato, *, com_candidaturas: bool = True) -> CandidatoOut:
    cands = []
    if com_candidaturas:
        for k, titulo in ctx.db.execute(select(RecrutCandidatura, RecrutVaga.titulo).join(RecrutVaga).where(RecrutCandidatura.candidato_id == c.id)
                                        .order_by(RecrutCandidatura.id.desc())):
            cands.append({"id": k.id, "vaga_id": k.vaga_id, "vaga": titulo, "status": k.status,
                          "status_rotulo": ROTULO_STATUS_CAND[k.status]})
    return CandidatoOut.model_validate(c).model_copy(update={
        "tem_curriculo": bool(c.curriculo_path and Path(c.curriculo_path).exists()), "candidaturas": cands})


def _candidatura_resumo(ctx: Contexto, k: RecrutCandidatura, cand: RecrutCandidato, etapas: dict[int, str]) -> dict:
    return {"id": k.id, "vaga_id": k.vaga_id, "candidato_id": cand.id, "nome": cand.nome, "email": cand.email,
            "telefone": cand.telefone, "cidade": cand.cidade, "oab": cand.oab, "origem": cand.origem,
            "etapa_id": k.etapa_id, "etapa": etapas.get(k.etapa_id or 0), "status": k.status,
            "status_rotulo": ROTULO_STATUS_CAND[k.status], "avaliacao_interna": k.avaliacao_interna,
            "criado_em": k.criado_em, "atualizado_em": k.atualizado_em,
            "tem_curriculo": bool(cand.curriculo_path)}


def _historico(db, k: RecrutCandidatura, quem: Usuario | None, de: str | None = None, para: str | None = None,
               comentario: str | None = None) -> None:
    db.add(RecrutHistorico(tenant_id=k.tenant_id, candidatura_id=k.id, quem_id=quem.id if quem else None,
                                de_etapa=de, para_etapa=para, comentario=(comentario or "")[:255] or None))


def criar_vaga_etapas(db, v: RecrutVaga) -> None:
    for i, nome in enumerate(ETAPAS_PADRAO, 1):
        db.add(RecrutEtapa(tenant_id=v.tenant_id, vaga_id=v.id, ordem=i, nome=nome))


def candidatar(db, v: RecrutVaga, cand: RecrutCandidato, quem: Usuario | None, comentario: str) -> RecrutCandidatura:
    if db.scalar(select(RecrutCandidatura.id).where(RecrutCandidatura.vaga_id == v.id, RecrutCandidatura.candidato_id == cand.id)):
        raise HTTPException(409, f"{cand.nome} já está nesta vaga.")
    etapas = _etapas(db, v.id)
    k = RecrutCandidatura(tenant_id=v.tenant_id, vaga_id=v.id, candidato_id=cand.id, etapa_id=etapas[0].id if etapas else None)
    db.add(k)
    db.flush()
    _historico(db, k, quem, para=etapas[0].nome if etapas else None, comentario=comentario)
    return k


def _pasta_cv() -> Path:
    p = tenancy.pasta_base() / "rh" / "curriculos"
    p.mkdir(parents=True, exist_ok=True)
    return p


async def _guardar_cv(cand: RecrutCandidato, upload: UploadFile) -> None:
    nome = (upload.filename or "curriculo").strip()
    ext = Path(nome).suffix.lower()
    if ext not in (".pdf", ".doc", ".docx"):
        raise HTTPException(400, "Envie o currículo em PDF ou Word.")
    conteudo = await upload.read()
    if len(conteudo) > LIMITE_CV:
        raise HTTPException(400, "Currículo acima de 5 MB.")
    if not conteudo:
        raise HTTPException(400, "O arquivo do currículo está vazio.")
    destino = _pasta_cv() / f"cand_{cand.id}_{secrets.token_hex(4)}{ext}"
    destino.write_bytes(conteudo)
    if cand.curriculo_path and Path(cand.curriculo_path).exists():
        Path(cand.curriculo_path).unlink(missing_ok=True)
    cand.curriculo_path, cand.curriculo_nome = str(destino), nome[:200]


def _email_ok(email: str) -> str:
    email = email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(400, "E-mail inválido.")
    return email


def _candidato_por_email(db, tenant_id: int, email: str) -> RecrutCandidato | None:
    return db.scalar(select(RecrutCandidato).where(RecrutCandidato.tenant_id == tenant_id, RecrutCandidato.email == email))


# ================================================================ RH: resumo e vagas
@rh.get("/resumo")
def resumo(ctx: Ctx):
    t = ctx.tenant_id
    abertas = ctx.db.scalar(select(func.count(RecrutVaga.id)).where(RecrutVaga.tenant_id == t, RecrutVaga.status == "aberta")) or 0
    no_funil = ctx.db.scalar(select(func.count(RecrutCandidatura.id)).join(RecrutVaga).where(
        RecrutVaga.tenant_id == t, RecrutVaga.status == "aberta", RecrutCandidatura.status == "em_processo")) or 0
    encerradas = list(ctx.db.scalars(select(RecrutVaga).where(RecrutVaga.tenant_id == t, RecrutVaga.status == "encerrada",
                                                        RecrutVaga.aberta_em.is_not(None))))
    agora_ = datetime.now(UTC)
    proximas = ctx.db.execute(
        select(RecrutEntrevista, RecrutCandidato.nome, RecrutVaga.titulo).join(RecrutCandidatura, RecrutCandidatura.id == RecrutEntrevista.candidatura_id)
        .join(RecrutCandidato, RecrutCandidato.id == RecrutCandidatura.candidato_id).join(RecrutVaga, RecrutVaga.id == RecrutCandidatura.vaga_id)
        .where(RecrutEntrevista.tenant_id == t, RecrutEntrevista.realizada.is_(False), RecrutEntrevista.data_hora >= agora_ - timedelta(hours=12),
               RecrutEntrevista.data_hora <= agora_ + timedelta(days=7)).order_by(RecrutEntrevista.data_hora)).all()
    nomes = _nomes(ctx, [e.entrevistador_id for e, *_ in proximas])
    return {
        "abertas": abertas, "no_funil": no_funil,
        "tempo_medio_dias": round(sum(dias_aberta(v) for v in encerradas) / len(encerradas), 1) if encerradas else None,
        "entrevistas": [{"id": e.id, "candidatura_id": e.candidatura_id, "data_hora": e.data_hora, "tipo": e.tipo,
                         "candidato": nome, "vaga": titulo, "entrevistador": nomes.get(e.entrevistador_id),
                         "local_ou_link": e.local_ou_link} for e, nome, titulo in proximas],
    }


@rh.get("/opcoes")
def opcoes():
    return {"modalidades": MODALIDADES, "tipos_contrato": TIPOS_CONTRATO, "origens": ORIGENS,
            "status_vaga": ROTULO_STATUS_VAGA, "status_candidatura": ROTULO_STATUS_CAND, "tipos_entrevista": TIPOS_ENTREVISTA}


@rh.get("/vagas", response_model=list[VagaOut])
def listar_vagas(ctx: Ctx, status: str | None = Query(None, pattern="^(rascunho|aberta|pausada|encerrada)$")):
    q = select(RecrutVaga).where(RecrutVaga.tenant_id == ctx.tenant_id)
    if status:
        q = q.where(RecrutVaga.status == status)
    return [_vaga_out(ctx, v) for v in ctx.db.scalars(q.order_by(RecrutVaga.criado_em.desc()))]


def _aplicar_vaga(ctx: Contexto, v: RecrutVaga, d: VagaIn) -> None:
    if d.cargo_id:
        obter(ctx.db, ctx.tenant_id, Cargo, d.cargo_id, "Categoria do profissional")
    if d.gestor_id:
        usuario_do_escritorio(ctx.db, ctx.tenant_id, d.gestor_id, rotulo="Gestor")
    if d.salario_min is not None and d.salario_max is not None and d.salario_max < d.salario_min:
        raise HTTPException(400, "O salário máximo precisa ser maior que o mínimo.")
    for campo in ("titulo", "cargo_id", "departamento", "descricao", "requisitos", "tipo_contrato", "modalidade", "cidade",
                  "salario_min", "salario_max", "exibir_salario", "quantidade", "gestor_id", "publica"):
        val = getattr(d, campo)
        setattr(v, campo, (val.strip() or None if campo not in ("titulo", "descricao") else val.strip())
                if isinstance(val, str) else val)


@rh.post("/vagas", response_model=VagaOut, status_code=201)
def criar_vaga(dados: VagaIn, ctx: Ctx):
    v = RecrutVaga(tenant_id=ctx.tenant_id, criado_por_id=ctx.usuario.id, status="rascunho")
    _aplicar_vaga(ctx, v, dados)
    ctx.db.add(v)
    ctx.db.flush()
    criar_vaga_etapas(ctx.db, v)
    ctx.auditar("criar", "vaga", v.id, f"Vaga {v.titulo}")
    ctx.db.commit()
    return _vaga_out(ctx, v)


@rh.get("/vagas/{vid}", response_model=VagaOut)
def ver_vaga(vid: int, ctx: Ctx):
    return _vaga_out(ctx, obter(ctx.db, ctx.tenant_id, RecrutVaga, vid, "Vaga"))


@rh.put("/vagas/{vid}", response_model=VagaOut)
def alterar_vaga(vid: int, dados: VagaIn, ctx: Ctx):
    v = obter(ctx.db, ctx.tenant_id, RecrutVaga, vid, "Vaga")
    _aplicar_vaga(ctx, v, dados)
    ctx.auditar("alterar", "vaga", v.id, f"Vaga {v.titulo}")
    ctx.db.commit()
    return _vaga_out(ctx, v)


@rh.post("/vagas/{vid}/{acao}", response_model=VagaOut)
def mudar_status(vid: int, acao: str, ctx: Ctx):
    v = obter(ctx.db, ctx.tenant_id, RecrutVaga, vid, "Vaga")
    if acao == "abrir":
        v.status, v.aberta_em, v.encerrada_em = "aberta", v.aberta_em or hoje(), None
    elif acao == "pausar":
        if v.status != "aberta":
            raise HTTPException(409, "Só uma vaga aberta pode ser pausada.")
        v.status = "pausada"
    elif acao == "encerrar":
        v.status, v.encerrada_em = "encerrada", hoje()
    else:
        raise HTTPException(404, "Ação desconhecida.")
    ctx.auditar(acao, "vaga", v.id, f"Vaga {v.titulo}: {ROTULO_STATUS_VAGA[v.status].lower()}")
    ctx.db.commit()
    return _vaga_out(ctx, v)


@rh.delete("/vagas/{vid}", response_model=Mensagem)
def excluir_vaga(vid: int, ctx: Ctx):
    v = obter(ctx.db, ctx.tenant_id, RecrutVaga, vid, "Vaga")
    if ctx.db.scalar(select(RecrutCandidatura.id).where(RecrutCandidatura.vaga_id == v.id).limit(1)):
        raise HTTPException(409, "A vaga já tem candidatos: encerre-a em vez de excluir.")
    ctx.auditar("excluir", "vaga", v.id, f"Vaga {v.titulo}")
    ctx.db.delete(v)
    ctx.db.commit()
    return Mensagem(mensagem="Vaga excluída.")


@rh.put("/vagas/{vid}/etapas", response_model=VagaOut)
def salvar_etapas(vid: int, etapas: list[EtapaIn], ctx: Ctx):
    """Lista completa das etapas, na ordem. RecrutEtapa com candidato não pode sair."""
    v = obter(ctx.db, ctx.tenant_id, RecrutVaga, vid, "Vaga")
    if not etapas:
        raise HTTPException(400, "A vaga precisa de ao menos uma etapa.")
    atuais = {e.id: e for e in _etapas(ctx.db, v.id)}
    manter = {e.id for e in etapas if e.id}
    for eid, e in atuais.items():
        if eid not in manter:
            if ctx.db.scalar(select(RecrutCandidatura.id).where(RecrutCandidatura.etapa_id == eid).limit(1)):
                raise HTTPException(409, f"A etapa “{e.nome}” tem candidatos. Mova-os antes de remover.")
            ctx.db.delete(e)
    for i, d in enumerate(etapas, 1):
        if d.id:
            if d.id not in atuais:
                raise HTTPException(400, "Etapa não pertence a esta vaga.")
            atuais[d.id].nome, atuais[d.id].ordem = d.nome.strip(), i
        else:
            ctx.db.add(RecrutEtapa(tenant_id=ctx.tenant_id, vaga_id=v.id, ordem=i, nome=d.nome.strip()))
    ctx.auditar("alterar", "vaga", v.id, "Etapas do funil: " + " → ".join(d.nome for d in etapas))
    ctx.db.commit()
    return _vaga_out(ctx, v)


@rh.get("/vagas/{vid}/funil")
def funil(vid: int, ctx: Ctx):
    v = obter(ctx.db, ctx.tenant_id, RecrutVaga, vid, "Vaga")
    etapas = _etapas(ctx.db, v.id)
    nomes_etapa = {e.id: e.nome for e in etapas}
    linhas = ctx.db.execute(select(RecrutCandidatura, RecrutCandidato).join(RecrutCandidato).where(RecrutCandidatura.vaga_id == v.id)
                            .order_by(RecrutCandidatura.avaliacao_interna.desc().nulls_last(), RecrutCandidato.nome)).all()
    itens = [_candidatura_resumo(ctx, k, c, nomes_etapa) for k, c in linhas]
    return {"vaga": _vaga_out(ctx, v),
            "colunas": [{"etapa": {"id": e.id, "nome": e.nome, "ordem": e.ordem},
                         "candidaturas": [x for x in itens if x["etapa_id"] == e.id and x["status"] == "em_processo"]}
                        for e in etapas],
            "sem_etapa": [x for x in itens if x["etapa_id"] is None and x["status"] == "em_processo"],
            "fora": [x for x in itens if x["status"] != "em_processo"]}


# ================================================================ candidatos (banco de talentos)
@rh.get("/candidatos", response_model=list[CandidatoOut])
def listar_candidatos(ctx: Ctx, q: str = ""):
    termo = q.strip()
    sel = select(RecrutCandidato).where(RecrutCandidato.tenant_id == ctx.tenant_id)
    if termo:
        like = f"%{termo}%"
        sel = sel.where(or_(RecrutCandidato.nome.ilike(like), RecrutCandidato.email.ilike(like), RecrutCandidato.cidade.ilike(like),
                            RecrutCandidato.oab.ilike(like)))
    return [_candidato_out(ctx, c) for c in ctx.db.scalars(sel.order_by(RecrutCandidato.nome).limit(300))]


@rh.post("/candidatos", response_model=CandidatoOut, status_code=201)
async def criar_candidato(ctx: Ctx, nome: str = Form(...), email: str = Form(...), telefone: str = Form(""),
                          cidade: str = Form(""), linkedin: str = Form(""), oab: str = Form(""),
                          origem: str = Form("indicacao"), observacoes: str = Form(""), vaga_id: int | None = Form(None),
                          curriculo: UploadFile | None = File(None)):
    dados = CandidatoIn(nome=nome, email=email, telefone=telefone or None, cidade=cidade or None, linkedin=linkedin or None,
                        oab=oab or None, origem=origem, observacoes=observacoes or None)
    mail = _email_ok(dados.email)
    if _candidato_por_email(ctx.db, ctx.tenant_id, mail):
        raise HTTPException(409, "Já existe um candidato com este e-mail no banco de talentos.")
    c = RecrutCandidato(tenant_id=ctx.tenant_id, consentimento_lgpd=True, **{**dados.model_dump(), "email": mail})
    ctx.db.add(c)
    ctx.db.flush()
    if curriculo is not None and curriculo.filename:
        await _guardar_cv(c, curriculo)
    if vaga_id:
        v = obter(ctx.db, ctx.tenant_id, RecrutVaga, vaga_id, "Vaga")
        candidatar(ctx.db, v, c, ctx.usuario, f"Cadastrado pelo RH ({ORIGENS.get(c.origem, c.origem)})")
    ctx.auditar("criar", "candidato", c.id, f"Candidato {c.nome}")
    ctx.db.commit()
    return _candidato_out(ctx, c)


@rh.get("/candidatos/{cid}", response_model=CandidatoOut)
def ver_candidato(cid: int, ctx: Ctx):
    return _candidato_out(ctx, obter(ctx.db, ctx.tenant_id, RecrutCandidato, cid, "Candidato"))


@rh.put("/candidatos/{cid}", response_model=CandidatoOut)
def alterar_candidato(cid: int, dados: CandidatoIn, ctx: Ctx):
    c = obter(ctx.db, ctx.tenant_id, RecrutCandidato, cid, "Candidato")
    mail = _email_ok(dados.email)
    outro = _candidato_por_email(ctx.db, ctx.tenant_id, mail)
    if outro and outro.id != c.id:
        raise HTTPException(409, "Já existe outro candidato com este e-mail.")
    for k, v in {**dados.model_dump(), "email": mail}.items():
        setattr(c, k, v.strip() or None if isinstance(v, str) and k not in ("nome", "email", "origem") else v)
    ctx.auditar("alterar", "candidato", c.id, f"Candidato {c.nome}")
    ctx.db.commit()
    return _candidato_out(ctx, c)


@rh.delete("/candidatos/{cid}", response_model=Mensagem)
def excluir_candidato(cid: int, ctx: Ctx):
    """Exclusão a pedido do candidato (LGPD): apaga o cadastro, o currículo e as candidaturas."""
    c = obter(ctx.db, ctx.tenant_id, RecrutCandidato, cid, "Candidato")
    if c.curriculo_path:
        Path(c.curriculo_path).unlink(missing_ok=True)
    ctx.auditar("excluir", "candidato", c.id, f"Candidato {c.nome} excluído (com currículo e candidaturas)")
    ctx.db.delete(c)
    ctx.db.commit()
    return Mensagem(mensagem="Candidato excluído.")


@rh.post("/candidatos/{cid}/curriculo", response_model=CandidatoOut)
async def enviar_curriculo(cid: int, ctx: Ctx, curriculo: UploadFile = File(...)):
    c = obter(ctx.db, ctx.tenant_id, RecrutCandidato, cid, "Candidato")
    await _guardar_cv(c, curriculo)
    ctx.auditar("alterar", "candidato", c.id, "Currículo enviado")
    ctx.db.commit()
    return _candidato_out(ctx, c)


@rh.get("/candidatos/{cid}/curriculo")
def baixar_curriculo(cid: int, ctx: Ctx):
    c = obter(ctx.db, ctx.tenant_id, RecrutCandidato, cid, "Candidato")
    if not c.curriculo_path or not Path(c.curriculo_path).exists():
        raise HTTPException(404, "Candidato sem currículo.")
    return FileResponse(c.curriculo_path, filename=c.curriculo_nome or Path(c.curriculo_path).name)


# ================================================================ candidaturas, entrevistas e histórico
@rh.post("/candidaturas", status_code=201)
def adicionar_a_vaga(dados: CandidaturaIn, ctx: Ctx):
    v = obter(ctx.db, ctx.tenant_id, RecrutVaga, dados.vaga_id, "Vaga")
    c = obter(ctx.db, ctx.tenant_id, RecrutCandidato, dados.candidato_id, "Candidato")
    k = candidatar(ctx.db, v, c, ctx.usuario, "Adicionado do banco de talentos")
    ctx.auditar("criar", "candidatura", k.id, f"{c.nome} → {v.titulo}")
    ctx.db.commit()
    return ver_candidatura(k.id, ctx)


@rh.get("/candidaturas/{kid}")
def ver_candidatura(kid: int, ctx: Ctx):
    k = obter(ctx.db, ctx.tenant_id, RecrutCandidatura, kid, "Candidatura")
    v, c = ctx.db.get(RecrutVaga, k.vaga_id), ctx.db.get(RecrutCandidato, k.candidato_id)
    etapas = _etapas(ctx.db, v.id)
    ents = list(ctx.db.scalars(select(RecrutEntrevista).where(RecrutEntrevista.candidatura_id == k.id).order_by(RecrutEntrevista.data_hora)))
    hist = list(ctx.db.scalars(select(RecrutHistorico).where(RecrutHistorico.candidatura_id == k.id)
                               .order_by(RecrutHistorico.id.desc())))
    nomes = _nomes(ctx, [e.entrevistador_id for e in ents] + [h.quem_id for h in hist] + [k.responsavel_id])
    return {
        **_candidatura_resumo(ctx, k, c, {e.id: e.nome for e in etapas}),
        "vaga": v.titulo, "vaga_status": v.status, "etapas": [{"id": e.id, "nome": e.nome} for e in etapas],
        "observacoes": k.observacoes, "responsavel_id": k.responsavel_id, "responsavel": nomes.get(k.responsavel_id),
        "contratado_em": k.contratado_em, "candidato": _candidato_out(ctx, c),
        "entrevistas": [{"id": e.id, "data_hora": e.data_hora, "tipo": e.tipo, "tipo_rotulo": TIPOS_ENTREVISTA[e.tipo],
                         "entrevistador_id": e.entrevistador_id, "entrevistador": nomes.get(e.entrevistador_id),
                         "local_ou_link": e.local_ou_link, "feedback": e.feedback, "nota": e.nota,
                         "realizada": e.realizada} for e in ents],
        "historico": [{"id": h.id, "quando": h.criado_em, "quem": nomes.get(h.quem_id) or "Portal de vagas",
                       "de_etapa": h.de_etapa, "para_etapa": h.para_etapa, "comentario": h.comentario} for h in hist],
    }


@rh.patch("/candidaturas/{kid}")
def avaliar_candidatura(kid: int, dados: CandidaturaPatch, ctx: Ctx):
    k = obter(ctx.db, ctx.tenant_id, RecrutCandidatura, kid, "Candidatura")
    if dados.responsavel_id:
        usuario_do_escritorio(ctx.db, ctx.tenant_id, dados.responsavel_id, rotulo="Responsável")
    k.avaliacao_interna = dados.avaliacao_interna or None
    k.observacoes = (dados.observacoes or "").strip() or None
    k.responsavel_id = dados.responsavel_id
    ctx.auditar("alterar", "candidatura", k.id, "Avaliação interna salva")
    ctx.db.commit()
    return ver_candidatura(k.id, ctx)


@rh.post("/candidaturas/{kid}/mover")
def mover(kid: int, dados: MoverIn, ctx: Ctx):
    k = obter(ctx.db, ctx.tenant_id, RecrutCandidatura, kid, "Candidatura")
    if k.status != "em_processo":
        raise HTTPException(409, "A candidatura não está mais em processo. Reabra antes de mover.")
    etapa = obter(ctx.db, ctx.tenant_id, RecrutEtapa, dados.etapa_id, "Etapa")
    if etapa.vaga_id != k.vaga_id:
        raise HTTPException(400, "Etapa de outra vaga.")
    de = ctx.db.get(RecrutEtapa, k.etapa_id).nome if k.etapa_id else None
    k.etapa_id = etapa.id
    _historico(ctx.db, k, ctx.usuario, de, etapa.nome, dados.comentario)
    ctx.auditar("mover", "candidatura", k.id, f"{de or '-'} → {etapa.nome}")
    ctx.db.commit()
    if dados.avisar_candidato:
        c, v = ctx.db.get(RecrutCandidato, k.candidato_id), ctx.db.get(RecrutVaga, k.vaga_id)
        esc = nome_escritorio(ctx.db, ctx.tenant_id)
        avisar(ctx.db, ctx.tenant_id, [c.email], f"{esc}: sua candidatura avançou ({v.titulo})",
               f"Olá, {c.nome}.\n\nSua candidatura à vaga {v.titulo} está agora na etapa \"{etapa.nome}\". "
               "Em breve entraremos em contato.")
    return ver_candidatura(k.id, ctx)


@rh.post("/candidaturas/{kid}/situacao")
def mudar_situacao(kid: int, dados: SituacaoIn, ctx: Ctx):
    k = obter(ctx.db, ctx.tenant_id, RecrutCandidatura, kid, "Candidatura")
    if k.status == "aprovado":
        raise HTTPException(409, "Candidato já contratado.")
    k.status = dados.status
    texto = {"em_processo": "Reaberta", "reprovado": "Reprovado", "desistiu": "Desistiu"}[dados.status]
    _historico(ctx.db, k, ctx.usuario, comentario=texto + (f": {dados.motivo}" if dados.motivo else ""))
    ctx.auditar("alterar", "candidatura", k.id, texto)
    ctx.db.commit()
    return ver_candidatura(k.id, ctx)


@rh.post("/candidaturas/{kid}/contratar")
def contratar(kid: int, ctx: Ctx):
    """Fecha a candidatura como contratada (última etapa). O colaborador é cadastrado em RH › Colaboradores, já com os
    dados do candidato (o retorno traz o pré-preenchimento)."""
    k = obter(ctx.db, ctx.tenant_id, RecrutCandidatura, kid, "Candidatura")
    if k.status == "aprovado":
        raise HTTPException(409, "Candidato já contratado.")
    etapas = _etapas(ctx.db, k.vaga_id)
    de = ctx.db.get(RecrutEtapa, k.etapa_id).nome if k.etapa_id else None
    if etapas:
        k.etapa_id = etapas[-1].id
    k.status, k.contratado_em = "aprovado", hoje()
    _historico(ctx.db, k, ctx.usuario, de, etapas[-1].nome if etapas else None, "Contratado")
    c, v = ctx.db.get(RecrutCandidato, k.candidato_id), ctx.db.get(RecrutVaga, k.vaga_id)
    ctx.auditar("contratar", "candidatura", k.id, f"{c.nome} contratado(a) para {v.titulo}")
    ctx.db.commit()
    return {**ver_candidatura(k.id, ctx), "novo_colaborador": {
        "nome": c.nome, "email": c.email, "telefone": c.telefone, "oab": c.oab, "cidade": c.cidade,
        "cargo_id": v.cargo_id, "departamento": v.departamento, "tipo_contrato": v.tipo_contrato, "gestor_id": v.gestor_id,
        "data_admissao": hoje()}}


@rh.post("/candidaturas/{kid}/entrevistas", status_code=201)
def marcar_entrevista(kid: int, dados: EntrevistaIn, ctx: Ctx):
    k = obter(ctx.db, ctx.tenant_id, RecrutCandidatura, kid, "Candidatura")
    if dados.entrevistador_id:
        usuario_do_escritorio(ctx.db, ctx.tenant_id, dados.entrevistador_id, rotulo="Entrevistador")
    quando = dados.data_hora if dados.data_hora.tzinfo else dados.data_hora.replace(tzinfo=BRASILIA)
    e = RecrutEntrevista(tenant_id=ctx.tenant_id, candidatura_id=k.id, data_hora=quando, entrevistador_id=dados.entrevistador_id,
                   tipo=dados.tipo, local_ou_link=(dados.local_ou_link or "").strip() or None)
    ctx.db.add(e)
    local = quando.astimezone(BRASILIA)
    _historico(ctx.db, k, ctx.usuario, comentario=f"Entrevista ({TIPOS_ENTREVISTA[e.tipo]}) marcada para {local:%d/%m/%Y %H:%M}")
    ctx.auditar("criar", "entrevista", k.id, f"Entrevista em {local:%d/%m/%Y %H:%M}")
    ctx.db.commit()
    if dados.avisar_candidato:
        c, v = ctx.db.get(RecrutCandidato, k.candidato_id), ctx.db.get(RecrutVaga, k.vaga_id)
        esc = nome_escritorio(ctx.db, ctx.tenant_id)
        avisar(ctx.db, ctx.tenant_id, [c.email], f"{esc}: entrevista marcada ({v.titulo})",
               f"Olá, {c.nome}.\n\nSua entrevista ({TIPOS_ENTREVISTA[e.tipo]}) está marcada para "
               f"{local:%d/%m/%Y} às {local:%H:%M}." + (f"\n\nLocal / link: {e.local_ou_link}" if e.local_ou_link else ""))
    return ver_candidatura(k.id, ctx)


@rh.put("/entrevistas/{eid}")
def registrar_entrevista(eid: int, dados: EntrevistaPatch, ctx: Ctx):
    e = obter(ctx.db, ctx.tenant_id, RecrutEntrevista, eid, "Entrevista")
    e.feedback, e.nota, e.realizada = (dados.feedback or "").strip() or None, dados.nota or None, dados.realizada
    ctx.auditar("alterar", "entrevista", e.id, "Feedback da entrevista")
    ctx.db.commit()
    return ver_candidatura(e.candidatura_id, ctx)


@rh.delete("/entrevistas/{eid}")
def desmarcar_entrevista(eid: int, ctx: Ctx):
    e = obter(ctx.db, ctx.tenant_id, RecrutEntrevista, eid, "Entrevista")
    kid = e.candidatura_id
    k = ctx.db.get(RecrutCandidatura, kid)
    _historico(ctx.db, k, ctx.usuario, comentario=f"Entrevista de {e.data_hora.astimezone(BRASILIA):%d/%m/%Y %H:%M} desmarcada")
    ctx.db.delete(e)
    ctx.auditar("excluir", "entrevista", eid, "Entrevista desmarcada")
    ctx.db.commit()
    return ver_candidatura(kid, ctx)


@rh.get("/exportar")
def exportar(ctx: Ctx, vaga_id: int | None = None):
    wb = Workbook()
    ws = wb.active
    ws.title = "Candidaturas"
    ws.append(["Vaga", "Candidato", "E-mail", "Telefone", "Cidade", "OAB", "Etapa", "Situação", "Avaliação interna",
               "Origem", "Candidatou-se em"])
    q = (select(RecrutCandidatura, RecrutCandidato, RecrutVaga).join(RecrutCandidato, RecrutCandidato.id == RecrutCandidatura.candidato_id)
         .join(RecrutVaga, RecrutVaga.id == RecrutCandidatura.vaga_id).where(RecrutCandidatura.tenant_id == ctx.tenant_id))
    if vaga_id:
        q = q.where(RecrutCandidatura.vaga_id == vaga_id)
    etapas = dict(ctx.db.execute(select(RecrutEtapa.id, RecrutEtapa.nome).where(RecrutEtapa.tenant_id == ctx.tenant_id)).all())
    for k, c, v in ctx.db.execute(q.order_by(RecrutVaga.titulo, RecrutCandidato.nome)):
        ws.append([v.titulo, c.nome, c.email, c.telefone, c.cidade, c.oab, etapas.get(k.etapa_id or 0),
                   ROTULO_STATUS_CAND[k.status], k.avaliacao_interna, ORIGENS.get(c.origem, c.origem),
                   k.criado_em.astimezone(BRASILIA).replace(tzinfo=None)])
    buf = io.BytesIO()
    wb.save(buf)
    return arquivo(buf.getvalue(), "candidaturas.xlsx")


# ================================================================ portal público de vagas
def token_portal(tenant_id: int) -> str:
    payload = {"typ": "vagas", "t": tenant_id}
    if (esc := tenancy.atual()) is not None:
        payload["cli"] = esc.slug  # o middleware escolhe o banco do escritório por aqui
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def tenant_do_token(token: str) -> int:
    try:
        p = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(404, "Link de vagas inválido.") from None
    if p.get("typ") != "vagas" or not isinstance(p.get("t"), int):
        raise HTTPException(404, "Link de vagas inválido.")
    return p["t"]


@rh.get("/portal")
def link_do_portal(ctx: Ctx):
    """O token do portal público (o link é /vagas?token=...). Ele não expira; serve para divulgar as vagas abertas."""
    return {"token": token_portal(ctx.tenant_id)}


def _vaga_publica(v: RecrutVaga, cargo: str | None) -> dict:
    return {"id": v.id, "titulo": v.titulo, "cargo": cargo, "departamento": v.departamento, "descricao": v.descricao,
            "requisitos": v.requisitos, "tipo_contrato": TIPOS_CONTRATO.get(v.tipo_contrato, v.tipo_contrato),
            "modalidade": MODALIDADES.get(v.modalidade, v.modalidade), "cidade": v.cidade,
            "salario_min": v.salario_min if v.exibir_salario else None,
            "salario_max": v.salario_max if v.exibir_salario else None, "aberta_em": v.aberta_em}


def _vagas_abertas(db, tenant_id: int):
    return db.execute(select(RecrutVaga, Cargo.nome).outerjoin(Cargo, Cargo.id == RecrutVaga.cargo_id).where(
        RecrutVaga.tenant_id == tenant_id, RecrutVaga.status == "aberta", RecrutVaga.publica.is_(True)).order_by(RecrutVaga.aberta_em.desc())).all()


@publico.get("")
def portal(db: DB, token: str):
    t = tenant_do_token(token)
    return {"escritorio": nome_escritorio(db, t), "vagas": [_vaga_publica(v, c) for v, c in _vagas_abertas(db, t)]}


@publico.get("/{vid}")
def vaga_publica(vid: int, db: DB, token: str):
    t = tenant_do_token(token)
    linha = next(((v, c) for v, c in _vagas_abertas(db, t) if v.id == vid), None)
    if not linha:
        raise HTTPException(404, "Esta vaga não está mais aberta.")
    return {"escritorio": nome_escritorio(db, t), "vaga": _vaga_publica(*linha)}


@publico.post("/{vid}/candidatar", status_code=201)
async def candidatar_publico(vid: int, db: DB, token: str, nome: str = Form(..., max_length=160),
                             email: str = Form(..., max_length=200), telefone: str = Form("", max_length=40),
                             cidade: str = Form("", max_length=100), linkedin: str = Form("", max_length=300),
                             oab: str = Form("", max_length=30), consentimento: bool = Form(False),
                             website: str = Form(""), curriculo: UploadFile = File(...)):
    t = tenant_do_token(token)
    v = db.get(RecrutVaga, vid)
    if not v or v.tenant_id != t or v.status != "aberta" or not v.publica:
        raise HTTPException(404, "Esta vaga não está mais aberta.")
    if website:  # campo escondido: só robô preenche
        return Mensagem(mensagem="Candidatura recebida.")
    if not consentimento:
        raise HTTPException(400, "É preciso aceitar o uso dos seus dados para o processo seletivo (LGPD).")
    if not nome.strip():
        raise HTTPException(400, "Informe o seu nome.")
    if Path(curriculo.filename or "").suffix.lower() != ".pdf":
        raise HTTPException(400, "Envie o currículo em PDF.")
    mail = _email_ok(email)
    cand = _candidato_por_email(db, t, mail)
    if cand is None:
        cand = RecrutCandidato(tenant_id=t, email=mail, origem="portal")
        db.add(cand)
    elif db.scalar(select(RecrutCandidatura.id).where(RecrutCandidatura.vaga_id == v.id, RecrutCandidatura.candidato_id == cand.id)):
        raise HTTPException(409, "Você já se candidatou a esta vaga. Obrigado!")
    cand.nome, cand.consentimento_lgpd = nome.strip()[:160], True
    for campo, valor in (("telefone", telefone), ("cidade", cidade), ("linkedin", linkedin), ("oab", oab)):
        if valor.strip():
            setattr(cand, campo, valor.strip())
    db.flush()
    await _guardar_cv(cand, curriculo)
    candidatar(db, v, cand, None, "Candidatura pelo portal de vagas")
    db.commit()
    esc = nome_escritorio(db, t)
    avisar(db, t, [cand.email], f"{esc}: recebemos a sua candidatura ({v.titulo})",
           f"Olá, {cand.nome}.\n\nObrigado pelo interesse! Sua candidatura à vaga {v.titulo} foi registrada e será "
           "analisada pela nossa equipe.")
    if v.gestor_id and (g := db.get(Usuario, v.gestor_id)):
        avisar(db, t, [g.email], f"Nova candidatura: {v.titulo}", f"{cand.nome} se candidatou pelo portal de vagas.")
    return Mensagem(mensagem="Candidatura recebida.")


def vagas_abertas(db, tenant_id: int) -> int:
    return db.scalar(select(func.count(RecrutVaga.id)).where(RecrutVaga.tenant_id == tenant_id, RecrutVaga.status == "aberta")) or 0
