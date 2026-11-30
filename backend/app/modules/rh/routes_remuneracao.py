"""RH › Remuneração: itens de pagamento (→ contas a pagar), pagamentos realizados, recibos, e-mails de pagamento,
modelos de e-mail e de recibo e o agendamento do e-mail. Tudo sob a permissão `rh_remuneracao` (GET ver, o resto
editar), pelo mapa de rotas.
"""

import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy import extract, select

from app.core import audit
from app.core.deps import Ctx
from app.core.models import Usuario
from app.core.schemas import Mensagem
from app.modules.financas.models import CategoriaFinanceira, ContaPagar, Subcategoria
from app.modules.rh import emails, recibos, rotina, service, textos
from app.modules.rh.models import RECORRENCIAS, RhEmailEnviado, RhItemPagamento, RhModeloEmail, RhModeloRecibo, RhRecibo
from app.modules.rh.routes_colaboradores import colaborador
from app.modules.rh.schemas import (
    AgendamentoIn,
    AgendamentoOut,
    EmailEnviadoOut,
    EmailIn,
    EnviadoIn,
    GerarReciboIn,
    GerarTodosIn,
    ItemPagamentoIn,
    ItemPagamentoOut,
    MarcadorOut,
    ModeloEmailIn,
    ModeloEmailOut,
    ModeloReciboIn,
    ModeloReciboOut,
    PagamentoRealizadoOut,
    PagamentosRealizadosOut,
    PreviaIn,
    PreviaOut,
    RateioOut,
    ReciboOut,
    RemuneracaoOut,
)

router = APIRouter(prefix="/rh", tags=["RH · remuneração"])

RECIBO_EXT = {".pdf", ".png", ".jpg", ".jpeg"}


# ---------------------------------------------------------------- itens de pagamento
def _item(ctx, iid: int) -> RhItemPagamento:
    it = ctx.db.get(RhItemPagamento, iid)
    if not it or it.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Item de pagamento não encontrado.")
    return it


def item_out(ctx, it: RhItemPagamento) -> ItemPagamentoOut:
    out = ItemPagamentoOut.model_validate(it)
    rateio = []
    for lin in it.rateio or []:
        cat = ctx.db.get(CategoriaFinanceira, lin["categoria_id"])
        sub = ctx.db.get(Subcategoria, lin["subcategoria_id"]) if lin.get("subcategoria_id") else None
        rateio.append(RateioOut(categoria_id=lin["categoria_id"], categoria=cat.nome if cat else None, subcategoria_id=lin.get("subcategoria_id"),
                                subcategoria=sub.nome if sub else None, valor=Decimal(str(lin["valor"]))))
    out.rateio = rateio
    out.custo_mensal = service.custo_mensal([it])
    contas = list(ctx.db.scalars(select(ContaPagar).where(ContaPagar.tenant_id == ctx.tenant_id,
                                                          ContaPagar.grupo_recorrencia == it.grupo_recorrencia)))
    out.contas_pagas = sum(1 for c in contas if c.data_pagamento)
    abertas = sorted(c.data_vencimento for c in contas if not c.data_pagamento)
    out.contas_abertas = len(abertas)
    out.proximo_vencimento = next((d for d in abertas if d >= date.today()), abertas[0] if abertas else None)
    return out


@router.get("/colaboradores/{uid}/pagamentos", response_model=RemuneracaoOut)
def remuneracao(uid: int, ctx: Ctx):
    u = colaborador(ctx, uid)
    lista = service.itens(ctx.db, u.id)
    f = service.ficha(ctx.db, u)
    ctx.db.commit()
    return RemuneracaoOut(itens=[item_out(ctx, i) for i in lista], custo_mensal=service.custo_mensal(lista),
                          salario_atual=service.salario_atual(f, lista), salario_ficha=f.salario)


def _salvar_item(ctx, it: RhItemPagamento, dados: ItemPagamentoIn, u: Usuario) -> int:
    try:
        total, linhas = service.validar_rateio(ctx.db, ctx.tenant_id, [r.model_dump() for r in dados.rateio])
    except service.RegraRH as e:
        raise HTTPException(400, str(e)) from None
    it.descricao, it.valor, it.data_vencimento = dados.descricao.strip(), total, dados.data_vencimento
    it.recorrencia, it.indeterminada, it.repeticoes, it.rateio = dados.recorrencia, dados.indeterminada, dados.repeticoes, linhas
    if not RECORRENCIAS[dados.recorrencia]:
        it.indeterminada, it.repeticoes = False, 1
    ctx.db.flush()
    try:
        return service.gerar_contas(ctx.db, ctx.usuario, it, u)
    except service.RegraRH as e:
        raise HTTPException(400, str(e)) from None


@router.post("/colaboradores/{uid}/pagamentos", response_model=ItemPagamentoOut, status_code=201)
def criar_item(uid: int, dados: ItemPagamentoIn, ctx: Ctx):
    u = colaborador(ctx, uid)
    it = RhItemPagamento(tenant_id=ctx.tenant_id, usuario_id=u.id, grupo_recorrencia=service.novo_grupo(), ativo=True,
                       descricao="", valor=Decimal(0), data_vencimento=dados.data_vencimento, rateio=[])
    ctx.db.add(it)
    n = _salvar_item(ctx, it, dados, u)
    ctx.auditar("rh.pagamento.criar", "rh_item_pagamento", it.id,
                descricao=f"{u.nome}: {it.descricao} R$ {textos.brl(it.valor)} ({n} conta(s) a pagar gerada(s))", depois=audit.snapshot(it))
    ctx.db.commit()
    return item_out(ctx, it)


@router.put("/pagamentos/{iid}", response_model=ItemPagamentoOut)
def alterar_item(iid: int, dados: ItemPagamentoIn, ctx: Ctx):
    it = _item(ctx, iid)
    u = colaborador(ctx, it.usuario_id)
    antes = audit.snapshot(it)
    it.ativo = True
    n = _salvar_item(ctx, it, dados, u)
    a, d = audit.diff(antes, audit.snapshot(it))
    ctx.auditar("rh.pagamento.alterar", "rh_item_pagamento", it.id,
                descricao=f"{u.nome}: {it.descricao} (contas em aberto refeitas: {n})", antes=a, depois=d)
    ctx.db.commit()
    return item_out(ctx, it)


@router.delete("/pagamentos/{iid}", response_model=Mensagem)
def excluir_item(iid: int, ctx: Ctx):
    it = _item(ctx, iid)
    u = colaborador(ctx, it.usuario_id)
    snap, desc = audit.snapshot(it), it.descricao
    n = service.excluir_item(ctx.db, it)
    ctx.auditar("rh.pagamento.excluir", "rh_item_pagamento", iid, descricao=f"{u.nome}: {desc} ({n} conta(s) em aberto removida(s))",
                antes=snap)
    ctx.db.commit()
    return Mensagem(mensagem=f"Item removido. {n} conta(s) em aberto saíram de Contas a pagar; as pagas ficam no histórico.")


@router.get("/colaboradores/{uid}/pagamentos/realizados", response_model=PagamentosRealizadosOut)
def pagamentos_realizados(uid: int, ctx: Ctx, ano: int | None = None):
    u = colaborador(ctx, uid)
    base = select(ContaPagar).where(ContaPagar.tenant_id == ctx.tenant_id, ContaPagar.funcionario_id == u.id,
                                    ContaPagar.data_pagamento.is_not(None))
    anos = sorted({c.data_pagamento.year for c in ctx.db.scalars(base)}, reverse=True)
    if ano not in anos:
        ano = anos[0] if anos else None
    contas = list(ctx.db.scalars(base.where(extract("year", ContaPagar.data_pagamento) == ano)
                                 .order_by(ContaPagar.data_pagamento.desc(), ContaPagar.id.desc()))) if ano else []
    cats = {c.id: c.nome for c in ctx.db.scalars(select(CategoriaFinanceira).where(CategoriaFinanceira.tenant_id == ctx.tenant_id))}
    lista = [PagamentoRealizadoOut(conta_id=c.id, descricao=c.descricao, vencimento=c.data_vencimento, pago_em=c.data_pagamento,
                                   valor=c.valor_pago if c.valor_pago is not None else c.valor, categoria=cats.get(c.categoria_id))
             for c in contas]
    return PagamentosRealizadosOut(anos=anos, ano=ano, total=sum((p.valor for p in lista), Decimal(0)), pagamentos=lista)


# ---------------------------------------------------------------- recibos
def recibo_out(r: RhRecibo) -> ReciboOut:
    out = ReciboOut.model_validate(r)
    out.tem_pdf = bool(r.caminho and Path(r.caminho).exists())
    out.tem_assinado = bool(r.assinado_caminho and Path(r.assinado_caminho).exists())
    return out


def _recibo(ctx, rid: int) -> RhRecibo:
    r = ctx.db.get(RhRecibo, rid)
    if not r or r.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Recibo não encontrado.")
    return r


def _modelo_recibo(ctx, mid: int | None) -> RhModeloRecibo | None:
    if not mid:
        return None
    m = ctx.db.get(RhModeloRecibo, mid)
    if not m or m.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Modelo de recibo não encontrado.")
    return m


def arquivo_recibo(r: RhRecibo, u: Usuario, assinado: bool | None):
    """O assinado quando pedido (ou quando é o único que há); senão o PDF gerado."""
    usar_assinado = assinado if assinado is not None else bool(r.assinado_caminho)
    caminho = r.assinado_caminho if usar_assinado else r.caminho
    if not caminho or not Path(caminho).exists():
        caminho = r.caminho if usar_assinado else r.assinado_caminho
        usar_assinado = not usar_assinado
    if not caminho or not Path(caminho).exists():
        raise HTTPException(404, "O arquivo do recibo não está no servidor.")
    return FileResponse(caminho, filename=recibos.nome_arquivo(u, r, usar_assinado), content_disposition_type="inline")


@router.get("/colaboradores/{uid}/recibos", response_model=list[ReciboOut])
def listar_recibos(uid: int, ctx: Ctx):
    u = colaborador(ctx, uid)
    return [recibo_out(r) for r in ctx.db.scalars(select(RhRecibo).where(RhRecibo.usuario_id == u.id).order_by(RhRecibo.competencia.desc()))]


@router.post("/colaboradores/{uid}/recibos/gerar", response_model=ReciboOut, status_code=201)
def gerar_recibo(uid: int, dados: GerarReciboIn, ctx: Ctx):
    u = colaborador(ctx, uid)
    r = recibos.gerar(ctx.db, u, dados.competencia, _modelo_recibo(ctx, dados.modelo_id), ctx.usuario)
    ctx.auditar("rh.recibo.gerar", "rh_recibo", r.id, descricao=f"{u.nome}: recibo {r.competencia:%m/%Y} (R$ {textos.brl(r.valor)})")
    ctx.db.commit()
    return recibo_out(r)


@router.post("/recibos/gerar-todos")
def gerar_todos(dados: GerarTodosIn, ctx: Ctx):
    """Recibo do mês para todo colaborador ativo com verba na competência (ou só os escolhidos)."""
    modelo = _modelo_recibo(ctx, dados.modelo_id)
    comp = dados.competencia.replace(day=1)
    feitos = []
    for u in service.colaboradores(ctx.db, ctx.tenant_id):
        if dados.usuario_ids and u.id not in dados.usuario_ids or not dados.usuario_ids and not u.ativo:
            continue
        if not service.verbas_do_mes(ctx.db, u.id, comp)[0]:
            continue
        feitos.append(recibos.gerar(ctx.db, u, comp, modelo, ctx.usuario))
    ctx.auditar("rh.recibo.gerar_todos", "rh_recibo", None, descricao=f"{len(feitos)} recibo(s) de {comp:%m/%Y}")
    ctx.db.commit()
    return {"gerados": len(feitos), "competencia": comp.isoformat()}


@router.post("/colaboradores/{uid}/recibos/arquivo", response_model=ReciboOut, status_code=201)
async def subir_recibo(uid: int, ctx: Ctx, competencia: date = Form(...), arquivo: UploadFile = File(...),
                       valor: Decimal | None = Form(None), descricao: str | None = Form(None)):
    """Recibo assinado (ou feito fora do sistema) da competência: fica junto do gerado, se houver."""
    u = colaborador(ctx, uid)
    nome = Path(arquivo.filename or "recibo.pdf").name
    ext = Path(nome).suffix.lower()
    if ext not in RECIBO_EXT:
        raise HTTPException(400, "Envie o recibo em PDF, PNG ou JPG.")
    conteudo = await arquivo.read()
    if len(conteudo) > 15 * 1024 * 1024:
        raise HTTPException(400, "O arquivo passa de 15 MB.")
    comp = competencia.replace(day=1)
    r = recibos.recibo_do_mes(ctx.db, u, comp)
    if not r:
        total = service.verbas_do_mes(ctx.db, u.id, comp)[1]
        r = RhRecibo(tenant_id=ctx.tenant_id, usuario_id=u.id, competencia=comp, valor=valor if valor is not None else total,
                   descricao=f"Recibo de pagamento {comp:%m/%Y}", criado_por_id=ctx.usuario.id)
        ctx.db.add(r)
    elif valor is not None:
        r.valor = valor
    if descricao and descricao.strip():
        r.descricao = descricao.strip()[:200]
    destino = recibos.pasta(u.id) / f"assinado_{comp:%Y%m}_{uuid.uuid4().hex[:8]}{ext}"
    destino.write_bytes(conteudo)
    if r.assinado_caminho and Path(r.assinado_caminho).exists():
        Path(r.assinado_caminho).unlink()
    r.assinado_caminho, r.assinado_nome = str(destino), nome[:255]
    ctx.db.flush()
    ctx.auditar("rh.recibo.assinado", "rh_recibo", r.id, descricao=f"{u.nome}: recibo {comp:%m/%Y} enviado ({nome})")
    ctx.db.commit()
    return recibo_out(r)


@router.get("/recibos/{rid}")
def baixar_recibo(rid: int, ctx: Ctx, assinado: bool | None = None):
    r = _recibo(ctx, rid)
    return arquivo_recibo(r, colaborador(ctx, r.usuario_id), assinado)


@router.post("/recibos/{rid}/enviado", response_model=ReciboOut)
def marcar_enviado(rid: int, dados: EnviadoIn, ctx: Ctx):
    r = _recibo(ctx, rid)
    r.enviado = dados.enviado
    r.data_envio = (dados.data_envio or date.today()) if dados.enviado else None
    ctx.auditar("rh.recibo.enviado", "rh_recibo", r.id, descricao=f"Recibo {r.competencia:%m/%Y} {'entregue' if r.enviado else 'não entregue'}")
    ctx.db.commit()
    return recibo_out(r)


@router.delete("/recibos/{rid}", response_model=Mensagem)
def excluir_recibo(rid: int, ctx: Ctx):
    r = _recibo(ctx, rid)
    arquivos = [p for p in (r.caminho, r.assinado_caminho) if p]
    ctx.auditar("rh.recibo.excluir", "rh_recibo", r.id, descricao=f"Recibo {r.competencia:%m/%Y} do usuário {r.usuario_id}")
    ctx.db.delete(r)
    ctx.db.commit()
    for p in arquivos:
        if Path(p).exists():
            Path(p).unlink()
    return Mensagem(mensagem="Recibo excluído.")


# ---------------------------------------------------------------- modelos de recibo
@router.get("/modelos-recibo", response_model=list[ModeloReciboOut])
def modelos_recibo(ctx: Ctx):
    recibos.modelo_padrao(ctx.db, ctx.tenant_id)
    ctx.db.commit()
    return list(ctx.db.scalars(select(RhModeloRecibo).where(RhModeloRecibo.tenant_id == ctx.tenant_id).order_by(RhModeloRecibo.nome)))


def _so_um_padrao(ctx, m: RhModeloRecibo) -> None:
    if m.padrao:
        for outro in ctx.db.scalars(select(RhModeloRecibo).where(RhModeloRecibo.tenant_id == ctx.tenant_id, RhModeloRecibo.id != m.id,
                                                               RhModeloRecibo.padrao)):
            outro.padrao = False


@router.post("/modelos-recibo", response_model=ModeloReciboOut, status_code=201)
def criar_modelo_recibo(dados: ModeloReciboIn, ctx: Ctx):
    m = RhModeloRecibo(tenant_id=ctx.tenant_id, **dados.model_dump())
    ctx.db.add(m)
    ctx.db.flush()
    _so_um_padrao(ctx, m)
    ctx.auditar("rh.modelo_recibo.criar", "rh_modelo_recibo", m.id, descricao=m.nome)
    ctx.db.commit()
    return m


@router.put("/modelos-recibo/{mid}", response_model=ModeloReciboOut)
def alterar_modelo_recibo(mid: int, dados: ModeloReciboIn, ctx: Ctx):
    m = _modelo_recibo(ctx, mid)
    for k, v in dados.model_dump().items():
        setattr(m, k, v)
    _so_um_padrao(ctx, m)
    ctx.auditar("rh.modelo_recibo.alterar", "rh_modelo_recibo", m.id, descricao=m.nome)
    ctx.db.commit()
    return m


@router.delete("/modelos-recibo/{mid}", response_model=Mensagem)
def excluir_modelo_recibo(mid: int, ctx: Ctx):
    m = _modelo_recibo(ctx, mid)
    ctx.db.delete(m)
    ctx.auditar("rh.modelo_recibo.excluir", "rh_modelo_recibo", mid, descricao=m.nome)
    ctx.db.commit()
    return Mensagem(mensagem="Modelo excluído.")


@router.get("/modelos-recibo/{mid}/previa")
def previa_recibo(mid: int, usuario_id: int, competencia: date, ctx: Ctx):
    m = _modelo_recibo(ctx, mid)
    u = colaborador(ctx, usuario_id)
    pdf, _ = recibos.gerar_pdf(ctx.db, u, m, competencia.replace(day=1))
    ctx.db.rollback()  # a prévia não grava nada
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": 'inline; filename="previa_recibo.pdf"'})


# ---------------------------------------------------------------- modelos de e-mail
@router.get("/modelos-email/marcadores", response_model=list[MarcadorOut])
def marcadores(ctx: Ctx):
    return [MarcadorOut(marcador="{" + m + "}", descricao=d, grupo=g) for m, d, g in textos.MARCADORES]


@router.get("/modelos-email", response_model=list[ModeloEmailOut])
def modelos_email(ctx: Ctx):
    emails.modelo_padrao(ctx.db, ctx.tenant_id)
    ctx.db.commit()
    return list(ctx.db.scalars(select(RhModeloEmail).where(RhModeloEmail.tenant_id == ctx.tenant_id).order_by(RhModeloEmail.nome)))


def _modelo_email(ctx, mid: int | None) -> RhModeloEmail | None:
    if not mid:
        return None
    m = ctx.db.get(RhModeloEmail, mid)
    if not m or m.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Modelo de e-mail não encontrado.")
    return m


@router.post("/modelos-email", response_model=ModeloEmailOut, status_code=201)
def criar_modelo_email(dados: ModeloEmailIn, ctx: Ctx):
    m = RhModeloEmail(tenant_id=ctx.tenant_id, **dados.model_dump())
    ctx.db.add(m)
    ctx.db.flush()
    ctx.auditar("rh.modelo_email.criar", "rh_modelo_email", m.id, descricao=m.nome)
    ctx.db.commit()
    return m


@router.put("/modelos-email/{mid}", response_model=ModeloEmailOut)
def alterar_modelo_email(mid: int, dados: ModeloEmailIn, ctx: Ctx):
    m = _modelo_email(ctx, mid)
    for k, v in dados.model_dump().items():
        setattr(m, k, v)
    ctx.auditar("rh.modelo_email.alterar", "rh_modelo_email", m.id, descricao=m.nome)
    ctx.db.commit()
    return m


@router.delete("/modelos-email/{mid}", response_model=Mensagem)
def excluir_modelo_email(mid: int, ctx: Ctx):
    m = _modelo_email(ctx, mid)
    ctx.db.delete(m)
    ctx.auditar("rh.modelo_email.excluir", "rh_modelo_email", mid, descricao=m.nome)
    ctx.db.commit()
    return Mensagem(mensagem="Modelo excluído.")


# ---------------------------------------------------------------- e-mails do colaborador
def email_out(ctx, e: RhEmailEnviado) -> EmailEnviadoOut:
    out = EmailEnviadoOut.model_validate(e)
    autor = ctx.db.get(Usuario, e.enviado_por_id) if e.enviado_por_id else None
    modelo = ctx.db.get(RhModeloEmail, e.modelo_id) if e.modelo_id else None
    out.enviado_por, out.modelo = (autor.nome if autor else None), (modelo.nome if modelo else None)
    return out


@router.get("/colaboradores/{uid}/emails", response_model=list[EmailEnviadoOut])
def historico_emails(uid: int, ctx: Ctx):
    u = colaborador(ctx, uid)
    return [email_out(ctx, e) for e in ctx.db.scalars(select(RhEmailEnviado).where(RhEmailEnviado.usuario_id == u.id)
                                                       .order_by(RhEmailEnviado.criado_em.desc(), RhEmailEnviado.id.desc()).limit(200))]


@router.post("/colaboradores/{uid}/emails/previa", response_model=PreviaOut)
def previa_email(uid: int, dados: PreviaIn, ctx: Ctx):
    u = colaborador(ctx, uid)
    m = _modelo_email(ctx, dados.modelo_id) or (None if dados.corpo else emails.modelo_padrao(ctx.db, ctx.tenant_id))
    out = emails.previa(ctx.db, u, dados.assunto or (m.assunto if m else ""), dados.corpo or (m.corpo if m else ""), dados.competencia)
    ctx.db.commit()
    return out


@router.post("/colaboradores/{uid}/emails", response_model=EmailEnviadoOut, status_code=201)
def enviar_email(uid: int, dados: EmailIn, ctx: Ctx):
    u = colaborador(ctx, uid)
    reg = emails.enviar(ctx.db, u, assunto=dados.assunto, corpo=dados.corpo, competencia=dados.competencia,
                        modelo=_modelo_email(ctx, dados.modelo_id), autor=ctx.usuario, anexar_recibo=dados.anexar_recibo)
    ctx.auditar("rh.email.enviar", "rh_email_enviado", reg.id,
                descricao=f"{u.nome}: {reg.assunto}" + ("" if reg.sucesso else f" (falhou: {reg.erro})"))
    ctx.db.commit()
    return email_out(ctx, reg)


# ---------------------------------------------------------------- agendamento
def agendamento_out(ctx) -> AgendamentoOut:
    cfg = service.config(ctx.db, ctx.tenant_id)
    return AgendamentoOut(ativo=cfg.email_ativo, dia=cfg.email_dia, hora=cfg.email_hora, modelo_id=cfg.email_modelo_id,
                          copia=cfg.email_copia or [], ultima_competencia=cfg.email_ultima_competencia,
                          proxima_competencia=service.competencia_anterior(date.today()))


@router.get("/agendamento-email", response_model=AgendamentoOut)
def ler_agendamento(ctx: Ctx):
    out = agendamento_out(ctx)
    ctx.db.commit()
    return out


@router.put("/agendamento-email", response_model=AgendamentoOut)
def salvar_agendamento(dados: AgendamentoIn, ctx: Ctx):
    cfg = service.config(ctx.db, ctx.tenant_id)
    _modelo_email(ctx, dados.modelo_id)
    antes = audit.snapshot(cfg)
    cfg.email_ativo, cfg.email_dia, cfg.email_hora, cfg.email_modelo_id = dados.ativo, dados.dia, dados.hora, dados.modelo_id
    cfg.email_copia = list(dict.fromkeys(str(e).lower() for e in dados.copia))
    ctx.db.flush()
    a, d = audit.diff(antes, audit.snapshot(cfg))
    ctx.auditar("rh.agendamento_email", "rh_config", ctx.tenant_id, descricao="Agendamento do e-mail de pagamento", antes=a, depois=d)
    ctx.db.commit()
    return agendamento_out(ctx)


@router.post("/agendamento-email/enviar-agora")
def enviar_agora(ctx: Ctx):
    """Envia já o e-mail de pagamento da competência do agendamento (mês anterior) para toda a equipe com verba."""
    from datetime import datetime

    resumo = rotina.enviar_extratos(ctx.db, ctx.tenant_id, datetime.now(), forcar=True)
    ctx.auditar("rh.agendamento_email.enviar_agora", "rh_config", ctx.tenant_id,
                descricao=f"{resumo.get('enviados', 0)} enviado(s), {resumo.get('falhas', 0)} falha(s)")
    ctx.db.commit()
    return resumo
