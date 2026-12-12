"""Reembolsos: pedidos dos profissionais (despesa do caso paga do próprio bolso), a tela unificada do Financeiro e
"Meus reembolsos". As regras estão em reembolsos.py; o pedido é uma despesa do caso (vai para a ND do cliente igual)."""

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.deps import Admin, Ctx
from app.core.models import Usuario
from app.modules.faturamento import casos as regras_caso
from app.modules.faturamento import despesa_conta, reembolsos
from app.modules.faturamento import routes as fat_routes
from app.modules.faturamento.models import Caso, Contrato, Despesa, TipoDespesa
from app.modules.faturamento.schemas import DespesaContaOut
from app.modules.financas import planilhas
from app.modules.financas.models import CategoriaFinanceira, ContaBancaria, Subcategoria
from app.modules.financas.routes import _xlsx
from app.modules.rpa_nfse.models import Tomador

router = APIRouter(tags=["Reembolsos"])


# ---------------------------------------------------------------- schemas
class ReembolsoOut(BaseModel):
    id: int  # a despesa
    data: date
    tipo: TipoDespesa
    descricao: str
    valor: Decimal
    caso_id: int
    caso_numero: int
    caso_titulo: str
    cliente: str | None
    usuario_id: int | None
    usuario_nome: str | None
    situacao: str  # pendente | aprovado | pago | recusado | cancelado
    motivo: str | None
    decidido_por: str | None
    decidido_em: datetime | None
    tem_comprovante: bool
    faturado: bool
    fatura_codigo: str | None
    conta_pagar: DespesaContaOut | None
    categoria_id: int | None = None  # categoria do Financeiro da conta (vazia = "Reembolso de despesas")
    subcategoria_id: int | None = None
    categoria_nome: str | None = None  # "Categoria › Subcategoria"
    pode_aprovar: bool = False  # pendente e o usuário é administrador
    acima_limite: bool = False  # alerta: passa do limite por pedido (Configurações › Faturamento › Reembolsos)


class Resumo(BaseModel):
    valor: Decimal = Decimal(0)
    qtd: int = 0


class PorColaborador(BaseModel):
    usuario_id: int | None
    nome: str
    qtd: int
    total: Decimal
    pendente: Decimal
    a_pagar: Decimal
    pago: Decimal


class ReembolsosOut(BaseModel):
    itens: list[ReembolsoOut]
    pendente: Resumo
    a_pagar: Resumo
    pago_mes: Resumo
    por_colaborador: list[PorColaborador]


class PedidoIn(BaseModel):
    caso_id: int
    data: date
    tipo: TipoDespesa = TipoDespesa.outros
    descricao: str = Field(min_length=2, max_length=300)
    valor: Decimal = Field(gt=0)
    fin_categoria_id: int | None = None
    fin_subcategoria_id: int | None = None


class IdsIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=500)
    agrupar: bool = False  # aprovar / gerar a conta: uma conta por profissional


class RecusarIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=500)
    motivo: str = Field(min_length=3, max_length=500)


class PagarIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=500)
    data: date
    conta_bancaria_id: int | None = None


class LoteOut(BaseModel):
    mensagem: str
    feitos: list[int] = []
    contas: list[int] = []
    falhas: list[str] = []


class ConfigReembolsoIO(BaseModel):
    exige_comprovante: bool = True
    exige_aprovacao: bool = True  # desligado = sem aprovador: o pedido é aprovado sozinho
    limite: Decimal | None = Field(default=None, ge=0)  # só alerta na tela (quem aprova é sempre o administrador)


# ---------------------------------------------------------------- helpers
def _despesa(ctx, did: int) -> Despesa:
    d = ctx.db.get(Despesa, did)
    if not d or d.tenant_id != ctx.tenant_id or not d.reembolso_status:
        raise HTTPException(404, "Pedido de reembolso não encontrado.")
    return d


def _out(ctx, d: Despesa, nomes: dict[int, str]) -> ReembolsoOut:
    conta = despesa_conta.conta_da(ctx.db, d)
    sit = reembolsos.situacao(ctx.db, d)
    limite = reembolsos.config(ctx.db, ctx.tenant_id).reembolso_limite
    contrato = d.caso.contrato
    return ReembolsoOut(
        id=d.id, data=d.data, tipo=d.tipo, descricao=d.descricao, valor=d.valor, caso_id=d.caso_id, caso_numero=d.caso.numero,
        caso_titulo=d.caso.titulo, cliente=contrato.tomador.nome if contrato and contrato.tomador else None,
        usuario_id=d.reembolso_usuario_id, usuario_nome=nomes.get(d.reembolso_usuario_id or 0), situacao=sit or "",
        motivo=d.reembolso_motivo, decidido_por=nomes.get(d.reembolso_decidido_por_id or 0), decidido_em=d.reembolso_decidido_em,
        tem_comprovante=bool(d.comprovante_path), faturado=d.fatura_item_id is not None,
        fatura_codigo=fat_routes._fatura_codigo(ctx, d.fatura_item_id),
        conta_pagar=DespesaContaOut(id=conta.id, status=conta.status, valor=conta.valor, data_vencimento=conta.data_vencimento,
                                    data_pagamento=conta.data_pagamento) if conta else None,
        categoria_id=d.fin_categoria_id, subcategoria_id=d.fin_subcategoria_id, categoria_nome=_nome_categoria(ctx, d),
        pode_aprovar=sit == "pendente" and ctx.usuario.administrador, acima_limite=limite is not None and d.valor > limite)


def _nome_categoria(ctx, d: Despesa) -> str | None:
    cat = ctx.db.get(CategoriaFinanceira, d.fin_categoria_id) if d.fin_categoria_id else None
    if not cat:
        return None
    sub = ctx.db.get(Subcategoria, d.fin_subcategoria_id) if d.fin_subcategoria_id else None
    return cat.nome + (f" › {sub.nome}" if sub else "")


def _nomes(ctx) -> dict[int, str]:
    return dict(ctx.db.execute(select(Usuario.id, Usuario.nome).where(Usuario.tenant_id == ctx.tenant_id)).all())


def _consulta(ctx, usuario_id=None, caso_id=None, cliente_id=None, de=None, ate=None, q=None):
    sel = select(Despesa).where(Despesa.tenant_id == ctx.tenant_id, Despesa.reembolso_status.is_not(None))
    if usuario_id:
        sel = sel.where(Despesa.reembolso_usuario_id == usuario_id)
    if caso_id:
        sel = sel.where(Despesa.caso_id == caso_id)
    if cliente_id:
        sel = sel.where(Despesa.caso_id.in_(select(Caso.id).join(Contrato, Contrato.id == Caso.contrato_id)
                                            .where(Contrato.tomador_id == cliente_id)))
    if de:
        sel = sel.where(Despesa.data >= de)
    if ate:
        sel = sel.where(Despesa.data <= ate)
    if q:
        sel = sel.where(Despesa.descricao.ilike(f"%{q}%"))
    return list(ctx.db.scalars(sel.order_by(Despesa.data.desc(), Despesa.id.desc())))


def _avisar_decisao(ctx, d: Despesa, texto: str) -> None:
    u = ctx.db.get(Usuario, d.reembolso_usuario_id) if d.reembolso_usuario_id else None
    if u and u.email:
        reembolsos.avisar(ctx.db, ctx.tenant_id, [u.email], texto,
                          f"Olá, {u.nome}.\n\nSeu pedido de reembolso “{d.descricao}” (R$ {d.valor}, caso #{d.caso.numero}) foi {texto}."
                          + (f"\nMotivo: {d.reembolso_motivo}" if d.reembolso_motivo and texto == "recusado" else "")
                          + f"\n\n{ctx.usuario.nome}")


def avisar_novo(ctx, d: Despesa) -> None:
    """Pedido novo: avisa quem pode aprovar (aprovado sozinho, sem aprovador, não avisa)."""
    if d.reembolso_status != "pendente" or not reembolsos.config(ctx.db, ctx.tenant_id).reembolso_exige_aprovacao:
        return
    u = ctx.db.get(Usuario, d.reembolso_usuario_id) if d.reembolso_usuario_id else None
    reembolsos.avisar(ctx.db, ctx.tenant_id, reembolsos.emails_aprovadores(ctx.db, ctx.tenant_id, d), "novo pedido para aprovar",
                      f"{u.nome if u else 'Um profissional'} pediu o reembolso de “{d.descricao}” (R$ {d.valor}, caso #{d.caso.numero}).\n"
                      "Aprove ou recuse em Financeiro › Reembolsos.")


# ---------------------------------------------------------------- configuração
@router.get("/reembolsos/regras")
def regras(ctx: Ctx):
    """As regras e as categorias de despesa do Financeiro que o pedido pode usar (qualquer usuário)."""
    cfg = reembolsos.config(ctx.db, ctx.tenant_id)
    return {"exige_comprovante": cfg.reembolso_exige_comprovante, "exige_aprovacao": cfg.reembolso_exige_aprovacao,
            "limite": cfg.reembolso_limite,
            "categorias": [{"id": c.id, "nome": c.nome, "subcategorias": [{"id": s_.id, "nome": s_.nome} for s_ in c.subcategorias if s_.ativo]}
                           for c in reembolsos.categorias(ctx.db, ctx.tenant_id)],
            "categoria_padrao_id": reembolsos.categoria(ctx.db, ctx.tenant_id).id}


@router.get("/faturamento/config/reembolsos", response_model=ConfigReembolsoIO)
def ler_config(ctx: Ctx):
    cfg = reembolsos.config(ctx.db, ctx.tenant_id)
    return ConfigReembolsoIO(exige_comprovante=cfg.reembolso_exige_comprovante, exige_aprovacao=cfg.reembolso_exige_aprovacao,
                             limite=cfg.reembolso_limite)


@router.put("/faturamento/config/reembolsos", response_model=ConfigReembolsoIO)
def salvar_config(dados: ConfigReembolsoIO, ctx: Admin):
    cfg = reembolsos.config(ctx.db, ctx.tenant_id)
    cfg.reembolso_exige_comprovante, cfg.reembolso_limite = dados.exige_comprovante, dados.limite
    cfg.reembolso_exige_aprovacao = dados.exige_aprovacao
    ctx.auditar("faturamento.reembolso.config", "fat_config", ctx.tenant_id,
                descricao=f"comprovante {'exigido' if dados.exige_comprovante else 'opcional'}, "
                          f"{'com' if dados.exige_aprovacao else 'sem'} aprovador, limite (alerta) {dados.limite}")
    ctx.db.commit()
    return ler_config(ctx)


# ---------------------------------------------------------------- o colaborador
@router.post("/reembolsos/pedidos", response_model=ReembolsoOut, status_code=201)
def pedir(dados: PedidoIn, ctx: Ctx):
    """Qualquer usuário pede o reembolso do que pagou num caso (a despesa nasce no caso, com o pedido pendente)."""
    caso = ctx.db.get(Caso, dados.caso_id)
    if not caso or caso.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Caso não encontrado.")
    regras_caso.exigir_nao_excluido(caso)
    try:
        dados.fin_categoria_id, dados.fin_subcategoria_id = reembolsos.validar_categoria(
            ctx.db, ctx.tenant_id, dados.fin_categoria_id, dados.fin_subcategoria_id)
    except reembolsos.RegraReembolso as e:
        raise HTTPException(400, str(e)) from e
    d = Despesa(tenant_id=ctx.tenant_id, caso_id=caso.id, lancado_por_id=ctx.usuario.id, reembolsavel=True,
                **dados.model_dump(exclude={"caso_id"}))
    reembolsos.marcar_pedido(d, ctx.usuario.id)
    ctx.db.add(d)
    ctx.db.flush()
    ctx.auditar("faturamento.reembolso.pedir", "fat_despesa", d.id, descricao=f"{d.descricao}: {d.valor}")
    try:
        reembolsos.aprovar_sozinho(ctx, d)
    except reembolsos.RegraReembolso as e:
        raise HTTPException(400, str(e)) from e
    ctx.db.commit()
    avisar_novo(ctx, d)
    return _out(ctx, d, _nomes(ctx))


@router.post("/reembolsos/ler-recibo")
async def ler_recibo(ctx: Ctx, arquivo: UploadFile = File(...)):
    """A IA lê o recibo e sugere data, tipo, descrição, valor, categoria e subcategoria (qualquer usuário; nada é salvo)."""
    return {"campos": await fat_routes.ler_recibo(ctx, arquivo, reembolsos.categorias(ctx.db, ctx.tenant_id))}


@router.get("/reembolsos/meus", response_model=list[ReembolsoOut])
def meus(ctx: Ctx):
    nomes = _nomes(ctx)
    return [_out(ctx, d, nomes) for d in _consulta(ctx, usuario_id=ctx.usuario.id)]


def _dono_ou(ctx, d: Despesa, permissao: str) -> None:
    if d.reembolso_usuario_id != ctx.usuario.id and not ctx.pode(permissao):
        raise HTTPException(403, "Este pedido de reembolso é de outro profissional.")


@router.post("/reembolsos/{did}/cancelar", response_model=ReembolsoOut)
def cancelar(did: int, ctx: Ctx):
    d = _despesa(ctx, did)
    try:
        reembolsos.cancelar(d, ctx.usuario)
    except reembolsos.RegraReembolso as e:
        raise HTTPException(400, str(e)) from e
    ctx.auditar("faturamento.reembolso.cancelar", "fat_despesa", d.id, descricao=d.descricao)
    ctx.db.commit()
    return _out(ctx, d, _nomes(ctx))


@router.post("/reembolsos/{did}/comprovante", response_model=ReembolsoOut)
async def enviar_comprovante(did: int, ctx: Ctx, arquivo: UploadFile = File(...)):
    d = _despesa(ctx, did)
    _dono_ou(ctx, d, "casos.editar")
    if d.fatura_item_id:
        raise HTTPException(400, "Despesa já faturada: o comprovante não muda.")
    await fat_routes.enviar_comprovante(did, ctx, arquivo)
    return _out(ctx, d, _nomes(ctx))


@router.get("/reembolsos/{did}/comprovante")
def baixar_comprovante(did: int, ctx: Ctx):
    d = _despesa(ctx, did)
    _dono_ou(ctx, d, "reembolsos.ver")
    if not d.comprovante_path or not Path(d.comprovante_path).exists():
        raise HTTPException(404, "Sem comprovante.")
    return FileResponse(d.comprovante_path, filename=Path(d.comprovante_path).name, content_disposition_type="inline")


# ---------------------------------------------------------------- tela unificada (Financeiro › Reembolsos)
@router.get("/reembolsos", response_model=ReembolsosOut)
def listar(ctx: Ctx, situacao: str | None = Query(None, pattern="^(pendente|aprovado|pago|recusado|cancelado)$"),
           usuario_id: int | None = None, caso_id: int | None = None, cliente_id: int | None = None,
           de: date | None = None, ate: date | None = None, q: str | None = None):
    """Todos os pedidos. Os cartões somam o filtro inteiro, sem a situação (pendente, a pagar, pago no mês)."""
    nomes = _nomes(ctx)
    todos = [_out(ctx, d, nomes) for d in _consulta(ctx, usuario_id, caso_id, cliente_id, de, ate, q)]
    hoje = date.today()

    def soma(xs):
        return Resumo(valor=sum((x.valor for x in xs), Decimal(0)), qtd=len(xs))

    itens = [x for x in todos if not situacao or x.situacao == situacao]
    por: dict[int | None, list[ReembolsoOut]] = {}
    for x in itens:
        por.setdefault(x.usuario_id, []).append(x)
    colab = [PorColaborador(usuario_id=uid, nome=nomes.get(uid or 0, "—"), qtd=len(xs), total=sum((x.valor for x in xs), Decimal(0)),
                            **{k: sum((x.valor for x in xs if x.situacao == s), Decimal(0))
                               for k, s in (("pendente", "pendente"), ("a_pagar", "aprovado"), ("pago", "pago"))})
             for uid, xs in por.items()]
    return ReembolsosOut(
        itens=itens, pendente=soma([x for x in todos if x.situacao == "pendente"]),
        a_pagar=soma([x for x in todos if x.situacao == "aprovado"]),
        pago_mes=soma([x for x in todos if x.situacao == "pago" and x.conta_pagar and x.conta_pagar.data_pagamento
                       and (x.conta_pagar.data_pagamento.year, x.conta_pagar.data_pagamento.month) == (hoje.year, hoje.month)]),
        por_colaborador=sorted(colab, key=lambda c: c.nome.lower()))


@router.get("/reembolsos/opcoes")
def opcoes(ctx: Ctx):
    """Filtros e baixa: colaboradores e contas bancárias (sem exigir as permissões de cadastro)."""
    return {
        "colaboradores": [{"id": u.id, "nome": u.nome} for u in ctx.db.scalars(
            select(Usuario).where(Usuario.tenant_id == ctx.tenant_id, Usuario.equipe_mayacorp.is_(False)).order_by(Usuario.nome))],
        "clientes": [{"id": i, "nome": n} for i, n in ctx.db.execute(
            select(Tomador.id, Tomador.nome).join(Contrato, Contrato.tomador_id == Tomador.id).join(Caso, Caso.contrato_id == Contrato.id)
            .join(Despesa, Despesa.caso_id == Caso.id)
            .where(Despesa.tenant_id == ctx.tenant_id, Despesa.reembolso_status.is_not(None)).distinct().order_by(Tomador.nome))],
        "contas_bancarias": [{"id": b.id, "nome": b.nome} for b in ctx.db.scalars(
            select(ContaBancaria).where(ContaBancaria.tenant_id == ctx.tenant_id, ContaBancaria.ativo).order_by(ContaBancaria.nome))],
    }


@router.get("/reembolsos/exportar.xlsx")
def exportar(ctx: Ctx, situacao: str | None = None, usuario_id: int | None = None, caso_id: int | None = None,
             cliente_id: int | None = None, de: date | None = None, ate: date | None = None, q: str | None = None):
    r = listar(ctx, situacao, usuario_id, caso_id, cliente_id, de, ate, q)
    rotulo = {"pendente": "Pendente", "aprovado": "Aprovado (a pagar)", "pago": "Pago", "recusado": "Recusado", "cancelado": "Cancelado"}
    linhas = [[x.data, x.usuario_nome, x.cliente, f"#{x.caso_numero} {x.caso_titulo}", x.descricao, x.valor, rotulo.get(x.situacao, x.situacao),
               x.motivo, x.conta_pagar.data_pagamento if x.conta_pagar else None] for x in r.itens]
    arq = planilhas.tabela("Reembolsos", ["Data", "Colaborador", "Cliente", "Caso", "Descrição", "Valor", "Situação", "Motivo da recusa",
                                          "Pago em"], linhas, larguras=[12, 26, 28, 30, 36, 14, 18, 30, 12], moeda={5}, datas={0, 8},
                           rodape=[None, None, None, None, "Total", sum((x.valor for x in r.itens), Decimal(0))])
    return _xlsx(arq, f"reembolsos_{date.today():%Y%m%d}.xlsx")


def _lote(ctx, ids: list[int]) -> list[Despesa]:
    return [_despesa(ctx, i) for i in dict.fromkeys(ids)]


def _so_admin(ctx) -> None:
    if not ctx.usuario.administrador:
        raise HTTPException(403, reembolsos.SO_ADMIN)


@router.post("/reembolsos/aprovar", response_model=LoteOut)
def aprovar(dados: IdsIn, ctx: Ctx):
    """Só o administrador. Aprova os pendentes e gera as contas a pagar (uma por despesa, ou uma por profissional)."""
    _so_admin(ctx)
    ok, falhas = [], []
    cfg = reembolsos.config(ctx.db, ctx.tenant_id)
    for d in _lote(ctx, dados.ids):
        motivo = (f"O pedido está {reembolsos.situacao(ctx.db, d)}." if d.reembolso_status != "pendente"
                  else "Sem comprovante: anexe antes de aprovar." if cfg.reembolso_exige_comprovante and not d.comprovante_path else None)
        if motivo:
            falhas.append(f"{d.descricao}: {motivo}" if len(dados.ids) > 1 else motivo)
        else:
            ok.append(d)
    if not ok:
        raise HTTPException(400, falhas[0])
    try:
        contas = reembolsos.aprovar(ctx.db, ctx.tenant_id, ctx.usuario, ok, dados.agrupar)
    except reembolsos.RegraReembolso as e:
        raise HTTPException(400, str(e)) from e
    for d in ok:
        ctx.auditar("faturamento.reembolso.aprovar", "fat_despesa", d.id, descricao=f"{d.descricao}: {d.valor} → conta #{d.conta_pagar_id}")
    for c in contas:
        ctx.auditar("financeiro.conta_pagar.criar", "fin_conta_pagar", c.id, descricao=f"{c.descricao} {c.valor} (reembolso aprovado)")
    ctx.db.commit()
    for d in ok:
        _avisar_decisao(ctx, d, "aprovado")
    return LoteOut(mensagem=f"{len(ok)} pedido(s) aprovado(s), {len(contas)} conta(s) a pagar gerada(s)."
                   + (f" {len(falhas)} ficaram de fora." if falhas else ""),
                   feitos=[d.id for d in ok], contas=[c.id for c in contas], falhas=falhas)


@router.post("/reembolsos/recusar", response_model=LoteOut)
def recusar(dados: RecusarIn, ctx: Ctx):
    _so_admin(ctx)
    ok, falhas = [], []
    for d in _lote(ctx, dados.ids):
        try:
            with ctx.db.begin_nested():
                reembolsos.recusar(ctx.db, ctx.usuario, d, dados.motivo)
        except reembolsos.RegraReembolso as e:
            falhas.append(f"{d.descricao}: {e}" if len(dados.ids) > 1 else str(e))
            continue
        ok.append(d)
        ctx.auditar("faturamento.reembolso.recusar", "fat_despesa", d.id, descricao=f"{d.descricao}: {dados.motivo}")
    if not ok:
        raise HTTPException(400, falhas[0])
    ctx.db.commit()
    for d in ok:
        _avisar_decisao(ctx, d, "recusado")
    return LoteOut(mensagem=f"{len(ok)} pedido(s) recusado(s)." + (f" {len(falhas)} ficaram de fora." if falhas else ""),
                   feitos=[d.id for d in ok], falhas=falhas)


@router.post("/reembolsos/gerar-conta", response_model=LoteOut)
def gerar_conta(dados: IdsIn, ctx: Ctx):
    """Pedidos aprovados sem conta (a conta foi excluída no Financeiro): gera de novo. Só o administrador."""
    _so_admin(ctx)
    despesas = _lote(ctx, dados.ids)
    try:
        contas = reembolsos.gerar_contas(ctx.db, ctx.tenant_id, ctx.usuario, despesas, dados.agrupar)
    except reembolsos.RegraReembolso as e:
        raise HTTPException(400, str(e)) from e
    if not contas:
        raise HTTPException(400, "Nenhum pedido aprovado sem conta a pagar na seleção.")
    for c in contas:
        ctx.auditar("financeiro.conta_pagar.criar", "fin_conta_pagar", c.id, descricao=f"{c.descricao} {c.valor} (reembolso)")
    ctx.db.commit()
    return LoteOut(mensagem=f"{len(contas)} conta(s) a pagar gerada(s).", contas=[c.id for c in contas])


@router.post("/reembolsos/pagar", response_model=LoteOut)
def pagar(dados: PagarIn, ctx: Ctx):
    """Baixa das contas a pagar dos pedidos aprovados (a mesma baixa de Contas a pagar: débito no extrato)."""
    banco = None
    if dados.conta_bancaria_id:
        banco = ctx.db.get(ContaBancaria, dados.conta_bancaria_id)
        if not banco or banco.tenant_id != ctx.tenant_id:
            raise HTTPException(404, "Conta bancária não encontrada.")
    despesas = _lote(ctx, dados.ids)
    contas, falhas = reembolsos.pagar(ctx.db, ctx.usuario, despesas, dados.data, banco)
    if not contas:
        raise HTTPException(400, falhas[0] if falhas else "As contas destes pedidos já estão pagas.")
    for c in contas:
        ctx.auditar("financeiro.conta_pagar.pagar", "fin_conta_pagar", c.id, descricao=f"{c.descricao} paga em {dados.data:%d/%m/%Y} (reembolsos)")
    pagos = [d for d in despesas if reembolsos.situacao(ctx.db, d) == "pago"]
    for d in pagos:
        ctx.auditar("faturamento.reembolso.pagar", "fat_despesa", d.id, descricao=f"{d.descricao}: {d.valor}")
    ctx.db.commit()
    for d in pagos:
        _avisar_decisao(ctx, d, "pago")
    return LoteOut(mensagem=f"{len(contas)} conta(s) paga(s), {len(pagos)} pedido(s) de reembolso pago(s).",
                   feitos=[d.id for d in pagos], contas=[c.id for c in contas], falhas=falhas)
