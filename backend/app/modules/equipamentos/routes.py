"""Rotas dos equipamentos.

- `/equipamentos/...`: a gestão (permissão `equipamentos` ver/editar/excluir, aplicada pelo mapa de rotas).
- `/rh/eu/equipamentos/...`: o próprio usuário logado (portal Meu RH): os itens dele e o termo para aceitar.
- `/public/termo-equipamento/...`: o link do e-mail, sem login. O token (JWT) leva o termo e o escritório.
"""

import html
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import aliased, object_session

from app.core import audit, ordem
from app.core.db import agora
from app.core.deps import DB, Ctx, ip_cliente
from app.core.models import ConfigNotificacao, Usuario
from app.core.schemas import Mensagem, Schema
from app.modules.equipamentos import importar as imp
from app.modules.equipamentos import service
from app.modules.equipamentos import termo as svc_termo
from app.modules.equipamentos.models import CATALOGOS, EqpCatalogo, EqpEnvio, EqpFoto, EqpTermo, Equipamento

router = APIRouter(tags=["RH · equipamentos"])
api = APIRouter(prefix="/equipamentos", tags=["RH · equipamentos"])
eu = APIRouter(prefix="/rh/eu/equipamentos", tags=["RH · equipamentos"])
publico = APIRouter(prefix="/public/termo-equipamento", tags=["público"])


def _regra(e: service.RegraNegocio) -> HTTPException:
    return HTTPException(400, str(e))


# ================================================================ schemas
class CatalogoOut(Schema):
    id: int
    catalogo: str
    nome: str
    ativo: bool
    em_uso: int = 0


class CatalogoIn(BaseModel):
    catalogo: str = Field(pattern="^(tipo|categoria|marca|status)$")
    nome: str = Field(min_length=1, max_length=100)


class CatalogoEditIn(BaseModel):
    nome: str = Field(min_length=1, max_length=100)
    ativo: bool = True


class FotoOut(Schema):
    id: int
    legenda: str | None
    ordem: int


class EquipamentoIn(BaseModel):
    numero_item: str | None = Field(None, max_length=50)
    nome: str = Field(min_length=1, max_length=200)
    tipo_id: int | None = None
    categoria_id: int | None = None
    marca_id: int | None = None
    status_id: int | None = None
    modelo: str | None = Field(None, max_length=100)
    numero_serie: str | None = Field(None, max_length=50)
    hostname: str | None = Field(None, max_length=100)
    data_compra: date | None = None
    loja_compra: str | None = Field(None, max_length=100)
    valor_pago: Decimal | None = Field(None, ge=0, max_digits=12, decimal_places=2)
    pago_por: str | None = Field(None, pattern="^(escritorio|socio|reembolso|colaborador)$")
    usuario_id: int | None = None
    posse: str | None = Field(None, max_length=120)
    telefone: str | None = Field(None, max_length=20)
    anydesk: str | None = Field(None, max_length=50)
    observacao: str | None = None
    sistema_operacional: str | None = Field(None, max_length=150)
    processador: str | None = Field(None, max_length=150)
    memoria_ram: str | None = Field(None, max_length=100)
    espaco_disco: str | None = Field(None, max_length=100)
    tela: str | None = Field(None, max_length=150)
    garantia_ate: date | None = None
    ficha_tecnica: str | None = None
    softwares_instalados: str | None = None

    @field_validator("*", mode="before")
    @classmethod
    def _vazio(cls, v):
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v


class EquipamentoOut(Schema):
    id: int
    numero_item: str | None
    nome: str
    tipo_id: int | None
    categoria_id: int | None
    marca_id: int | None
    status_id: int | None
    modelo: str | None
    numero_serie: str | None
    hostname: str | None
    data_compra: date | None
    loja_compra: str | None
    valor_pago: Decimal | None
    pago_por: str | None
    usuario_id: int | None
    posse: str | None
    telefone: str | None
    anydesk: str | None
    observacao: str | None
    sistema_operacional: str | None
    processador: str | None
    memoria_ram: str | None
    espaco_disco: str | None
    tela: str | None
    garantia_ate: date | None
    ficha_tecnica: str | None
    softwares_instalados: str | None
    ultima_leitura: datetime | None
    criado_em: datetime
    atualizado_em: datetime
    tipo_nome: str | None = None
    categoria_nome: str | None = None
    marca_nome: str | None = None
    status_nome: str | None = None
    usuario_nome: str | None = None
    usuario_ativo: bool | None = None
    garantia: str | None = None  # vencida | vencendo | ok
    fotos: list[FotoOut] = []


class ListaEquipamentos(BaseModel):
    itens: list[EquipamentoOut]
    total: int
    pagina: int
    por_pagina: int
    totais: dict[str, Any]


class TermoOut(Schema):
    id: int
    usuario_id: int
    status: str
    assinatura_itens: str
    criado_em: datetime
    enviado_em: datetime | None
    enviado_para: str | None
    respondido_em: datetime | None
    aceito_nome: str | None
    aceito_ip: str | None
    aceito_via: str | None
    observacao: str | None
    qtd_itens: int = 0
    total: Decimal = Decimal("0")
    criado_por_nome: str | None = None


class TermoDetalhe(TermoOut):
    itens: list[dict[str, Any]]
    texto: str
    pessoa_nome: str
    email_para: list[str] = []
    email_assunto: str = ""
    email_corpo: str = ""
    link: str | None = None


class EnvioOut(Schema):
    id: int
    termo_id: int | None
    tipo: str
    para: str
    assunto: str
    sucesso: bool
    erro: str | None
    enviado_em: datetime
    enviado_por_nome: str | None = None


class EnviarIn(BaseModel):
    para: list[str] = Field(min_length=1)
    assunto: str | None = Field(None, max_length=255)
    recado: str | None = Field(None, max_length=4000)


class ConfigIn(BaseModel):
    texto_termo: str | None = None
    emails_financeiro: list[str] = []


# ================================================================ apoio
def _nome_usuario(ctx_db, uid: int | None) -> str | None:
    if not uid:
        return None
    u = ctx_db.get(Usuario, uid)
    return u.nome if u else None


def _eq_out(e: Equipamento, pessoas: dict[int, Usuario] | None = None) -> EquipamentoOut:
    dono = (pessoas or {}).get(e.usuario_id) if pessoas is not None else None
    if dono is None and e.usuario_id and pessoas is None:
        dono = object_session(e).get(Usuario, e.usuario_id)
    return EquipamentoOut.model_validate(e).model_copy(update={
        "tipo_nome": e.tipo.nome if e.tipo else None, "categoria_nome": e.categoria.nome if e.categoria else None,
        "marca_nome": e.marca.nome if e.marca else None, "status_nome": e.status.nome if e.status else None,
        "usuario_nome": dono.nome if dono else None, "usuario_ativo": dono.ativo if dono else None,
        "garantia": service.situacao_garantia(e.garantia_ate),
        "fotos": [FotoOut.model_validate(f) for f in e.fotos],
    })


def _eq(ctx, eid: int) -> Equipamento:
    e = ctx.db.get(Equipamento, eid)
    if e is None or e.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Equipamento não encontrado.")
    return e


def _pessoa(ctx, uid: int) -> Usuario:
    u = service.pessoa(ctx.db, ctx.tenant_id, uid)
    if u is None:
        raise HTTPException(404, "Pessoa não encontrada.")
    return u


def _termo(ctx, tid: int) -> EqpTermo:
    t = ctx.db.get(EqpTermo, tid)
    if t is None or t.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Termo não encontrado.")
    return t


def _termo_out(db, t: EqpTermo) -> TermoOut:
    return TermoOut.model_validate(t).model_copy(update={
        "qtd_itens": len(t.itens or []), "total": svc_termo.total(t.itens or []),
        "criado_por_nome": _nome_usuario(db, t.criado_por_id)})


def _envio_out(db, e: EqpEnvio) -> EnvioOut:
    return EnvioOut.model_validate(e).model_copy(update={"enviado_por_nome": _nome_usuario(db, e.enviado_por_id)})


def _validar(ctx, dados: EquipamentoIn, eid: int | None = None) -> None:
    for campo, cat in (("tipo_id", "tipo"), ("categoria_id", "categoria"), ("marca_id", "marca"), ("status_id", "status")):
        cid = getattr(dados, campo)
        if cid is not None:
            c = ctx.db.get(EqpCatalogo, cid)
            if c is None or c.tenant_id != ctx.tenant_id or c.catalogo != cat:
                raise HTTPException(400, f"{service.ROTULO_CATALOGO[cat]} inválido.")
    if dados.usuario_id is not None:
        _pessoa(ctx, dados.usuario_id)
    if service.numero_repetido(ctx.db, ctx.tenant_id, dados.numero_item, eid):
        raise HTTPException(409, f"Já existe um item com o número {dados.numero_item}.")


def _foto_resposta(f: EqpFoto) -> FileResponse:
    if not Path(f.caminho).exists():
        raise HTTPException(404, "A foto não está mais no servidor.")
    return FileResponse(f.caminho, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


def _pdf(db, t: EqpTermo) -> Response:
    pessoa = db.get(Usuario, t.usuario_id)
    nome = f"Termo de uso de equipamentos - {pessoa.nome if pessoa else t.id}.pdf"
    return Response(svc_termo.gerar_pdf(db, t), media_type="application/pdf",
                    headers={"Content-Disposition": f"inline; filename*=UTF-8''{quote(nome)}"})


def _enviar_email(db, tenant_id: int, para: list[str], assunto: str, corpo_html: str,
                  anexos: list[tuple[str, bytes, str]] | None = None) -> tuple[bool, str | None]:
    """(deu certo, erro). Falha de envio volta para a tela, não derruba."""
    from app.core import email as mail

    try:
        mail.enviar(para, assunto, svc_termo.texto_simples(corpo_html), html=corpo_html, anexos=anexos,
                    config=db.get(ConfigNotificacao, tenant_id))
        return True, None
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:1000]


# ================================================================ opções e catálogos
@api.get("/opcoes")
def opcoes(ctx: Ctx):
    service.garantir_catalogos(ctx.db, ctx.tenant_id)
    ctx.db.commit()
    cats: dict[str, list[dict[str, Any]]] = {c: [] for c in CATALOGOS}
    for c in ctx.db.scalars(select(EqpCatalogo).where(EqpCatalogo.tenant_id == ctx.tenant_id)
                            .order_by(func.lower(EqpCatalogo.nome))):
        cats[c.catalogo].append({"id": c.id, "nome": c.nome, "ativo": c.ativo})
    pessoas = [{"id": u.id, "nome": u.nome, "ativo": u.ativo, "email": u.email,
                "cargo": u.cargo.nome if u.cargo else None}
               for u in ctx.db.scalars(select(Usuario).where(Usuario.tenant_id == ctx.tenant_id, Usuario.equipe_mayacorp.is_(False))
                                       .order_by(Usuario.ativo.desc(), func.lower(Usuario.nome)))]
    return {"catalogos": cats, "pessoas": pessoas,
            "pago_por": [{"value": k, "label": v} for k, v in service.ROTULO_PAGO_POR.items()],
            "proximo_numero": service.proximo_numero(ctx.db, ctx.tenant_id)}


@api.get("/catalogos", response_model=list[CatalogoOut])
def listar_catalogos(ctx: Ctx):
    service.garantir_catalogos(ctx.db, ctx.tenant_id)
    ctx.db.commit()
    itens = ctx.db.scalars(select(EqpCatalogo).where(EqpCatalogo.tenant_id == ctx.tenant_id)
                           .order_by(EqpCatalogo.catalogo, func.lower(EqpCatalogo.nome)))
    return [CatalogoOut.model_validate(c).model_copy(update={"em_uso": service.catalogo_em_uso(ctx.db, c)}) for c in itens]


@api.post("/catalogos", response_model=CatalogoOut, status_code=201)
def criar_catalogo(dados: CatalogoIn, ctx: Ctx):
    if service.catalogo_por_nome(ctx.db, ctx.tenant_id, dados.catalogo, dados.nome, criar=False):
        raise HTTPException(409, f"“{dados.nome.strip()}” já está na lista.")
    c = service.catalogo_por_nome(ctx.db, ctx.tenant_id, dados.catalogo, dados.nome)
    ctx.auditar("equipamentos.catalogo.criar", "eqp_catalogo", c.id, descricao=f"{dados.catalogo}: {c.nome}")
    ctx.db.commit()
    return CatalogoOut.model_validate(c)


def _catalogo(ctx, cid: int) -> EqpCatalogo:
    c = ctx.db.get(EqpCatalogo, cid)
    if c is None or c.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Item da lista não encontrado.")
    return c


@api.put("/catalogos/{cid}", response_model=CatalogoOut)
def editar_catalogo(cid: int, dados: CatalogoEditIn, ctx: Ctx):
    c = _catalogo(ctx, cid)
    outro = service.catalogo_por_nome(ctx.db, ctx.tenant_id, c.catalogo, dados.nome, criar=False)
    if outro is not None and outro.id != c.id:
        raise HTTPException(409, f"“{dados.nome.strip()}” já está na lista.")
    antes = {"nome": c.nome, "ativo": c.ativo}
    c.nome, c.ativo = dados.nome.strip(), dados.ativo
    ctx.auditar("equipamentos.catalogo.editar", "eqp_catalogo", c.id, antes=antes, depois={"nome": c.nome, "ativo": c.ativo})
    ctx.db.commit()
    return CatalogoOut.model_validate(c).model_copy(update={"em_uso": service.catalogo_em_uso(ctx.db, c)})


@api.delete("/catalogos/{cid}", response_model=Mensagem)
def excluir_catalogo(cid: int, ctx: Ctx):
    """Item em uso só é desativado (some das listas de escolha, os equipamentos continuam com ele)."""
    c = _catalogo(ctx, cid)
    if service.catalogo_em_uso(ctx.db, c):
        c.ativo = False
        msg = f"“{c.nome}” está em uso: foi desativado."
    else:
        ctx.db.delete(c)
        msg = f"“{c.nome}” excluído."
    ctx.auditar("equipamentos.catalogo.excluir", "eqp_catalogo", cid, descricao=msg)
    ctx.db.commit()
    return Mensagem(mensagem=msg)


# ================================================================ configuração (texto do termo, financeiro)
def _config_out(ctx) -> dict[str, Any]:
    cfg = service.config(ctx.db, ctx.tenant_id)
    return {"texto_termo": (cfg.texto_termo or "").strip() or svc_termo.TEXTO_PADRAO,
            "personalizado": bool((cfg.texto_termo or "").strip()), "texto_padrao": svc_termo.TEXTO_PADRAO,
            "emails_financeiro": cfg.emails_financeiro or [],
            "marcadores": [{"chave": "{" + k + "}", "descricao": v} for k, v in svc_termo.MARCADORES.items()]}


@api.get("/config")
def ler_config(ctx: Ctx):
    r = _config_out(ctx)
    ctx.db.commit()
    return r


@api.put("/config")
def salvar_config(dados: ConfigIn, ctx: Ctx):
    cfg = service.config(ctx.db, ctx.tenant_id)
    texto = (dados.texto_termo or "").strip()
    if dados.texto_termo is not None and not texto:
        raise HTTPException(400, "O texto do termo não pode ficar vazio.")
    cfg.texto_termo = None if not texto or texto == svc_termo.TEXTO_PADRAO.strip() else texto
    cfg.emails_financeiro = svc_termo.emails(dados.emails_financeiro)
    ctx.auditar("equipamentos.config", "eqp_config", ctx.tenant_id, descricao="Texto do termo e e-mails do financeiro")
    ctx.db.commit()
    return _config_out(ctx)


# ================================================================ importar planilha
@api.post("/importar")
async def importar_planilha(ctx: Ctx, arquivo: UploadFile = File(...), gravar: bool = Form(False)):
    """Sem `gravar`: só a prévia (nada é gravado). Com `gravar`: grava tudo numa transação."""
    if not (arquivo.filename or "").lower().endswith((".xlsx", ".xlsm")):
        raise HTTPException(400, "Envie a planilha em .xlsx.")
    conteudo = await arquivo.read()
    try:
        r = imp.processar(ctx.db, ctx.tenant_id, conteudo, gravar=gravar)
    except service.RegraNegocio as e:
        ctx.db.rollback()
        raise _regra(e) from e
    if gravar:
        ctx.auditar("equipamentos.importar", "eqp_equipamento", None,
                    descricao=f"Planilha {arquivo.filename}: {r['gravados']} item(ns), {r['vinculados']} com alguém da equipe")
        ctx.db.commit()
    else:
        ctx.db.rollback()
    return r


# ================================================================ por pessoa
@api.get("/pessoas")
def pessoas(ctx: Ctx):
    """Quem tem o quê: cada pessoa ativa (e as inativas que ainda estão com algum item), com a situação do termo."""
    todos = list(ctx.db.scalars(select(Equipamento).where(Equipamento.tenant_id == ctx.tenant_id)))
    por_pessoa: dict[int, list[Equipamento]] = {}
    for e in todos:
        if e.usuario_id:
            por_pessoa.setdefault(e.usuario_id, []).append(e)
    ultimos: dict[int, EqpTermo] = {}
    for t in ctx.db.scalars(select(EqpTermo).where(EqpTermo.tenant_id == ctx.tenant_id, EqpTermo.status != "rascunho")
                            .order_by(EqpTermo.id)):
        ultimos[t.usuario_id] = t
    linhas = []
    for u in ctx.db.scalars(select(Usuario).where(Usuario.tenant_id == ctx.tenant_id, Usuario.equipe_mayacorp.is_(False))
                            .order_by(func.lower(Usuario.nome))):
        itens = por_pessoa.get(u.id, [])
        if not u.ativo and not itens:
            continue
        codigo, texto, termo = svc_termo.situacao(ctx.db, ctx.tenant_id, u.id, itens, ultimos.get(u.id))
        linhas.append({"usuario_id": u.id, "nome": u.nome, "email": u.email, "ativo": u.ativo,
                       "cargo": u.cargo.nome if u.cargo else None, "qtd": len(itens),
                       "total": sum((e.valor_pago or Decimal(0) for e in itens), Decimal(0)),
                       "sem_foto": sum(1 for e in itens if not e.fotos), "situacao": codigo, "situacao_texto": texto,
                       "termo_id": termo.id if termo else None})
    return {"linhas": linhas, "sem_dono": sum(1 for e in todos if not e.usuario_id)}


def _painel(ctx, u: Usuario) -> dict[str, Any]:
    itens = service.itens_da_pessoa(ctx.db, ctx.tenant_id, u.id)
    codigo, texto, termo = svc_termo.situacao(ctx.db, ctx.tenant_id, u.id, itens)
    termos = ctx.db.scalars(select(EqpTermo).where(EqpTermo.tenant_id == ctx.tenant_id, EqpTermo.usuario_id == u.id,
                                                   EqpTermo.status != "rascunho").order_by(EqpTermo.id.desc()).limit(10))
    rascunho = ctx.db.scalar(select(EqpTermo).where(EqpTermo.tenant_id == ctx.tenant_id, EqpTermo.usuario_id == u.id,
                                                    EqpTermo.status == "rascunho").limit(1))
    envios = ctx.db.scalars(select(EqpEnvio).where(EqpEnvio.tenant_id == ctx.tenant_id, EqpEnvio.usuario_id == u.id)
                            .order_by(EqpEnvio.id.desc()).limit(15))
    pessoas_ = {u.id: u}
    return {
        "pessoa": {"id": u.id, "nome": u.nome, "email": u.email, "ativo": u.ativo, "cargo": u.cargo.nome if u.cargo else None,
                   "acesso_sistema": u.acesso_sistema},
        "itens": [_eq_out(e, pessoas_) for e in itens],
        "total": sum((e.valor_pago or Decimal(0) for e in itens), Decimal(0)),
        "sem_foto": sum(1 for e in itens if not e.fotos),
        "situacao": codigo, "situacao_texto": texto, "termo": _termo_out(ctx.db, termo) if termo else None,
        "rascunho": _termo_out(ctx.db, rascunho) if rascunho else None,
        "termos": [_termo_out(ctx.db, t) for t in termos],
        "envios": [_envio_out(ctx.db, e) for e in envios],
    }


@api.get("/pessoas/{uid:int}")
def pessoa(uid: int, ctx: Ctx):
    return _painel(ctx, _pessoa(ctx, uid))


@api.post("/pessoas/{uid:int}/completar")
def completar_pessoa(uid: int, ctx: Ctx):
    _pessoa(ctx, uid)
    feitos = []
    for e in service.itens_da_pessoa(ctx.db, ctx.tenant_id, uid):
        if feito := service.completar(e):
            feitos.append({"id": e.id, "nome": e.nome, "numero_item": e.numero_item, "feito": feito})
    if feitos:
        ctx.auditar("equipamentos.completar", "usuario", uid, descricao=f"{len(feitos)} item(ns) completado(s)")
    ctx.db.commit()
    return {"itens": feitos}


# ---------------------------------------------------------------- termo
def _detalhe(ctx, t: EqpTermo) -> TermoDetalhe:
    u = ctx.db.get(Usuario, t.usuario_id)
    link = svc_termo.link_do_aceite(t)
    assunto, corpo = svc_termo.email_do_termo(t, u, link)
    return TermoDetalhe(**_termo_out(ctx.db, t).model_dump(), itens=t.itens or [], texto=t.texto, pessoa_nome=u.nome,
                        email_para=[u.email] if u.email and "@" in u.email else [], email_assunto=assunto,
                        email_corpo=corpo, link=link if t.status != "rascunho" else None)


@api.post("/pessoas/{uid:int}/termo", response_model=TermoDetalhe, status_code=201)
def gerar_termo(uid: int, ctx: Ctx):
    u = _pessoa(ctx, uid)
    t = svc_termo.criar_termo(ctx.db, ctx.tenant_id, u, ctx.usuario.id)
    if t is None:
        raise HTTPException(400, f"{u.nome} não tem equipamento cadastrado: não há o que colocar no termo.")
    ctx.auditar("equipamentos.termo.gerar", "eqp_termo", t.id, descricao=f"Termo de {u.nome} ({len(t.itens)} item(ns))")
    ctx.db.commit()
    return _detalhe(ctx, t)


@api.get("/termos/{tid:int}", response_model=TermoDetalhe)
def ler_termo(tid: int, ctx: Ctx):
    return _detalhe(ctx, _termo(ctx, tid))


@api.get("/termos/{tid:int}/pdf")
def pdf_termo(tid: int, ctx: Ctx):
    return _pdf(ctx.db, _termo(ctx, tid))


@api.post("/termos/{tid:int}/descartar", response_model=Mensagem)
def descartar_termo(tid: int, ctx: Ctx):
    t = _termo(ctx, tid)
    if t.status != "rascunho":
        raise HTTPException(400, "Só o rascunho (ainda não enviado) pode ser descartado.")
    ctx.db.delete(t)
    ctx.auditar("equipamentos.termo.descartar", "eqp_termo", tid)
    ctx.db.commit()
    return Mensagem(mensagem="Rascunho descartado.")


@api.post("/termos/{tid:int}/enviar", response_model=TermoDetalhe)
def enviar_termo(tid: int, dados: EnviarIn, ctx: Ctx):
    """Manda o termo por e-mail (PDF em anexo + link de aceite). Reenviar um termo que aguarda o aceite vale como
    lembrete; termo aceito ou com a lista contestada não é reenviado (gere outro)."""
    t = _termo(ctx, tid)
    if t.status not in ("rascunho", "enviado"):
        raise HTTPException(400, "Este termo já foi respondido. Gere um termo novo para enviar de novo.")
    destinos = svc_termo.emails(dados.para)
    if not destinos:
        raise HTTPException(400, "Informe o e-mail de quem vai receber o termo.")
    u = ctx.db.get(Usuario, t.usuario_id)
    assunto, corpo = svc_termo.email_do_termo(t, u, svc_termo.link_do_aceite(t))
    assunto = (dados.assunto or assunto).strip()[:255]
    corpo = svc_termo.com_recado(corpo, dados.recado)
    t_pdf = svc_termo.gerar_pdf(ctx.db, t)
    ok, erro = _enviar_email(ctx.db, ctx.tenant_id, destinos, assunto, corpo,
                             [(f"Termo de uso de equipamentos - {u.nome}.pdf", t_pdf, "application/pdf")])
    ctx.db.add(EqpEnvio(tenant_id=ctx.tenant_id, usuario_id=u.id, termo_id=t.id, tipo="termo", para="; ".join(destinos)[:500],
                        assunto=assunto, sucesso=ok, erro=erro, enviado_por_id=ctx.usuario.id))
    if ok:
        t.status, t.enviado_em, t.enviado_para = "enviado", agora(), "; ".join(destinos)[:255]
        ctx.auditar("equipamentos.termo.enviar", "eqp_termo", t.id, descricao=f"Para {', '.join(destinos)}")
    ctx.db.commit()
    if not ok:
        raise HTTPException(400, f"O e-mail não saiu: {erro}")
    return _detalhe(ctx, t)


# ---------------------------------------------------------------- aviso ao financeiro
@api.get("/pessoas/{uid:int}/aviso-financeiro")
def previa_financeiro(uid: int, ctx: Ctx):
    u = _pessoa(ctx, uid)
    itens = service.itens_da_pessoa(ctx.db, ctx.tenant_id, uid)
    assunto, corpo = svc_termo.email_ao_financeiro(u, itens, ctx.usuario.nome)
    para = service.config(ctx.db, ctx.tenant_id).emails_financeiro or []
    ctx.db.commit()
    return {"para": para, "assunto": assunto, "corpo": corpo, "qtd": len(itens)}


@api.post("/pessoas/{uid:int}/aviso-financeiro", response_model=EnvioOut)
def avisar_financeiro(uid: int, dados: EnviarIn, ctx: Ctx):
    u = _pessoa(ctx, uid)
    destinos = svc_termo.emails(dados.para)
    if not destinos:
        raise HTTPException(400, "Informe o e-mail do financeiro.")
    itens = service.itens_da_pessoa(ctx.db, ctx.tenant_id, uid)
    assunto, corpo = svc_termo.email_ao_financeiro(u, itens, ctx.usuario.nome)
    assunto = (dados.assunto or assunto).strip()[:255]
    ok, erro = _enviar_email(ctx.db, ctx.tenant_id, destinos, assunto, svc_termo.com_recado(corpo, dados.recado))
    envio = EqpEnvio(tenant_id=ctx.tenant_id, usuario_id=u.id, tipo="financeiro", para="; ".join(destinos)[:500],
                     assunto=assunto, sucesso=ok, erro=erro, enviado_por_id=ctx.usuario.id)
    ctx.db.add(envio)
    if ok:
        ctx.auditar("equipamentos.aviso_financeiro", "usuario", u.id, descricao=f"Para {', '.join(destinos)}")
    ctx.db.commit()
    if not ok:
        raise HTTPException(400, f"O e-mail não saiu: {erro}")
    return _envio_out(ctx.db, envio)


# ================================================================ fotos
@api.get("/fotos/{fid:int}")
def ver_foto(fid: int, ctx: Ctx):
    f = ctx.db.get(EqpFoto, fid)
    if f is None or f.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Foto não encontrada.")
    return _foto_resposta(f)


class FotoEditIn(BaseModel):
    legenda: str | None = Field(None, max_length=150)


@api.put("/fotos/{fid:int}", response_model=FotoOut)
def editar_foto(fid: int, dados: FotoEditIn, ctx: Ctx):
    f = ctx.db.get(EqpFoto, fid)
    if f is None or f.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Foto não encontrada.")
    f.legenda = (dados.legenda or "").strip() or None
    ctx.db.commit()
    return FotoOut.model_validate(f)


@api.delete("/fotos/{fid:int}", response_model=Mensagem)
def excluir_foto(fid: int, ctx: Ctx):
    f = ctx.db.get(EqpFoto, fid)
    if f is None or f.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Foto não encontrada.")
    caminho, eid = f.caminho, f.equipamento_id
    ctx.db.delete(f)
    ctx.auditar("equipamentos.foto.excluir", "eqp_equipamento", eid, descricao=f"Foto {fid}")
    ctx.db.commit()
    service.apagar_arquivo(caminho)
    return Mensagem(mensagem="Foto excluída.")


# ================================================================ equipamentos
def _filtrar(ctx, q, tipo_id, categoria_id, marca_id, status_id, usuario_id, sem_dono, garantia):
    dono = aliased(Usuario)
    stmt = select(Equipamento).outerjoin(dono, dono.id == Equipamento.usuario_id).where(Equipamento.tenant_id == ctx.tenant_id)
    if q:
        termo = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(*[func.lower(c).like(termo) for c in (
            Equipamento.numero_item, Equipamento.nome, Equipamento.modelo, Equipamento.numero_serie, Equipamento.hostname,
            Equipamento.posse, dono.nome)]))
    for col, val in ((Equipamento.tipo_id, tipo_id), (Equipamento.categoria_id, categoria_id),
                     (Equipamento.marca_id, marca_id), (Equipamento.status_id, status_id),
                     (Equipamento.usuario_id, usuario_id)):
        if val:
            stmt = stmt.where(col == val)
    if sem_dono:
        stmt = stmt.where(Equipamento.usuario_id.is_(None))
    hoje = date.today()
    if garantia == "vencida":
        stmt = stmt.where(Equipamento.garantia_ate < hoje)
    elif garantia == "vencendo":
        stmt = stmt.where(Equipamento.garantia_ate >= hoje,
                          Equipamento.garantia_ate <= hoje + timedelta(days=service.DIAS_GARANTIA))
    return stmt, dono


@api.get("", response_model=ListaEquipamentos)
def listar(
    ctx: Ctx,
    q: str | None = None,
    tipo_id: int | None = None,
    categoria_id: int | None = None,
    marca_id: int | None = None,
    status_id: int | None = None,
    usuario_id: int | None = None,
    sem_dono: bool = False,
    garantia: str | None = Query(None, pattern="^(vencida|vencendo)$"),
    pagina: int = Query(1, ge=1),
    por_pagina: int = Query(20, ge=1, le=200),
    ordem_: str | None = Query(None, alias="ordem"),
):
    stmt, dono = _filtrar(ctx, q, tipo_id, categoria_id, marca_id, status_id, usuario_id, sem_dono, garantia)
    sub = stmt.with_only_columns(Equipamento.id).subquery()
    total = ctx.db.scalar(select(func.count()).select_from(sub)) or 0
    soma = ctx.db.scalar(select(func.coalesce(func.sum(Equipamento.valor_pago), 0)).where(Equipamento.id.in_(select(sub.c.id))))
    sem = ctx.db.scalar(select(func.count()).where(Equipamento.id.in_(select(sub.c.id)), Equipamento.usuario_id.is_(None)))
    hoje = date.today()
    vencendo = ctx.db.scalar(select(func.count()).where(
        Equipamento.id.in_(select(sub.c.id)), Equipamento.garantia_ate >= hoje,
        Equipamento.garantia_ate <= hoje + timedelta(days=service.DIAS_GARANTIA)))
    tipo, status = aliased(EqpCatalogo), aliased(EqpCatalogo)
    stmt = stmt.outerjoin(tipo, tipo.id == Equipamento.tipo_id).outerjoin(status, status.id == Equipamento.status_id)
    stmt = ordem.ordenar(stmt, ordem_, {
        "numero": ordem.texto(Equipamento.numero_item), "nome": ordem.texto(Equipamento.nome), "tipo": ordem.texto(tipo.nome),
        "status": ordem.texto(status.nome), "posse": ordem.texto(func.coalesce(dono.nome, Equipamento.posse)),
        "valor": Equipamento.valor_pago, "garantia": Equipamento.garantia_ate, "modelo": ordem.texto(Equipamento.modelo),
    }, [func.lower(Equipamento.nome), Equipamento.id])
    itens = list(ctx.db.scalars(stmt.offset((pagina - 1) * por_pagina).limit(por_pagina)))
    ids = {e.usuario_id for e in itens if e.usuario_id}
    pessoas_ = {u.id: u for u in ctx.db.scalars(select(Usuario).where(Usuario.id.in_(ids)))} if ids else {}
    return ListaEquipamentos(itens=[_eq_out(e, pessoas_) for e in itens], total=total, pagina=pagina, por_pagina=por_pagina,
                             totais={"qtd": total, "valor": Decimal(str(soma or 0)), "sem_dono": sem or 0,
                                     "garantia_vencendo": vencendo or 0})


@api.get("/proximo-numero")
def proximo_numero(ctx: Ctx):
    return {"numero": service.proximo_numero(ctx.db, ctx.tenant_id)}


@api.post("", response_model=EquipamentoOut, status_code=201)
def criar(dados: EquipamentoIn, ctx: Ctx):
    _validar(ctx, dados)
    e = Equipamento(tenant_id=ctx.tenant_id, **dados.model_dump())
    if e.usuario_id:
        e.posse = None
    ctx.db.add(e)
    ctx.db.flush()
    ctx.auditar("equipamentos.criar", "eqp_equipamento", e.id, descricao=f"{e.numero_item or ''} {e.nome}".strip())
    ctx.db.commit()
    return _eq_out(e)


@api.get("/{eid:int}", response_model=EquipamentoOut)
def ler(eid: int, ctx: Ctx):
    return _eq_out(_eq(ctx, eid))


@api.put("/{eid:int}", response_model=EquipamentoOut)
def editar(eid: int, dados: EquipamentoIn, ctx: Ctx):
    e = _eq(ctx, eid)
    _validar(ctx, dados, eid)
    novo = dados.model_dump()
    if novo.get("usuario_id"):
        novo["posse"] = None
    antes = {k: str(getattr(e, k)) if getattr(e, k) is not None else None for k in novo}
    for k, v in novo.items():
        setattr(e, k, v)
    depois = {k: str(v) if v is not None else None for k, v in novo.items()}
    mudou = {k: antes[k] for k in novo if antes[k] != depois[k]}
    ctx.auditar("equipamentos.editar", "eqp_equipamento", e.id, descricao=f"{e.numero_item or ''} {e.nome}".strip(),
                antes=mudou, depois={k: depois[k] for k in mudou})
    ctx.db.commit()
    return _eq_out(e)


@api.delete("/{eid:int}", response_model=Mensagem)
def excluir(eid: int, ctx: Ctx):
    e = _eq(ctx, eid)
    caminhos = [f.caminho for f in e.fotos]
    nome = f"{e.numero_item or ''} {e.nome}".strip()
    ctx.db.delete(e)
    ctx.auditar("equipamentos.excluir", "eqp_equipamento", eid, descricao=nome)
    ctx.db.commit()
    for c in caminhos:
        service.apagar_arquivo(c)
    return Mensagem(mensagem=f"{nome} excluído.")


@api.post("/{eid:int}/fotos", response_model=EquipamentoOut)
async def enviar_fotos(eid: int, ctx: Ctx, fotos: list[UploadFile] = File(...), legenda: str | None = Form(None)):
    e = _eq(ctx, eid)
    recusadas: list[str] = []
    gravadas = 0
    for arq in fotos:
        conteudo = await arq.read()
        try:
            service.gravar_foto(ctx.db, e, arq.filename or "foto.jpg", conteudo, ctx.usuario.id,
                                legenda if len(fotos) == 1 else None)
            gravadas += 1
        except service.RegraNegocio as erro:
            recusadas.append(str(erro))
    if not gravadas:
        ctx.db.rollback()
        raise HTTPException(400, " ".join(recusadas) or "Escolha pelo menos uma foto.")
    ctx.auditar("equipamentos.foto.enviar", "eqp_equipamento", e.id, descricao=f"{gravadas} foto(s)")
    ctx.db.commit()
    return _eq_out(e)


class OrdemFotosIn(BaseModel):
    ids: list[int]


@api.post("/{eid:int}/fotos/ordem", response_model=EquipamentoOut)
def ordenar_fotos(eid: int, dados: OrdemFotosIn, ctx: Ctx):
    e = _eq(ctx, eid)
    posicao = {fid: i for i, fid in enumerate(dados.ids)}
    for f in e.fotos:
        f.ordem = posicao.get(f.id, len(posicao) + f.ordem)
    ctx.db.commit()
    ctx.db.refresh(e)
    return _eq_out(e)


@api.post("/{eid:int}/completar")
def completar(eid: int, ctx: Ctx):
    """Completa processador, memória, disco e tela com o que já está escrito no item (nome, modelo, ficha)."""
    e = _eq(ctx, eid)
    feito = service.completar(e)
    if feito:
        ctx.auditar("equipamentos.completar", "eqp_equipamento", e.id, descricao=", ".join(feito))
    ctx.db.commit()
    return {"feito": feito, "equipamento": _eq_out(e)}


# ================================================================ Meu RH (o próprio usuário)
class RespostaIn(BaseModel):
    observacao: str | None = Field(None, max_length=4000)


def _meu_termo(ctx, tid: int) -> EqpTermo:
    t = ctx.db.get(EqpTermo, tid)
    if t is None or t.tenant_id != ctx.tenant_id or t.usuario_id != ctx.usuario.id or t.status == "rascunho":
        raise HTTPException(404, "Termo não encontrado.")
    return t


@eu.get("")
def meus_equipamentos(ctx: Ctx):
    u = ctx.usuario
    itens = service.itens_da_pessoa(ctx.db, ctx.tenant_id, u.id)
    codigo, texto, termo = svc_termo.situacao(ctx.db, ctx.tenant_id, u.id, itens)
    pendente = termo if termo is not None and termo.status == "enviado" else None
    return {
        "itens": [{"id": e.id, "numero_item": e.numero_item, "nome": e.nome, "marca": e.marca.nome if e.marca else None,
                   "modelo": e.modelo, "numero_serie": e.numero_serie, "fotos": [f.id for f in e.fotos]} for e in itens],
        "situacao": codigo, "situacao_texto": texto,
        "pendente": ({**_termo_out(ctx.db, pendente).model_dump(), "itens": pendente.itens, "texto": pendente.texto}
                     if pendente else None),
        "termos": [_termo_out(ctx.db, t) for t in ctx.db.scalars(
            select(EqpTermo).where(EqpTermo.tenant_id == ctx.tenant_id, EqpTermo.usuario_id == u.id,
                                   EqpTermo.status != "rascunho").order_by(EqpTermo.id.desc()).limit(10))],
    }


def _avisar_quem_enviou(db, t: EqpTermo, pessoa: Usuario) -> None:
    """Quem gerou o termo fica sabendo da resposta. Falha de e-mail não trava a pessoa."""
    dono = db.get(Usuario, t.criado_por_id) if t.criado_por_id else None
    if dono is None or not dono.email or "@" not in dono.email:
        return
    nome = html.escape(pessoa.nome)
    if t.status == "aceito":
        assunto = f"{pessoa.nome} aceitou o termo de equipamentos"
        corpo = (f"<p><strong>{nome}</strong> deu o aceite no termo de uso dos equipamentos em "
                 f"{svc_termo.local(t.respondido_em):%d/%m/%Y às %H:%M}. O termo com o registro do aceite está no sistema, "
                 "em RH › Equipamentos › Por pessoa.</p>")
    else:
        assunto = f"{pessoa.nome} disse que a lista de equipamentos não confere"
        corpo = (f"<p><strong>{nome}</strong> não aceitou o termo de equipamentos e escreveu:</p>"
                 f"<blockquote>{html.escape(t.observacao or '')}</blockquote>")
    _enviar_email(db, t.tenant_id, [dono.email], assunto, corpo)


def _responder(ctx_db, t: EqpTermo, aceitar: bool, via: str, ip: str | None, nome: str | None, usuario: Usuario | None,
               observacao: str | None) -> None:
    try:
        svc_termo.registrar_resposta(t, aceitar=aceitar, via=via, ip=ip, nome=nome,
                                     usuario_id=usuario.id if usuario else None, observacao=observacao)
    except service.RegraNegocio as e:
        raise _regra(e) from e
    pessoa = ctx_db.get(Usuario, t.usuario_id)
    audit.registrar(ctx_db, tenant_id=t.tenant_id, usuario=usuario, acao=f"equipamentos.termo.{'aceitar' if aceitar else 'recusar'}",
                    entidade="eqp_termo", entidade_id=t.id, ip=ip,
                    descricao=f"{pessoa.nome} {'aceitou' if aceitar else 'disse que não confere'} ({via})")
    ctx_db.commit()
    _avisar_quem_enviou(ctx_db, t, pessoa)


@eu.post("/termos/{tid:int}/aceitar", response_model=TermoOut)
def aceitar_meu(tid: int, dados: RespostaIn, request: Request, ctx: Ctx):
    t = _meu_termo(ctx, tid)
    _responder(ctx.db, t, True, "sistema", ip_cliente(request), ctx.usuario.nome, ctx.usuario, dados.observacao)
    return _termo_out(ctx.db, t)


@eu.post("/termos/{tid:int}/recusar", response_model=TermoOut)
def recusar_meu(tid: int, dados: RespostaIn, request: Request, ctx: Ctx):
    t = _meu_termo(ctx, tid)
    _responder(ctx.db, t, False, "sistema", ip_cliente(request), ctx.usuario.nome, ctx.usuario, dados.observacao)
    return _termo_out(ctx.db, t)


@eu.get("/termos/{tid:int}/pdf")
def meu_pdf(tid: int, ctx: Ctx):
    return _pdf(ctx.db, _meu_termo(ctx, tid))


@eu.get("/fotos/{fid:int}")
def minha_foto(fid: int, ctx: Ctx):
    f = ctx.db.get(EqpFoto, fid)
    if f is None or f.tenant_id != ctx.tenant_id or f.equipamento.usuario_id != ctx.usuario.id:
        raise HTTPException(404, "Foto não encontrada.")
    return _foto_resposta(f)


# ================================================================ link público (sem login)
class AceitePublicoIn(BaseModel):
    nome: str = Field(min_length=3, max_length=150)
    concordo: bool


class RecusaPublicaIn(BaseModel):
    nome: str | None = Field(None, max_length=150)
    observacao: str = Field(min_length=1, max_length=4000)


def _termo_publico(db, token: str) -> EqpTermo:
    t = svc_termo.termo_do_token(db, token)
    if t is None or t.status == "rascunho":
        raise HTTPException(404, "Link inválido ou expirado. Peça um novo ao escritório.")
    return t


@publico.get("")
def ver_termo_publico(db: DB, token: str = Query(...)):
    t = _termo_publico(db, token)
    pessoa = db.get(Usuario, t.usuario_id)
    razao, _, _ = svc_termo.empresa(db, t.tenant_id)
    ids = [i.get("id") for i in t.itens if i.get("id")]
    fotos: dict[int, list[int]] = {}
    for f in db.scalars(select(EqpFoto).where(EqpFoto.equipamento_id.in_(ids)).order_by(EqpFoto.ordem, EqpFoto.id)):
        fotos.setdefault(f.equipamento_id, []).append(f.id)
    return {
        "id": t.id, "status": t.status, "pessoa_nome": pessoa.nome if pessoa else "", "escritorio": razao,
        "texto": t.texto, "itens": [{**i, "fotos": fotos.get(i.get("id"), [])} for i in t.itens],
        "criado_em": t.criado_em, "enviado_em": t.enviado_em, "respondido_em": t.respondido_em,
        "aceito_nome": t.aceito_nome, "observacao": t.observacao,
    }


@publico.post("/aceitar")
def aceitar_publico(dados: AceitePublicoIn, request: Request, db: DB, token: str = Query(...)):
    if not dados.concordo:
        raise HTTPException(400, "Marque “Li e concordo” para dar o aceite.")
    t = _termo_publico(db, token)
    _responder(db, t, True, "link", ip_cliente(request), dados.nome, None, None)
    return {"status": t.status, "respondido_em": t.respondido_em}


@publico.post("/recusar")
def recusar_publico(dados: RecusaPublicaIn, request: Request, db: DB, token: str = Query(...)):
    t = _termo_publico(db, token)
    _responder(db, t, False, "link", ip_cliente(request), dados.nome, None, dados.observacao)
    return {"status": t.status, "respondido_em": t.respondido_em}


@publico.get("/pdf")
def pdf_publico(db: DB, token: str = Query(...)):
    return _pdf(db, _termo_publico(db, token))


@publico.get("/foto/{fid:int}")
def foto_publica(fid: int, db: DB, token: str = Query(...)):
    t = _termo_publico(db, token)
    f = db.get(EqpFoto, fid)
    if f is None or f.equipamento_id not in {i.get("id") for i in t.itens}:
        raise HTTPException(404, "Foto não encontrada.")
    return _foto_resposta(f)


router.include_router(api)
router.include_router(eu)
router.include_router(publico)
