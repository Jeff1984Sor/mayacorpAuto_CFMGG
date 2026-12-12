"""Comissões: regras na ficha do profissional (Configurações › Profissionais) e a tela Financeiro › Comissões."""

import io
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from app.core.deps import Ctx, Operador
from app.core.models import Usuario
from app.core.schemas import Mensagem, Schema
from app.modules.comissoes import service
from app.modules.comissoes.models import ALCANCES, RegraComissao
from app.modules.faturamento.models import Caso, Contrato, FaturaItem, Timesheet
from app.modules.rpa_nfse.models import Fatura, Nfse, StatusFatura, TipoFatura, Tomador

# as regras seguem a permissão dos profissionais (cfg_profissionais); a tela do financeiro, a de comissões
regras_router = APIRouter(prefix="/config/usuarios", tags=["Comissões"])
router = APIRouter(prefix="/financeiro/comissoes", tags=["Comissões"])

SITUACAO = "^(a_pagar|conta_gerada|paga)$"


# ================================================================ regras do profissional
class RegraIn(BaseModel):
    alcance: str = Field("geral", pattern="^(geral|cliente|contrato|caso)$")
    tomador_id: int | None = None
    contrato_id: int | None = None
    caso_id: int | None = None
    percentual: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)
    vigencia_inicio: date | None = None
    ativo: bool = True
    observacao: str | None = Field(None, max_length=200)


class RegraOut(Schema):
    id: int
    usuario_id: int
    alcance: str
    tomador_id: int | None
    contrato_id: int | None
    caso_id: int | None
    percentual: Decimal
    vigencia_inicio: date | None
    ativo: bool
    observacao: str | None
    alvo: str | None = None  # nome do cliente, contrato ou caso
    alvo_detalhe: str | None = None  # de quem é o contrato/caso


class AlvoOut(BaseModel):
    id: int
    rotulo: str
    detalhe: str | None = None


def _usuario(ctx, uid: int) -> Usuario:
    u = ctx.db.get(Usuario, uid)
    if not u or u.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Profissional não encontrado.")
    return u


def _alvo(ctx, r: RegraComissao) -> tuple[str | None, str | None]:
    if r.alcance == "cliente" and (t := ctx.db.get(Tomador, r.tomador_id)):
        return t.nome, None
    if r.alcance == "contrato" and (c := ctx.db.get(Contrato, r.contrato_id)):
        return f"#{c.numero} — {c.nome}", c.tomador.nome if c.tomador else None
    if r.alcance == "caso" and (k := ctx.db.get(Caso, r.caso_id)):
        dono = k.contrato.tomador if k.contrato else None
        return f"#{k.numero} — {k.titulo}", dono.nome if dono else None
    return None, None


def _regra_out(ctx, r: RegraComissao) -> RegraOut:
    alvo, detalhe = _alvo(ctx, r)
    return RegraOut.model_validate(r).model_copy(update={"alvo": alvo, "alvo_detalhe": detalhe})


def _aplicar(ctx, r: RegraComissao, dados: RegraIn) -> None:
    modelo, campo, nome = {"cliente": (Tomador, "tomador_id", "o cliente"), "contrato": (Contrato, "contrato_id", "o contrato"),
                           "caso": (Caso, "caso_id", "o caso")}.get(dados.alcance, (None, None, None))
    alvo_id = getattr(dados, campo) if campo else None
    if modelo:
        alvo = ctx.db.get(modelo, alvo_id) if alvo_id else None
        if not alvo or alvo.tenant_id != ctx.tenant_id:
            raise HTTPException(400, f"Escolha {nome} desta comissão.")
    r.alcance, r.percentual, r.vigencia_inicio = dados.alcance, dados.percentual, dados.vigencia_inicio
    r.ativo, r.observacao = dados.ativo, (dados.observacao or "").strip() or None
    r.tomador_id = r.contrato_id = r.caso_id = None
    if campo:
        setattr(r, campo, alvo_id)
    igual = ctx.db.scalar(select(RegraComissao.id).where(
        RegraComissao.usuario_id == r.usuario_id, RegraComissao.id != (r.id or 0), RegraComissao.alcance == r.alcance,
        RegraComissao.tomador_id.is_(None) if r.tomador_id is None else RegraComissao.tomador_id == r.tomador_id,
        RegraComissao.contrato_id.is_(None) if r.contrato_id is None else RegraComissao.contrato_id == r.contrato_id,
        RegraComissao.caso_id.is_(None) if r.caso_id is None else RegraComissao.caso_id == r.caso_id,
        RegraComissao.vigencia_inicio.is_(None) if r.vigencia_inicio is None
        else RegraComissao.vigencia_inicio == r.vigencia_inicio))
    if igual:
        raise HTTPException(400, "Já existe uma comissão igual para este profissional (mesmo alcance e mesma vigência). "
                                 "Altere a que já existe.")


def _texto(ctx, r: RegraComissao) -> str:
    alvo, _ = _alvo(ctx, r)
    return f"{service.pct(r.percentual)} · {service.ROTULO_ALCANCE[r.alcance]}" + (f": {alvo}" if alvo else "")


@regras_router.get("/comissoes/alvos", response_model=list[AlvoOut])
def buscar_alvos(ctx: Ctx, alcance: str = Query(pattern="^(cliente|contrato|caso)$"), q: str = ""):
    """Busca do cliente, contrato ou caso para a regra (até 20 resultados)."""
    termo, db, t = q.strip(), ctx.db, ctx.tenant_id
    numero = int(termo.lstrip("#")) if termo.lstrip("#").isdigit() and len(termo) < 9 else None
    if alcance == "cliente":
        f = [Tomador.tenant_id == t, Tomador.so_clientes()]
        if termo:
            f.append(or_(Tomador.nome.ilike(f"%{termo}%"), Tomador.cpf_cnpj.like(f"{termo}%")))
        return [AlvoOut(id=x.id, rotulo=x.nome) for x in db.scalars(select(Tomador).where(*f).order_by(Tomador.nome).limit(20))]
    if alcance == "contrato":
        f = [Contrato.tenant_id == t]
        if termo:
            f.append(or_(Contrato.nome.ilike(f"%{termo}%"), Contrato.numero == numero,
                         Contrato.tomador_id.in_(select(Tomador.id).where(Tomador.nome.ilike(f"%{termo}%")))))
        return [AlvoOut(id=c.id, rotulo=f"#{c.numero} — {c.nome}", detalhe=c.tomador.nome if c.tomador else None)
                for c in db.scalars(select(Contrato).where(*f).order_by(Contrato.numero.desc()).limit(20))]
    f = [Caso.tenant_id == t, Caso.visivel()]
    if termo:
        f.append(or_(Caso.titulo.ilike(f"%{termo}%"), Caso.numero == numero, Caso.numero_processo.ilike(f"%{termo}%")))
    return [AlvoOut(id=k.id, rotulo=f"#{k.numero} — {k.titulo}",
                    detalhe=k.contrato.tomador.nome if k.contrato and k.contrato.tomador else None)
            for k in db.scalars(select(Caso).where(*f).order_by(Caso.numero.desc()).limit(20))]


@regras_router.get("/{uid}/comissoes", response_model=list[RegraOut])
def listar_regras(uid: int, ctx: Ctx):
    _usuario(ctx, uid)
    regras = ctx.db.scalars(select(RegraComissao).where(RegraComissao.tenant_id == ctx.tenant_id, RegraComissao.usuario_id == uid)
                            .order_by(RegraComissao.id))
    return sorted((_regra_out(ctx, r) for r in regras), key=lambda r: (ALCANCES.index(r.alcance), r.alvo or "", r.id))


@regras_router.post("/{uid}/comissoes", response_model=RegraOut, status_code=201)
def criar_regra(uid: int, dados: RegraIn, ctx: Operador):
    u = _usuario(ctx, uid)
    r = RegraComissao(tenant_id=ctx.tenant_id, usuario_id=u.id)
    _aplicar(ctx, r, dados)
    ctx.db.add(r)
    ctx.db.flush()
    ctx.auditar("comissao.regra.criar", "com_regra", r.id, descricao=f"{u.nome}: {_texto(ctx, r)}")
    ctx.db.commit()
    return _regra_out(ctx, r)


def _regra(ctx, uid: int, rid: int) -> RegraComissao:
    r = ctx.db.get(RegraComissao, rid)
    if not r or r.tenant_id != ctx.tenant_id or r.usuario_id != uid:
        raise HTTPException(404, "Comissão não encontrada.")
    return r


@regras_router.put("/{uid}/comissoes/{rid}", response_model=RegraOut)
def alterar_regra(uid: int, rid: int, dados: RegraIn, ctx: Operador):
    u, r = _usuario(ctx, uid), _regra(ctx, uid, rid)
    antes = _texto(ctx, r) + ("" if r.ativo else " (inativa)")
    _aplicar(ctx, r, dados)
    ctx.auditar("comissao.regra.alterar", "com_regra", r.id, descricao=f"{u.nome}: {_texto(ctx, r)}",
                antes={"regra": antes}, depois={"regra": _texto(ctx, r) + ("" if r.ativo else " (inativa)")})
    ctx.db.commit()
    return _regra_out(ctx, r)


@regras_router.delete("/{uid}/comissoes/{rid}", response_model=Mensagem)
def excluir_regra(uid: int, rid: int, ctx: Operador):
    u, r = _usuario(ctx, uid), _regra(ctx, uid, rid)
    ctx.auditar("comissao.regra.excluir", "com_regra", r.id, descricao=f"{u.nome}: {_texto(ctx, r)}")
    ctx.db.delete(r)
    ctx.db.commit()
    return Mensagem(mensagem="Comissão excluída.")


# ================================================================ aba Comissão do caso (só administradores)
# As regras são as mesmas da ficha do profissional (com_regra, alcance "caso"): o que se faz aqui aparece lá.
class CasoRegraIn(BaseModel):
    percentual: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)
    vigencia_inicio: date | None = None
    ativo: bool = True
    observacao: str | None = Field(None, max_length=200)


class ProfissionalDoCaso(BaseModel):
    usuario_id: int
    nome: str
    cargo: str | None = None
    ativo: bool = True
    responsavel: bool = False  # responsável pelo caso
    minutos: int = 0  # horas lançadas no caso
    percentual: Decimal | None = None  # o que vale hoje neste caso (None = sem regra que alcance)
    alcance: str | None = None  # de onde vem: geral | cliente | contrato | caso
    origem: str | None = None
    regras_do_caso: list[RegraOut] = []
    base: Decimal = Decimal(0)  # recebido neste caso que gerou comissão para ele
    comissao: Decimal = Decimal(0)


class ComissaoDoCasoOut(BaseModel):
    caso_id: int
    recebido: Decimal  # o que o cliente já pagou dos honorários deste caso (faturas NH pagas)
    comissao: Decimal
    profissionais: list[ProfissionalDoCaso]


def _so_admin(ctx) -> None:
    if not ctx.usuario.administrador:
        raise HTTPException(403, "Só administradores configuram a comissão do caso.")


def _caso(ctx, cid: int) -> Caso:
    k = ctx.db.get(Caso, cid)
    if not k or k.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Caso não encontrado.")
    return k


def _recebido_no_caso(db, caso: Caso, fids: list[int]) -> Decimal:
    """O que entrou dos honorários deste caso: a fatia do caso em cada fatura NH paga (o mesmo rateio da comissão)."""
    pagas = list(db.scalars(select(Fatura).where(Fatura.id.in_(fids or [0]), Fatura.tipo == TipoFatura.honorarios,
                                                 Fatura.status == StatusFatura.paga, Fatura.pago_em.is_not(None))))
    if not pagas:
        return Decimal(0)
    itens: dict[int, list[FaturaItem]] = {}
    for i in db.scalars(select(FaturaItem).where(FaturaItem.fatura_id.in_([f.id for f in pagas])).order_by(FaturaItem.id)):
        itens.setdefault(i.fatura_id, []).append(i)
    casos = {k.id: k for k in db.scalars(select(Caso).where(Caso.id.in_(
        {i.caso_id for xs in itens.values() for i in xs if i.caso_id} or {0})))}
    contratos = {c.id: c for c in db.scalars(select(Contrato).where(Contrato.id.in_(
        {k.contrato_id for k in casos.values()} | {f.contrato_id for f in pagas if f.contrato_id} or {0})))}
    notas = {f.nfse_id for f in pagas if f.nfse_id}
    pago_nota = dict(db.execute(select(Nfse.id, Nfse.valor_pago).where(Nfse.id.in_(notas))).all()) if notas else {}
    total = Decimal(0)
    for f in pagas:
        partes = service.partes_do_recebimento(f, service.q2(pago_nota.get(f.nfse_id) or f.total), itens.get(f.id, []),
                                               casos, contratos)
        total += sum((p.base for p in partes if p.caso_id == caso.id), Decimal(0))
    return service.q2(total)


@router.get("/caso/{cid}", response_model=ComissaoDoCasoOut)
def comissao_do_caso(cid: int, ctx: Ctx):
    """Quem ganha comissão neste caso, quanto (pela regra mais específica, hoje) e de onde vem a regra."""
    _so_admin(ctx)
    db, caso = ctx.db, _caso(ctx, cid)
    contrato = db.get(Contrato, caso.contrato_id) if caso.contrato_id else None
    regras: dict[int, list[RegraComissao]] = {}
    for r in db.scalars(select(RegraComissao).where(RegraComissao.tenant_id == ctx.tenant_id).order_by(RegraComissao.id)):
        regras.setdefault(r.usuario_id, []).append(r)
    parte = service.Parte(caso_id=caso.id, contrato_id=contrato.id if contrato else None,
                          cliente_id=contrato.tomador_id if contrato else None, pagador_id=None, base=Decimal(0))
    hoje = service.hoje()
    vigentes = {uid: service.escolher_regra([r for r in rs if r.ativo], parte, hoje) for uid, rs in regras.items()}
    do_caso = {uid: [r for r in rs if r.alcance == "caso" and r.caso_id == caso.id] for uid, rs in regras.items()}
    minutos = dict(db.execute(select(Timesheet.profissional_id, func.sum(Timesheet.minutos))
                              .where(Timesheet.caso_id == caso.id).group_by(Timesheet.profissional_id)).all())

    # prévia: faturas NH pagas com itens deste caso, pelo mesmo cálculo da tela Financeiro › Comissões
    fids = list(db.scalars(select(FaturaItem.fatura_id).where(FaturaItem.caso_id == caso.id).distinct()))
    apurado = service.apurar(db, ctx.tenant_id, fatura_ids=fids) if fids else {"linhas": []}
    linhas = [x for x in apurado["linhas"] if x["caso_id"] == caso.id]
    recebido = _recebido_no_caso(db, caso, fids)

    uids = ({uid for uid, r in vigentes.items() if r} | {uid for uid, rs in do_caso.items() if rs} | set(minutos)
            | ({caso.responsavel_id} if caso.responsavel_id else set()) | {x["usuario_id"] for x in linhas})
    usuarios = {u.id: u for u in db.scalars(select(Usuario).where(Usuario.id.in_(uids or {0}),
                                                                  Usuario.tenant_id == ctx.tenant_id))}
    tomadores = {t.id: t for t in db.scalars(select(Tomador).where(Tomador.id.in_(
        {r.tomador_id for r in vigentes.values() if r and r.tomador_id} or {0})))}
    contratos_r = {c.id: c for c in db.scalars(select(Contrato).where(Contrato.id.in_(
        {r.contrato_id for r in vigentes.values() if r and r.contrato_id} or {0})))}

    saida = []
    for uid, u in usuarios.items():
        r = vigentes.get(uid)
        minhas = [x for x in linhas if x["usuario_id"] == uid]
        saida.append(ProfissionalDoCaso(
            usuario_id=uid, nome=u.nome, cargo=u.cargo.nome if u.cargo else None, ativo=u.ativo,
            responsavel=uid == caso.responsavel_id, minutos=int(minutos.get(uid) or 0),
            percentual=r.percentual if r else None, alcance=r.alcance if r else None,
            origem=("Este caso" if r.alcance == "caso" else service.descrever_regra(r, tomadores, contratos_r, {})) if r else None,
            regras_do_caso=[_regra_out(ctx, x) for x in do_caso.get(uid, [])],
            base=sum((x["base"] for x in minhas), Decimal(0)), comissao=sum((x["comissao"] for x in minhas), Decimal(0))))
    saida.sort(key=lambda p: (p.percentual is None, not p.responsavel, p.nome.lower()))
    return ComissaoDoCasoOut(caso_id=caso.id, recebido=recebido,
                             comissao=sum((p.comissao for p in saida), Decimal(0)), profissionais=saida)


def _dados_caso(cid: int, dados: CasoRegraIn) -> RegraIn:
    return RegraIn(alcance="caso", caso_id=cid, percentual=dados.percentual, vigencia_inicio=dados.vigencia_inicio,
                   ativo=dados.ativo, observacao=dados.observacao)


def _regra_do_caso(ctx, cid: int, rid: int) -> RegraComissao:
    r = ctx.db.get(RegraComissao, rid)
    if not r or r.tenant_id != ctx.tenant_id or r.alcance != "caso" or r.caso_id != cid:
        raise HTTPException(404, "Comissão não encontrada neste caso.")
    return r


@router.post("/caso/{cid}/profissional/{uid}", response_model=RegraOut, status_code=201)
def criar_regra_do_caso(cid: int, uid: int, dados: CasoRegraIn, ctx: Ctx):
    _so_admin(ctx)
    _caso(ctx, cid)
    return criar_regra(uid, _dados_caso(cid, dados), ctx)


@router.put("/caso/{cid}/regras/{rid}", response_model=RegraOut)
def alterar_regra_do_caso(cid: int, rid: int, dados: CasoRegraIn, ctx: Ctx):
    _so_admin(ctx)
    r = _regra_do_caso(ctx, cid, rid)
    return alterar_regra(r.usuario_id, rid, _dados_caso(cid, dados), ctx)


@router.delete("/caso/{cid}/regras/{rid}", response_model=Mensagem)
def excluir_regra_do_caso(cid: int, rid: int, ctx: Ctx):
    _so_admin(ctx)
    r = _regra_do_caso(ctx, cid, rid)
    return excluir_regra(r.usuario_id, rid, ctx)


# ================================================================ Financeiro › Comissões
class ItemComissao(BaseModel):
    fatura_id: int
    usuario_id: int


class GerarContaIn(BaseModel):
    itens: list[ItemComissao] = Field(min_length=1, max_length=2000)
    data_vencimento: date
    categoria_id: int | None = None  # vazio = categoria "Comissões" (criada se não existir)
    de: date
    ate: date
    observacao: str | None = Field(None, max_length=500)


def _periodo(de: date | None, ate: date | None) -> tuple[date, date]:
    ini, fim = service.mes_atual()
    de, ate = de or ini, ate or fim
    if ate < de:
        raise HTTPException(400, "O fim do período não pode ser antes do início.")
    return de, ate


@router.get("")
def comissoes(ctx: Ctx, de: date | None = None, ate: date | None = None, usuario_id: int | None = None,
              tomador_id: int | None = None, situacao: str | None = Query(None, pattern=SITUACAO)):
    """Comissões dos recebimentos do período (data do pagamento; padrão: mês atual)."""
    de, ate = _periodo(de, ate)
    return service.apurar(ctx.db, ctx.tenant_id, de=de, ate=ate, usuario_id=usuario_id, tomador_id=tomador_id,
                          situacao=situacao)


@router.get("/exportar.xlsx")
def exportar(ctx: Ctx, de: date | None = None, ate: date | None = None, usuario_id: int | None = None,
             tomador_id: int | None = None, situacao: str | None = Query(None, pattern=SITUACAO)):
    de, ate = _periodo(de, ate)
    r = service.apurar(ctx.db, ctx.tenant_id, de=de, ate=ate, usuario_id=usuario_id, tomador_id=tomador_id, situacao=situacao)
    from app.modules.financas.routes import _xlsx

    return _xlsx(_planilha(r, de, ate), f"comissoes_{de:%Y-%m-%d}_a_{ate:%Y-%m-%d}.xlsx")


@router.post("/gerar-conta", status_code=201)
def gerar_conta(dados: GerarContaIn, ctx: Operador):
    """Cria uma conta a pagar por profissional com as comissões escolhidas."""
    try:
        r = service.gerar_contas(ctx.db, ctx.tenant_id, ctx.usuario, itens=[(i.fatura_id, i.usuario_id) for i in dados.itens],
                                 vencimento=dados.data_vencimento, categoria_id=dados.categoria_id, de=dados.de, ate=dados.ate,
                                 observacao=(dados.observacao or "").strip() or None)
    except service.RegraComissoes as e:
        ctx.db.rollback()
        raise HTTPException(400, str(e)) from e
    for c in r["contas"]:
        ctx.auditar("comissao.gerar_conta", "fin_conta_pagar", c["id"],
                    descricao=f"{c['descricao']}: {service.brl(c['valor'])} ({c['comissoes']} recebimento(s))")
    ctx.db.commit()
    return r


def _planilha(r: dict, de: date, ate: date) -> bytes:
    """Excel: aba com o detalhe (uma linha por recebimento × profissional × caso) e aba com o resumo por profissional."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter

    from app.modules.financas.planilhas import BRL, CABECALHO, DATA, FONTE_CAB, NAVY

    def folha(ws, titulo: str, cabecalho: list[str], linhas: list[list], larguras: list[int], moeda: set[int],
              datas: frozenset[int] = frozenset(), rodape: list | None = None):
        ws.title = titulo
        ws.cell(1, 1, f"Comissões — {service.rotulo_periodo(de, ate)}").font = Font(bold=True, size=13, color=NAVY)
        ws.cell(2, 1, "Percentual sobre o que o cliente pagou em honorários, pela data do pagamento.").font = Font(color="444444")
        for i, h in enumerate(cabecalho, start=1):
            c = ws.cell(4, i, h)
            c.fill, c.font, c.alignment = CABECALHO, FONTE_CAB, Alignment(vertical="center")
        n = 4
        for linha in linhas + ([rodape] if rodape else []):
            n += 1
            for i, v in enumerate(linha, start=1):
                c = ws.cell(n, i, float(v) if isinstance(v, Decimal) else v)
                if i - 1 in moeda:
                    c.number_format = BRL
                if i - 1 in datas:
                    c.number_format = DATA
                if rodape and linha is rodape:
                    c.font = Font(bold=True)
        for i, w in enumerate(larguras, start=1):
            ws.column_dimensions[get_column_letter(i)].width = w
        ws.auto_filter.ref = f"A4:{get_column_letter(len(cabecalho))}{max(4, 4 + len(linhas))}"
        ws.freeze_panes = ws.cell(5, 1)

    wb = Workbook()
    linhas = r["linhas"]
    k = r["kpis"]
    folha(wb.active, "Comissões",
          ["Profissional", "Fatura", "Cliente", "Contrato", "Caso", "Área", "Pago em", "Valor recebido", "%", "Comissão",
           "Regra aplicada", "Situação", "Conta a pagar", "Divergência"],
          [[x["profissional"], x["fatura"], x["cliente"], x["contrato"], x["caso"], x["area"], x["pago_em"], x["base"],
            float(x["percentual"]) if x["percentual"] is not None else None, x["comissao"], x["regra"],
            service.ROTULO_SITUACAO[x["situacao"]], x["conta_descricao"], x["divergencia"]] for x in linhas],
          [28, 12, 34, 30, 36, 18, 12, 16, 8, 16, 34, 14, 40, 60], moeda={7, 9}, datas=frozenset({6}),
          rodape=["Total", None, None, None, None, None, None, k["base"], None, k["comissao"]] if linhas else None)
    resumo: dict[str, dict] = {}
    for x in linhas:
        g = resumo.setdefault(x["profissional"], {"base": Decimal(0), "comissao": Decimal(0), "a_pagar": Decimal(0),
                                                  "conta_gerada": Decimal(0), "paga": Decimal(0)})
        g["base"] += x["base"]
        g["comissao"] += x["comissao"]
        g[x["situacao"]] += x["comissao"]
    folha(wb.create_sheet(), "Por profissional",
          ["Profissional", "Valor recebido", "Comissão", "A pagar", "Conta gerada", "Paga"],
          [[nome, g["base"], g["comissao"], g["a_pagar"], g["conta_gerada"], g["paga"]] for nome, g in sorted(resumo.items())],
          [32, 18, 16, 16, 16, 16], moeda={1, 2, 3, 4, 5},
          rodape=["Total", None, k["comissao"], k["a_pagar"], k["conta_gerada"], k["paga"]] if linhas else None)
    if r["divergencias"]:
        folha(wb.create_sheet(), "Divergências", ["Profissional", "Fatura", "Cliente", "Pago em", "Comissão lançada",
                                                  "Conta a pagar", "O que aconteceu"],
              [[x["profissional"], x["fatura"], x["cliente"], x["pago_em"], x["comissao"], x["conta_descricao"], x["divergencia"]]
               for x in r["divergencias"]], [28, 12, 34, 12, 18, 40, 70], moeda={4}, datas=frozenset({3}))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
