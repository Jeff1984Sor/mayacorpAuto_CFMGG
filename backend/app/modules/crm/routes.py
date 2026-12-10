"""Comercial: prospects (o cadastro do cliente com a marca de prospect), oportunidades no funil, atividades, propostas,
"Hoje" e indicadores. Permissões em core/permissoes.py (crm_prospects, crm_oportunidades, crm_config)."""

import io
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Query, Response
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from app.core import audit
from app.core.db import agora
from app.core.deps import Ctx
from app.core.documentos import so_digitos
from app.core.models import ConfigNotificacao, Identidade, Usuario
from app.core.schemas import Mensagem
from app.modules.crm import pdf_proposta, service
from app.modules.crm.models import (
    FORMAS_COBRANCA,
    ORIGENS,
    TIPOS_ATIVIDADE,
    CrmAtividade,
    CrmEtapa,
    CrmEvento,
    CrmMotivoPerda,
    CrmOportunidade,
    CrmProposta,
)
from app.modules.crm.schemas import (
    AtividadeIn,
    AtividadeOut,
    ConcluirIn,
    ConfigOut,
    ConverterIn,
    CriarCasoIn,
    EnviarPropostaIn,
    EtapaIn,
    EtapaOut,
    EventoOut,
    GanharIn,
    MotivoIn,
    MotivoOut,
    MoverIn,
    OportunidadeIn,
    OportunidadeOut,
    PerderIn,
    PropostaIn,
    PropostaOut,
    ProspectIn,
    ProspectOut,
    ProspectResumo,
    StatusPropostaIn,
)
from app.modules.rpa_nfse.models import Tomador

router = APIRouter(prefix="/crm", tags=["Comercial"])
ZERO = Decimal("0")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _erro(e: service.RegraCrm):
    raise HTTPException(400, str(e)) from e


def _usuarios(ctx) -> dict[int, str]:
    return {u.id: u.nome for u in ctx.db.scalars(select(Usuario).where(Usuario.tenant_id == ctx.tenant_id))}


def _usuario_valido(ctx, uid: int | None) -> None:
    if uid and not ((u := ctx.db.get(Usuario, uid)) and u.tenant_id == ctx.tenant_id):
        raise HTTPException(400, "Responsável não encontrado.")


def _tomador(ctx, tid: int) -> Tomador:
    t = ctx.db.get(Tomador, tid)
    if not t or t.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Prospect ou cliente não encontrado.")
    return t


# ================================================================================================ configuração
@router.get("/config", response_model=ConfigOut)
def config(ctx: Ctx):
    etapas = service.etapas(ctx.db, ctx.tenant_id, so_ativas=False)
    motivos = list(ctx.db.scalars(select(CrmMotivoPerda).where(CrmMotivoPerda.tenant_id == ctx.tenant_id)
                                  .order_by(CrmMotivoPerda.ordem, CrmMotivoPerda.id)))
    ctx.db.commit()
    return ConfigOut(etapas=[EtapaOut.model_validate(e) for e in etapas], motivos=[MotivoOut.model_validate(m) for m in motivos],
                     origens=ORIGENS, tipos_atividade=TIPOS_ATIVIDADE, formas_cobranca=FORMAS_COBRANCA,
                     dias_parada=service.DIAS_PARADA)


@router.put("/etapas", response_model=list[EtapaOut])
def salvar_etapas(dados: list[EtapaIn], ctx: Ctx):
    """O funil inteiro na ordem da lista. Etapa com oportunidade nunca é apagada: sai da lista = desativada."""
    try:
        service.validar_funil([d.model_dump() for d in dados])
    except service.RegraCrm as e:
        _erro(e)
    existentes = {e.id: e for e in service.etapas(ctx.db, ctx.tenant_id, so_ativas=False)}
    vistos = set()
    for i, d in enumerate(dados):
        e = existentes.get(d.id) if d.id else None
        if e is None:
            e = CrmEtapa(tenant_id=ctx.tenant_id)
            ctx.db.add(e)
        e.nome, e.probabilidade, e.cor, e.ativo, e.ordem = d.nome.strip(), d.probabilidade, d.cor, d.ativo, i
        if e.id:
            vistos.add(e.id)
    for eid, e in existentes.items():
        if eid not in vistos:
            em_uso = ctx.db.scalar(select(CrmOportunidade.id).where(CrmOportunidade.etapa_id == eid,
                                                                    CrmOportunidade.situacao == "aberta").limit(1))
            if em_uso:
                raise HTTPException(409, f"A etapa “{e.nome}” tem oportunidades em aberto: mova-as antes de tirá-la do funil.")
            e.ativo = False
    ctx.auditar("crm.funil.alterar", "crm_etapa", descricao=" → ".join(f"{d.nome} {d.probabilidade}%" for d in dados if d.ativo))
    ctx.db.commit()
    return [EtapaOut.model_validate(e) for e in service.etapas(ctx.db, ctx.tenant_id, so_ativas=False)]


@router.put("/motivos", response_model=list[MotivoOut])
def salvar_motivos(dados: list[MotivoIn], ctx: Ctx):
    if not any(d.ativo for d in dados):
        raise HTTPException(400, "Deixe pelo menos um motivo de perda ativo.")
    existentes = {m.id: m for m in ctx.db.scalars(select(CrmMotivoPerda).where(CrmMotivoPerda.tenant_id == ctx.tenant_id))}
    vistos = set()
    for i, d in enumerate(dados):
        m = existentes.get(d.id) if d.id else None
        if m is None:
            m = CrmMotivoPerda(tenant_id=ctx.tenant_id)
            ctx.db.add(m)
        m.nome, m.ativo, m.ordem = d.nome.strip(), d.ativo, i
        if m.id:
            vistos.add(m.id)
    for mid, m in existentes.items():
        if mid not in vistos:
            m.ativo = False  # nunca apaga: oportunidades perdidas apontam para ele
    ctx.auditar("crm.motivos.alterar", "crm_motivo_perda", descricao=", ".join(d.nome for d in dados if d.ativo))
    ctx.db.commit()
    return [MotivoOut.model_validate(m) for m in ctx.db.scalars(select(CrmMotivoPerda).where(
        CrmMotivoPerda.tenant_id == ctx.tenant_id).order_by(CrmMotivoPerda.ordem, CrmMotivoPerda.id))]


# ================================================================================================ prospects
def _prospect_out(ctx, t: Tomador) -> ProspectOut:
    nomes = _usuarios(ctx)
    return ProspectOut.model_validate(t).model_copy(update={
        "prospect_responsavel_nome": nomes.get(t.prospect_responsavel_id or 0),
        "convertido_por_nome": nomes.get(t.convertido_por_id or 0)})


def _dados(dados: ProspectIn) -> tuple[dict, dict]:
    from app.modules.rpa_nfse.routes import _dados_tomador

    comercial = {k: getattr(dados, k) for k in ("prospect_origem", "prospect_responsavel_id", "prospect_segmento")}
    cad = _dados_tomador(dados)
    for k in comercial:
        cad.pop(k, None)
    return cad, comercial


def _resumos(ctx, tomadores: list[Tomador], hoje: date) -> list[ProspectResumo]:
    etapas = service.etapas(ctx.db, ctx.tenant_id, so_ativas=False)
    ordem = {e.id: e.ordem for e in etapas}
    prob = {e.id: e.probabilidade for e in etapas}
    ids = [t.id for t in tomadores]
    ops: dict[int, list[CrmOportunidade]] = {}
    if ids:
        for o in ctx.db.scalars(select(CrmOportunidade).where(CrmOportunidade.tomador_id.in_(ids))):
            ops.setdefault(o.tomador_id, []).append(o)
        pend = {}
        for a in ctx.db.scalars(select(CrmAtividade).where(CrmAtividade.tomador_id.in_(ids), CrmAtividade.feita.is_(False))
                                .order_by(CrmAtividade.data)):
            pend.setdefault(a.tomador_id, a)
        ultima_ativ = dict(ctx.db.execute(select(CrmAtividade.tomador_id, func.max(CrmAtividade.data))
                                          .where(CrmAtividade.tomador_id.in_(ids)).group_by(CrmAtividade.tomador_id)).all())
    else:
        pend, ultima_ativ = {}, {}
    nomes = _usuarios(ctx)
    saida = []
    for t in tomadores:
        todas = ops.get(t.id, [])
        abertas = [o for o in todas if o.situacao == "aberta"]
        fechadas = [o for o in todas if o.situacao != "aberta"]
        principal = service.principal(abertas, ordem)
        valor = sum((o.valor_estimado or ZERO for o in abertas), ZERO)
        pond = sum(((o.valor_estimado or ZERO) * prob.get(o.etapa_id or 0, 0) / 100 for o in abertas), ZERO).quantize(Decimal("0.01"))
        # próxima ação: a mais próxima entre as das oportunidades abertas e as atividades pendentes
        acoes = [(o.proxima_acao_data, o.proxima_acao) for o in abertas if o.proxima_acao and o.proxima_acao_data]
        if (a := pend.get(t.id)) is not None:
            acoes.append((a.data, a.assunto))
        acoes.sort(key=lambda x: x[0])
        prox = acoes[0] if acoes else (None, next((o.proxima_acao for o in abertas if o.proxima_acao), None))
        marcos = [d for d in [*(o.ultima_movimentacao or o.aberta_em for o in todas), ultima_ativ.get(t.id), t.prospect_desde] if d]
        parado = (hoje - max(marcos)).days if marcos and t.eh_prospect else None
        saida.append(ProspectResumo(
            id=t.id, nome=t.nome, tipo=t.tipo, cpf_cnpj=t.cpf_cnpj, email=next(iter(t.emails or []), None),
            telefone=t.telefone, cidade=t.cidade, uf=t.uf, eh_prospect=t.eh_prospect, ativo=t.ativo,
            origem=t.prospect_origem, segmento=t.prospect_segmento, responsavel_id=t.prospect_responsavel_id,
            responsavel_nome=nomes.get(t.prospect_responsavel_id or 0), prospect_desde=t.prospect_desde,
            convertido_em=t.convertido_em, estagio=service.estagio(abertas, fechadas, ordem, t),
            oportunidade_principal_id=principal.id if principal else None, oportunidades_abertas=len(abertas),
            oportunidades_total=len(todas), valor_aberto=valor, ponderado=pond, proxima_acao=prox[1],
            proxima_acao_data=prox[0], atrasada=bool(prox[0] and prox[0] < hoje), dias_parado=parado))
    return saida


@router.get("/prospects", response_model=list[ProspectResumo])
def listar_prospects(
    ctx: Ctx, q: str | None = None, situacao: str = Query("prospects", pattern="^(prospects|convertidos|todos)$"),
    responsavel_id: int | None = None, origem: str | None = None, estagio: str | None = None,
    de: date | None = None, ate: date | None = None, inativos: bool = False,
):
    """Prospects (e, em "convertidos"/"todos", os que viraram cliente — no período, se houver de/até). Tudo numa
    lista só: a tela pagina, e o kanban usa a mesma resposta."""
    conv = Tomador.convertido_em.is_not(None)
    if de and ate:
        conv = Tomador.convertido_em.between(de, ate)
    cond = {"prospects": Tomador.eh_prospect.is_(True), "convertidos": conv,
            "todos": or_(Tomador.eh_prospect.is_(True), conv)}[situacao]
    sel = select(Tomador).where(Tomador.tenant_id == ctx.tenant_id, cond)
    if not inativos:
        sel = sel.where(or_(Tomador.ativo.is_(True), Tomador.eh_prospect.is_(False)))
    if q:
        dig = so_digitos(q)
        conds = [Tomador.nome.ilike(f"%{q}%")]
        if dig:
            conds.append(Tomador.cpf_cnpj.like(f"%{dig}%"))
        sel = sel.where(or_(*conds))
    if responsavel_id:
        sel = sel.where(Tomador.prospect_responsavel_id == responsavel_id)
    if origem:
        sel = sel.where(Tomador.prospect_origem.is_(None) if origem == "nao_informada" else Tomador.prospect_origem == origem)
    itens = _resumos(ctx, list(ctx.db.scalars(sel.order_by(Tomador.nome))), date.today())
    if estagio:
        itens = [x for x in itens if x.estagio == estagio]
    ctx.db.commit()
    return itens


@router.post("/prospects", response_model=ProspectOut, status_code=201)
def criar_prospect(dados: ProspectIn, ctx: Ctx):
    from app.modules.rpa_nfse.routes import _validar_tomador

    _validar_tomador(dados)
    _usuario_valido(ctx, dados.prospect_responsavel_id)
    if dados.cpf_cnpj and (ja := ctx.db.scalar(select(Tomador).where(Tomador.tenant_id == ctx.tenant_id,
                                                                      Tomador.cpf_cnpj == dados.cpf_cnpj))):
        if ja.eh_prospect:
            raise HTTPException(409, f"{ja.nome} já é um prospect (Comercial › Prospects).")
        raise HTTPException(409, f"{ja.nome} já é cliente: crie uma oportunidade para ele em vez de um prospect.")
    cad, comercial = _dados(dados)
    t = Tomador(tenant_id=ctx.tenant_id, **cad, **comercial, eh_prospect=True, prospect_desde=date.today())
    ctx.db.add(t)
    try:
        ctx.db.flush()
    except IntegrityError:
        raise HTTPException(409, "Já existe um cadastro com este CPF/CNPJ.") from None
    service.evento(ctx.db, ctx.tenant_id, t.id, "criado", "Prospect cadastrado.", ctx.usuario.id)
    ctx.auditar("crm.prospect.criar", "tomador", t.id, descricao=t.nome, depois=audit.snapshot(t))
    ctx.db.commit()
    return _prospect_out(ctx, t)


@router.get("/prospects/{tid}", response_model=ProspectOut)
def ler_prospect(tid: int, ctx: Ctx):
    """Ficha comercial: prospect, ex-prospect ou cliente com oportunidades (o cadastro de cliente só é lido aqui)."""
    t = _tomador(ctx, tid)
    if not t.eh_prospect and t.convertido_em is None and not ctx.pode("clientes.ver"):
        raise HTTPException(404, "Prospect não encontrado.")
    return _prospect_out(ctx, t)


@router.put("/prospects/{tid}", response_model=ProspectOut)
def salvar_prospect(tid: int, dados: ProspectIn, ctx: Ctx):
    from app.modules.rpa_nfse.routes import _validar_tomador

    t = _tomador(ctx, tid)
    _validar_tomador(dados)
    _usuario_valido(ctx, dados.prospect_responsavel_id)
    cad, comercial = _dados(dados)
    antes = audit.snapshot(t)
    if t.eh_prospect:  # depois de convertido, o cadastro é editado em Cadastros › Clientes; aqui só o comercial
        for k, v in cad.items():
            setattr(t, k, v)
    for k, v in comercial.items():
        setattr(t, k, v)
    try:
        ctx.db.flush()
    except IntegrityError:
        raise HTTPException(409, "Já existe um cadastro com este CPF/CNPJ.") from None
    a, d = audit.diff(antes, audit.snapshot(t))
    ctx.auditar("crm.prospect.alterar", "tomador", t.id, descricao=t.nome, antes=a, depois=d)
    ctx.db.commit()
    return _prospect_out(ctx, t)


@router.delete("/prospects/{tid}", response_model=Mensagem)
def excluir_prospect(tid: int, ctx: Ctx):
    """Só prospect sem oportunidade (nada do funil é apagado: com histórico, inative)."""
    from app.modules.faturamento import exclusao

    t = _tomador(ctx, tid)
    if not t.eh_prospect:
        raise HTTPException(409, f"{t.nome} é cliente: a exclusão é em Cadastros › Clientes.")
    if ctx.db.scalar(select(CrmOportunidade.id).where(CrmOportunidade.tomador_id == t.id).limit(1)):
        raise HTTPException(409, f"{t.nome} tem oportunidades: o histórico comercial não é apagado. Inative o prospect.")
    ctx.auditar("crm.prospect.excluir", "tomador", t.id, descricao=t.nome, antes=audit.snapshot(t))
    ctx.db.query(CrmAtividade).filter(CrmAtividade.tomador_id == t.id).delete(synchronize_session=False)
    ctx.db.query(CrmEvento).filter(CrmEvento.tomador_id == t.id).delete(synchronize_session=False)
    arquivos = exclusao.excluir_cliente(ctx.db, t)
    ctx.db.commit()
    exclusao.apagar_arquivos(arquivos)
    return Mensagem(mensagem="Prospect excluído.")


@router.post("/prospects/{tid}/ativo", response_model=ProspectOut)
def ativar_prospect(tid: int, ctx: Ctx, ativo: bool = True):
    t = _tomador(ctx, tid)
    if not t.eh_prospect:
        raise HTTPException(409, f"{t.nome} é cliente.")
    t.ativo = ativo
    ctx.auditar("crm.prospect.ativar" if ativo else "crm.prospect.inativar", "tomador", t.id, descricao=t.nome)
    ctx.db.commit()
    return _prospect_out(ctx, t)


@router.post("/prospects/{tid}/converter", response_model=ProspectOut)
def converter(tid: int, ctx: Ctx, dados: ConverterIn | None = None):
    """"Virou cliente": sai de Prospects e passa a aparecer em Cadastros › Clientes e em tudo de cliente."""
    t = _tomador(ctx, tid)
    try:
        service.converter(ctx.db, t, ctx.usuario.id, (dados.data if dados else None))
    except service.RegraCrm as e:
        _erro(e)
    ctx.auditar("crm.prospect.converter", "tomador", t.id, descricao=f"{t.nome} convertido em cliente")
    ctx.db.commit()
    if _no_admin_mayacorp():
        from app.controle import cadastro

        cadastro.ligar_todos()
    return _prospect_out(ctx, t)


def _no_admin_mayacorp() -> bool:
    from app.modules.rpa_nfse.routes import _no_admin_mayacorp as no_admin

    return no_admin()


@router.post("/prospects/{tid}/voltar-a-prospect", response_model=ProspectOut)
def voltar_a_prospect(tid: int, ctx: Ctx):
    """Cliente nunca volta a prospect sem querer: só o administrador, e só sem contrato, fatura ou nota."""
    if not ctx.usuario.administrador:
        raise HTTPException(403, "Só o administrador pode voltar um cliente a prospect.")
    t = _tomador(ctx, tid)
    try:
        service.voltar_a_prospect(ctx.db, t, ctx.usuario.id)
    except service.RegraCrm as e:
        _erro(e)
    ctx.auditar("crm.prospect.voltar", "tomador", t.id, descricao=f"{t.nome} voltou a ser prospect")
    ctx.db.commit()
    return _prospect_out(ctx, t)


@router.get("/prospects/{tid}/linha-do-tempo", response_model=list[EventoOut])
def linha_do_tempo(tid: int, ctx: Ctx):
    t = _tomador(ctx, tid)
    nomes = _usuarios(ctx)
    titulos = dict(ctx.db.execute(select(CrmOportunidade.id, CrmOportunidade.titulo).where(CrmOportunidade.tomador_id == t.id)).all())
    eventos = [EventoOut(quando=e.quando, tipo=e.tipo, texto=e.texto, usuario_nome=nomes.get(e.usuario_id or 0),
                         oportunidade_id=e.oportunidade_id, oportunidade_titulo=titulos.get(e.oportunidade_id or 0))
               for e in ctx.db.scalars(select(CrmEvento).where(CrmEvento.tomador_id == t.id))]
    return sorted(eventos, key=lambda e: e.quando, reverse=True)


# ================================================================================================ oportunidades
def _op(ctx, oid: int) -> CrmOportunidade:
    o = ctx.db.get(CrmOportunidade, oid)
    if not o or o.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Oportunidade não encontrada.")
    return o


def _ops_out(ctx, ops: list[CrmOportunidade]) -> list[OportunidadeOut]:
    from app.modules.faturamento.models import AreaAtuacao, StatusTarefa, Tarefa

    etapas = {e.id: e for e in service.etapas(ctx.db, ctx.tenant_id, so_ativas=False)}
    nomes = _usuarios(ctx)
    tids = {o.tomador_id for o in ops}
    toms = {t.id: t for t in ctx.db.scalars(select(Tomador).where(Tomador.id.in_(tids)))} if tids else {}
    areas = {a.id: a.nome for a in ctx.db.scalars(select(AreaAtuacao).where(AreaAtuacao.tenant_id == ctx.tenant_id))}
    motivos = {m.id: m.nome for m in ctx.db.scalars(select(CrmMotivoPerda).where(CrmMotivoPerda.tenant_id == ctx.tenant_id))}
    tarefas = {x.id: x.status for x in ctx.db.scalars(select(Tarefa).where(Tarefa.id.in_([o.tarefa_id for o in ops if o.tarefa_id])))} \
        if any(o.tarefa_id for o in ops) else {}
    oids = [o.id for o in ops]
    props = dict(ctx.db.execute(select(CrmProposta.oportunidade_id, func.count()).where(CrmProposta.oportunidade_id.in_(oids))
                                .group_by(CrmProposta.oportunidade_id)).all()) if oids else {}
    hoje = date.today()
    saida = []
    for o in ops:
        e = etapas.get(o.etapa_id or 0)
        prob = e.probabilidade if e and o.situacao == "aberta" else (100 if o.situacao == "ganha" else 0)
        t = toms.get(o.tomador_id)
        saida.append(OportunidadeOut.model_validate(o).model_copy(update={
            "tomador_nome": t.nome if t else "", "eh_prospect": bool(t and t.eh_prospect),
            "area_nome": areas.get(o.area_id or 0), "etapa_nome": e.nome if e else None, "etapa_cor": e.cor if e else None,
            "probabilidade": prob, "ponderado": ((o.valor_estimado or ZERO) * prob / 100).quantize(Decimal("0.01")),
            "responsavel_nome": nomes.get(o.responsavel_id or 0), "motivo_perda_nome": motivos.get(o.motivo_perda_id or 0),
            "proxima_acao_feita": tarefas.get(o.tarefa_id or 0) == StatusTarefa.concluida,
            "dias_parada": (hoje - (o.ultima_movimentacao or o.aberta_em)).days if o.situacao == "aberta" else None,
            "propostas": props.get(o.id, 0)}))
    return saida


@router.get("/oportunidades", response_model=list[OportunidadeOut])
def listar_oportunidades(
    ctx: Ctx, situacao: str | None = Query(None, pattern="^(aberta|ganha|perdida)$"), etapa_id: int | None = None,
    responsavel_id: int | None = None, area_id: int | None = None, origem: str | None = None, tomador_id: int | None = None,
    q: str | None = None, de: date | None = None, ate: date | None = None,
):
    """`de`/`ate`: abertas no período, ou encerradas (ganhas/perdidas) no período quando a situação é ganha/perdida."""
    sel = select(CrmOportunidade).where(CrmOportunidade.tenant_id == ctx.tenant_id)
    for col, v in ((CrmOportunidade.situacao, situacao), (CrmOportunidade.etapa_id, etapa_id),
                   (CrmOportunidade.responsavel_id, responsavel_id), (CrmOportunidade.area_id, area_id),
                   (CrmOportunidade.origem, origem), (CrmOportunidade.tomador_id, tomador_id)):
        if v:
            sel = sel.where(col == v)
    if q:
        sel = sel.where(or_(CrmOportunidade.titulo.ilike(f"%{q}%"),
                            CrmOportunidade.tomador_id.in_(select(Tomador.id).where(Tomador.nome.ilike(f"%{q}%")))))
    if de and ate:
        col = CrmOportunidade.fechada_em if situacao in ("ganha", "perdida") else CrmOportunidade.aberta_em
        sel = sel.where(col.between(de, ate))
    ops = list(ctx.db.scalars(sel.order_by(CrmOportunidade.id.desc())))
    saida = _ops_out(ctx, ops)
    ctx.db.commit()
    return saida


@router.get("/clientes/{tid}/oportunidades", response_model=list[OportunidadeOut])
def oportunidades_do_cliente(tid: int, ctx: Ctx):
    """Histórico comercial na ficha do cliente (aba Oportunidades)."""
    _tomador(ctx, tid)
    return _ops_out(ctx, list(ctx.db.scalars(select(CrmOportunidade).where(CrmOportunidade.tomador_id == tid)
                                             .order_by(CrmOportunidade.id.desc()))))


def _validar_op(ctx, dados: OportunidadeIn) -> CrmEtapa:
    from app.modules.faturamento.models import AreaAtuacao

    _tomador(ctx, dados.tomador_id)
    _usuario_valido(ctx, dados.responsavel_id)
    if dados.area_id and not ((a := ctx.db.get(AreaAtuacao, dados.area_id)) and a.tenant_id == ctx.tenant_id):
        raise HTTPException(400, "Área de atuação não encontrada.")
    etapas = service.etapas(ctx.db, ctx.tenant_id)
    if dados.etapa_id:
        e = next((x for x in etapas if x.id == dados.etapa_id), None)
        if e is None:
            raise HTTPException(400, "Etapa não encontrada.")
        return e
    return etapas[0]


@router.post("/oportunidades", response_model=OportunidadeOut, status_code=201)
def criar_oportunidade(dados: OportunidadeIn, ctx: Ctx):
    etapa = _validar_op(ctx, dados)
    t = _tomador(ctx, dados.tomador_id)
    hoje = date.today()
    o = CrmOportunidade(tenant_id=ctx.tenant_id, **dados.model_dump(exclude={"etapa_id", "aberta_em"}), etapa_id=etapa.id,
                        aberta_em=dados.aberta_em or hoje, entrou_etapa_em=hoje, ultima_movimentacao=hoje,
                        criado_por_id=ctx.usuario.id)
    o.responsavel_id = o.responsavel_id or t.prospect_responsavel_id or ctx.usuario.id
    o.origem = o.origem or t.prospect_origem
    ctx.db.add(o)
    ctx.db.flush()
    service.sincronizar_tarefa(ctx.db, o, t.nome, ctx.usuario.id)
    service.evento(ctx.db, ctx.tenant_id, t.id, "criada", f"Oportunidade criada: {o.titulo} ({etapa.nome}).", ctx.usuario.id, o.id)
    ctx.auditar("crm.oportunidade.criar", "crm_oportunidade", o.id, descricao=f"{t.nome}: {o.titulo}")
    ctx.db.commit()
    return _ops_out(ctx, [o])[0]


@router.get("/oportunidades/{oid}", response_model=OportunidadeOut)
def ler_oportunidade(oid: int, ctx: Ctx):
    return _ops_out(ctx, [_op(ctx, oid)])[0]


@router.put("/oportunidades/{oid}", response_model=OportunidadeOut)
def alterar_oportunidade(oid: int, dados: OportunidadeIn, ctx: Ctx):
    o = _op(ctx, oid)
    etapa = _validar_op(ctx, dados)
    if dados.tomador_id != o.tomador_id:
        raise HTTPException(400, "A oportunidade não muda de prospect/cliente.")
    antes = audit.snapshot(o)
    acao_antes = (o.proxima_acao, o.proxima_acao_data, o.responsavel_id)
    for k, v in dados.model_dump(exclude={"etapa_id", "tomador_id", "aberta_em"}).items():
        setattr(o, k, v)
    if dados.aberta_em:
        o.aberta_em = dados.aberta_em
    if o.situacao == "aberta" and dados.etapa_id and etapa.id != o.etapa_id:
        service.mover(ctx.db, o, etapa, ctx.usuario.id)
    if (o.proxima_acao, o.proxima_acao_data, o.responsavel_id) != acao_antes:
        o.ultima_movimentacao = date.today()
        if o.proxima_acao:
            service.evento(ctx.db, ctx.tenant_id, o.tomador_id, "proxima_acao",
                           f"Próxima ação: {o.proxima_acao}" + (f" em {o.proxima_acao_data:%d/%m/%Y}" if o.proxima_acao_data else ""),
                           ctx.usuario.id, o.id)
    service.sincronizar_tarefa(ctx.db, o, _tomador(ctx, o.tomador_id).nome, ctx.usuario.id)
    a, d = audit.diff(antes, audit.snapshot(o))
    ctx.auditar("crm.oportunidade.alterar", "crm_oportunidade", o.id, descricao=o.titulo, antes=a, depois=d)
    ctx.db.commit()
    return _ops_out(ctx, [o])[0]


@router.post("/oportunidades/{oid}/mover", response_model=OportunidadeOut)
def mover(oid: int, dados: MoverIn, ctx: Ctx):
    o = _op(ctx, oid)
    e = ctx.db.get(CrmEtapa, dados.etapa_id)
    if not e or e.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Etapa não encontrada.")
    try:
        if service.mover(ctx.db, o, e, ctx.usuario.id):
            ctx.auditar("crm.oportunidade.etapa", "crm_oportunidade", o.id, descricao=f"{o.titulo} → {e.nome}")
    except service.RegraCrm as ex:
        _erro(ex)
    ctx.db.commit()
    return _ops_out(ctx, [o])[0]


@router.post("/oportunidades/{oid}/ganhar", response_model=OportunidadeOut)
def ganhar(oid: int, dados: GanharIn, ctx: Ctx):
    """Ganha: registra data e valor fechado. Prospect: com `converter`, vira cliente agora (exige a permissão de
    converter). Não cria contrato, caso nem cobrança sozinho: isso é `criar-caso`, se o usuário quiser."""
    o = _op(ctx, oid)
    t = _tomador(ctx, o.tomador_id)
    if dados.converter and t.eh_prospect and not ctx.pode("crm_prospects.converter"):
        raise HTTPException(403, "Seu perfil de acesso não permite converter prospects em clientes.")
    try:
        service.ganhar(ctx.db, o, ctx.usuario.id, dados.valor_fechado, dados.data)
        if dados.converter and t.eh_prospect:
            service.converter(ctx.db, t, ctx.usuario.id, como=f" ao ganhar “{o.titulo}”")
            ctx.auditar("crm.prospect.converter", "tomador", t.id, descricao=f"{t.nome} convertido em cliente")
    except service.RegraCrm as e:
        _erro(e)
    ctx.auditar("crm.oportunidade.ganhar", "crm_oportunidade", o.id, descricao=f"{o.titulo}: {o.valor_fechado}")
    ctx.db.commit()
    if dados.converter and _no_admin_mayacorp():
        from app.controle import cadastro

        cadastro.ligar_todos()
    return _ops_out(ctx, [o])[0]


@router.post("/oportunidades/{oid}/perder", response_model=OportunidadeOut)
def perder(oid: int, dados: PerderIn, ctx: Ctx):
    o = _op(ctx, oid)
    motivo = ctx.db.get(CrmMotivoPerda, dados.motivo_id) if dados.motivo_id else None
    try:
        service.perder(ctx.db, o, ctx.usuario.id, motivo, (dados.observacao or "").strip() or None, dados.data)
    except service.RegraCrm as e:
        _erro(e)
    ctx.auditar("crm.oportunidade.perder", "crm_oportunidade", o.id, descricao=f"{o.titulo}: {motivo.nome}")
    ctx.db.commit()
    return _ops_out(ctx, [o])[0]


@router.post("/oportunidades/{oid}/reabrir", response_model=OportunidadeOut)
def reabrir(oid: int, ctx: Ctx):
    o = _op(ctx, oid)
    try:
        service.reabrir(ctx.db, o, ctx.usuario.id)
    except service.RegraCrm as e:
        _erro(e)
    service.sincronizar_tarefa(ctx.db, o, _tomador(ctx, o.tomador_id).nome, ctx.usuario.id)
    ctx.auditar("crm.oportunidade.reabrir", "crm_oportunidade", o.id, descricao=o.titulo)
    ctx.db.commit()
    return _ops_out(ctx, [o])[0]


@router.post("/oportunidades/{oid}/criar-caso", response_model=OportunidadeOut)
def criar_caso(oid: int, dados: CriarCasoIn, ctx: Ctx):
    """Oportunidade ganha de um cliente: abre o caso com o título e a área (e o contrato: novo, com a figura do
    contrato; o único do cliente, sem ela). Passa pelas mesmas rotas e validações do faturamento. Não cobra nada."""
    from app.modules.faturamento import routes as fat
    from app.modules.faturamento import service as fat_service
    from app.modules.faturamento.models import ConfigFaturamento, Contrato
    from app.modules.faturamento.schemas import CasoIn, ContratoIn

    o = _op(ctx, oid)
    t = _tomador(ctx, o.tomador_id)
    if o.situacao != "ganha":
        raise HTTPException(400, "Só a oportunidade ganha vira caso.")
    if t.eh_prospect:
        raise HTTPException(409, "Converta o prospect em cliente antes de abrir o caso.")
    if o.caso_id:
        raise HTTPException(409, "Esta oportunidade já virou caso.")
    if not ctx.pode("casos.editar"):
        raise HTTPException(403, "Seu perfil de acesso não permite criar casos.")
    cfg = ctx.db.scalar(select(ConfigFaturamento).where(ConfigFaturamento.tenant_id == ctx.tenant_id))
    usa_contrato = cfg.usa_contrato if cfg is not None else True
    if dados.contrato_id:
        contrato = ctx.db.get(Contrato, dados.contrato_id)
        if not contrato or contrato.tenant_id != ctx.tenant_id or contrato.tomador_id != t.id:
            raise HTTPException(404, "Contrato não encontrado.")
        contrato_id = contrato.id
    elif usa_contrato:
        if not ctx.pode("contratos.editar"):
            raise HTTPException(403, "Seu perfil de acesso não permite criar contratos.")
        contrato_id = fat.criar_contrato(ContratoIn(tomador_id=t.id, nome=(dados.nome_contrato or o.titulo)[:200],
                                                    objeto=o.descricao, data_inicio=date.today()), ctx).id
    else:
        contrato_id = fat_service.contrato_do_cliente(ctx.db, ctx.tenant_id, t.id, criar=True).id
        ctx.db.commit()
    caso = fat.criar_caso(contrato_id, CasoIn(titulo=o.titulo[:250], descricao=o.descricao, area_id=o.area_id,
                                              responsavel_id=o.responsavel_id, tipo_caso=dados.tipo_caso,
                                              valor_estimado=o.valor_fechado), ctx)
    o = _op(ctx, oid)
    o.contrato_id, o.caso_id = contrato_id, caso.id
    service.evento(ctx.db, ctx.tenant_id, t.id, "caso", f"Caso #{caso.numero} aberto a partir da oportunidade.", ctx.usuario.id, o.id)
    ctx.auditar("crm.oportunidade.caso", "crm_oportunidade", o.id, descricao=f"{o.titulo} → caso #{caso.numero}")
    ctx.db.commit()
    return _ops_out(ctx, [o])[0]


# ================================================================================================ atividades
def _ativ_out(ctx, itens: list[CrmAtividade]) -> list[AtividadeOut]:
    nomes = _usuarios(ctx)
    tids = {a.tomador_id for a in itens}
    toms = {t.id: t for t in ctx.db.scalars(select(Tomador).where(Tomador.id.in_(tids)))} if tids else {}
    oids = {a.oportunidade_id for a in itens if a.oportunidade_id}
    tit = dict(ctx.db.execute(select(CrmOportunidade.id, CrmOportunidade.titulo).where(CrmOportunidade.id.in_(oids))).all()) if oids else {}
    hoje = date.today()
    return [AtividadeOut.model_validate(a).model_copy(update={
        "tomador_nome": toms[a.tomador_id].nome if a.tomador_id in toms else "",
        "eh_prospect": bool(a.tomador_id in toms and toms[a.tomador_id].eh_prospect),
        "oportunidade_titulo": tit.get(a.oportunidade_id or 0), "responsavel_nome": nomes.get(a.responsavel_id or 0),
        "atrasada": not a.feita and a.data < hoje}) for a in itens]


@router.get("/atividades", response_model=list[AtividadeOut])
def listar_atividades(ctx: Ctx, tomador_id: int | None = None, oportunidade_id: int | None = None,
                      responsavel_id: int | None = None, pendentes: bool | None = None):
    sel = select(CrmAtividade).where(CrmAtividade.tenant_id == ctx.tenant_id)
    for col, v in ((CrmAtividade.tomador_id, tomador_id), (CrmAtividade.oportunidade_id, oportunidade_id),
                   (CrmAtividade.responsavel_id, responsavel_id)):
        if v:
            sel = sel.where(col == v)
    if pendentes is not None:
        sel = sel.where(CrmAtividade.feita.is_(not pendentes))
    return _ativ_out(ctx, list(ctx.db.scalars(sel.order_by(CrmAtividade.data.desc(), CrmAtividade.id.desc()).limit(500))))


def _validar_ativ(ctx, dados: AtividadeIn) -> None:
    _tomador(ctx, dados.tomador_id)
    _usuario_valido(ctx, dados.responsavel_id)
    if dados.oportunidade_id:
        o = _op(ctx, dados.oportunidade_id)
        if o.tomador_id != dados.tomador_id:
            raise HTTPException(400, "A oportunidade é de outro prospect/cliente.")
    if dados.tipo == "reuniao":
        if not dados.hora_inicio or not dados.hora_fim:
            raise HTTPException(400, "Reunião precisa de início e fim.")
        if dados.hora_fim <= dados.hora_inicio:
            raise HTTPException(400, "O fim da reunião deve ser depois do início.")


def _tocar(ctx, a: CrmAtividade) -> None:
    """Atividade registrada conta como movimento da oportunidade (sai de "parada")."""
    if a.oportunidade_id and (o := ctx.db.get(CrmOportunidade, a.oportunidade_id)) and o.situacao == "aberta":
        o.ultima_movimentacao = max(o.ultima_movimentacao or a.data, min(a.data, date.today()))


@router.post("/atividades", response_model=AtividadeOut, status_code=201)
def criar_atividade(dados: AtividadeIn, ctx: Ctx):
    _validar_ativ(ctx, dados)
    a = CrmAtividade(tenant_id=ctx.tenant_id, **dados.model_dump(), criado_por_id=ctx.usuario.id)
    a.responsavel_id = a.responsavel_id or ctx.usuario.id
    if a.tipo == "nota":
        a.feita = True
    if a.feita:
        a.feita_em = agora()
    ctx.db.add(a)
    ctx.db.flush()
    _tocar(ctx, a)
    service.evento(ctx.db, ctx.tenant_id, a.tomador_id, "atividade",
                   f"{TIPOS_ATIVIDADE[a.tipo]}: {a.assunto}" + ("" if a.feita else f" (para {a.data:%d/%m/%Y})"),
                   ctx.usuario.id, a.oportunidade_id)
    ctx.auditar("crm.atividade.criar", "crm_atividade", a.id, descricao=a.assunto)
    ctx.db.commit()
    return _ativ_out(ctx, [a])[0]


@router.put("/atividades/{aid}", response_model=AtividadeOut)
def alterar_atividade(aid: int, dados: AtividadeIn, ctx: Ctx):
    a = ctx.db.get(CrmAtividade, aid)
    if not a or a.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Atividade não encontrada.")
    _validar_ativ(ctx, dados)
    feita_antes = a.feita
    for k, v in dados.model_dump().items():
        setattr(a, k, v)
    if a.feita and not feita_antes:
        a.feita_em = agora()
    if not a.feita:
        a.feita_em = None
    _tocar(ctx, a)
    ctx.auditar("crm.atividade.alterar", "crm_atividade", a.id, descricao=a.assunto)
    ctx.db.commit()
    return _ativ_out(ctx, [a])[0]


@router.post("/atividades/{aid}/concluir", response_model=AtividadeOut)
def concluir_atividade(aid: int, dados: ConcluirIn, ctx: Ctx):
    a = ctx.db.get(CrmAtividade, aid)
    if not a or a.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Atividade não encontrada.")
    if a.feita:
        raise HTTPException(400, "A atividade já está concluída.")
    a.feita, a.feita_em = True, agora()
    if dados.resultado:
        a.resultado = dados.resultado
    _tocar(ctx, a)
    service.evento(ctx.db, ctx.tenant_id, a.tomador_id, "atividade_concluida",
                   f"Concluída: {a.assunto}" + (f" — {a.resultado}" if a.resultado else ""), ctx.usuario.id, a.oportunidade_id)
    ctx.auditar("crm.atividade.concluir", "crm_atividade", a.id, descricao=a.assunto)
    ctx.db.commit()
    return _ativ_out(ctx, [a])[0]


# ================================================================================================ "Hoje"
@router.get("/hoje")
def hoje(ctx: Ctx, todos: bool = False, dias_parada: int = Query(service.DIAS_PARADA, ge=1, le=365)):
    """Minhas próximas ações (atrasadas, hoje, nesta semana) e oportunidades paradas. `todos` = da equipe."""
    h = date.today()
    fim_semana = h + timedelta(days=7)
    eu = None if todos else ctx.usuario.id
    sel = select(CrmOportunidade).where(CrmOportunidade.tenant_id == ctx.tenant_id, CrmOportunidade.situacao == "aberta")
    if eu:
        sel = sel.where(CrmOportunidade.responsavel_id == eu)
    abertas = _ops_out(ctx, list(ctx.db.scalars(sel)))
    acoes = [{"tipo": "proxima_acao", "id": o.id, "data": o.proxima_acao_data, "texto": o.proxima_acao,
              "tomador_id": o.tomador_id, "tomador_nome": o.tomador_nome, "eh_prospect": o.eh_prospect,
              "oportunidade_id": o.id, "oportunidade_titulo": o.titulo, "responsavel_nome": o.responsavel_nome}
             for o in abertas if o.proxima_acao and o.proxima_acao_data and not o.proxima_acao_feita]
    sel_a = select(CrmAtividade).where(CrmAtividade.tenant_id == ctx.tenant_id, CrmAtividade.feita.is_(False),
                                       CrmAtividade.data <= fim_semana)
    if eu:
        sel_a = sel_a.where(CrmAtividade.responsavel_id == eu)
    for a in _ativ_out(ctx, list(ctx.db.scalars(sel_a))):
        acoes.append({"tipo": a.tipo, "id": a.id, "data": a.data, "texto": a.assunto, "hora": a.hora_inicio,
                      "tomador_id": a.tomador_id, "tomador_nome": a.tomador_nome, "eh_prospect": a.eh_prospect,
                      "oportunidade_id": a.oportunidade_id, "oportunidade_titulo": a.oportunidade_titulo,
                      "responsavel_nome": a.responsavel_nome})
    acoes.sort(key=lambda x: (x["data"], x.get("hora") or ""))
    sem_acao = [o for o in abertas if not o.proxima_acao]
    paradas = sorted([o for o in abertas if (o.dias_parada or 0) > dias_parada], key=lambda o: -(o.dias_parada or 0))
    ctx.db.commit()
    return {
        "atrasadas": [x for x in acoes if x["data"] < h],
        "hoje": [x for x in acoes if x["data"] == h],
        "semana": [x for x in acoes if h < x["data"] <= fim_semana],
        "paradas": paradas, "sem_proxima_acao": sem_acao, "dias_parada": dias_parada,
        "abertas": len(abertas), "valor_aberto": sum((o.valor_estimado for o in abertas), ZERO),
        "ponderado": sum((o.ponderado for o in abertas), ZERO),
    }


# ================================================================================================ indicadores
def _periodo(preset, de, ate) -> tuple[date, date]:
    try:
        return service.periodo(preset, de, ate)
    except service.RegraCrm as e:
        _erro(e)


@router.get("/indicadores")
def indicadores(ctx: Ctx, preset: str | None = Query(None, pattern="^(mes|mes_anterior|trimestre|semestre|ano|12m|personalizado)$"),
                de: date | None = None, ate: date | None = None, responsavel_id: int | None = None,
                area_id: int | None = None, origem: str | None = None):
    ini, fim = _periodo(preset, de, ate)
    r = service.indicadores(ctx.db, ctx.tenant_id, ini, fim, service.Filtros(responsavel_id, area_id, origem))
    ctx.db.commit()
    return r


@router.get("/indicadores/excel")
def indicadores_excel(ctx: Ctx, preset: str | None = None, de: date | None = None, ate: date | None = None,
                      responsavel_id: int | None = None, area_id: int | None = None, origem: str | None = None):
    ini, fim = _periodo(preset, de, ate)
    r = service.indicadores(ctx.db, ctx.tenant_id, ini, fim, service.Filtros(responsavel_id, area_id, origem))
    wb = Workbook()
    ws = wb.active
    ws.title = "Indicadores"
    negrito = Font(bold=True, color="FFFFFF")
    fundo = PatternFill("solid", fgColor="1E2D6B")
    ws.append([f"Comercial: {ini:%d/%m/%Y} a {fim:%d/%m/%Y} (comparado com {r['anterior_de']:%d/%m/%Y} a {r['anterior_ate']:%d/%m/%Y})"])
    ws.append([])
    ws.append(["Indicador", "No período", "Período anterior", "Variação %", "Como é calculado"])
    for c in ws[3]:
        c.font, c.fill = negrito, fundo
    rotulos = [
        ("prospects_novos", "Prospects novos", "prospects_novos"), ("convertidos", "Convertidos em cliente", "convertidos"),
        ("taxa_conversao_prospects", "Taxa de conversão de prospects (%)", "taxa_conversao_prospects"),
        ("tempo_medio_conversao", "Tempo médio até converter (dias)", "tempo_medio_conversao"),
        ("oportunidades_criadas", "Oportunidades criadas", "oportunidades_criadas"),
        ("ganhas", "Oportunidades ganhas", "ganhas"), ("valor_ganho", "Valor fechado (R$)", "ganhas"),
        ("perdidas", "Oportunidades perdidas", "perdidas"), ("valor_perdido", "Valor perdido (R$)", "perdidas"),
        ("abertas", "Em aberto (hoje)", "abertas"), ("valor_aberto", "Valor em aberto (R$)", "abertas"),
        ("ponderado", "Forecast ponderado (R$)", "abertas"), ("taxa_ganho", "Taxa de ganho (%)", "taxa_ganho"),
        ("ticket_medio", "Ticket médio (R$)", "ticket_medio"), ("ciclo_medio", "Ciclo médio até ganhar (dias)", "ciclo"),
        ("ciclo_mediano", "Ciclo mediano até ganhar (dias)", "ciclo"),
    ]

    def num(v):
        return float(v) if isinstance(v, Decimal) else v

    for k, rot, f in rotulos:
        ws.append([rot, num(r["atual"].get(k)), num(r["anterior"].get(k)), num(r["variacao"].get(k)), r["formulas"].get(f)])
    ws.column_dimensions["A"].width = 38
    ws.column_dimensions["E"].width = 90
    for titulo, linhas, cab, campos in (
        ("Evolução mensal", r["serie"], ["Mês", "Prospects novos", "Convertidos", "Ganhas", "Perdidas", "Valor ganho"],
         ["mes", "novos", "convertidos", "ganhas", "perdidas", "valor_ganho"]),
        ("Perdas por motivo", r["perdas_por_motivo"], ["Motivo", "Quantidade", "Valor"], ["nome", "qtd", "valor"]),
        ("Por origem", r["por_origem"], ["Origem", "Prospects novos", "Convertidos"], ["nome", "prospects", "convertidos"]),
        ("Funil (em aberto)", r["por_etapa"], ["Etapa", "Probabilidade %", "Quantidade", "Valor", "Ponderado"],
         ["nome", "probabilidade", "qtd", "valor", "ponderado"]),
        ("Por responsável", r["por_responsavel"], ["Responsável", "Em aberto", "Valor", "Ponderado"], ["nome", "qtd", "valor", "ponderado"]),
        ("Convertidos no período", r["convertidos_lista"], ["Cliente", "Convertido em", "Origem", "Responsável"],
         ["nome", "convertido_em", "origem", "responsavel"]),
        ("Ganhas no período", r["ganhas_lista"], ["Oportunidade", "Cliente", "Fechada em", "Valor fechado", "Responsável"],
         ["titulo", "cliente", "fechada_em", "valor_fechado", "responsavel"]),
    ):
        w = wb.create_sheet(titulo[:31])
        w.append(cab)
        for c in w[1]:
            c.font, c.fill = negrito, fundo
        for x in linhas:
            w.append([num(x.get(c)) if c != "origem" else ORIGENS.get(x.get(c) or "", x.get(c)) for c in campos])
        w.column_dimensions["A"].width = 36
    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(), media_type=XLSX,
                    headers={"Content-Disposition": f'attachment; filename="comercial-{ini:%Y%m%d}-{fim:%Y%m%d}.xlsx"'})


# ================================================================================================ propostas
def _proposta(ctx, pid: int) -> CrmProposta:
    p = ctx.db.get(CrmProposta, pid)
    if not p or p.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Proposta não encontrada.")
    return p


@router.get("/oportunidades/{oid}/propostas", response_model=list[PropostaOut])
def listar_propostas(oid: int, ctx: Ctx):
    _op(ctx, oid)
    return list(ctx.db.scalars(select(CrmProposta).where(CrmProposta.oportunidade_id == oid).order_by(CrmProposta.numero.desc())))


@router.get("/prospects/{tid}/propostas", response_model=list[PropostaOut])
def propostas_do_prospect(tid: int, ctx: Ctx):
    _tomador(ctx, tid)
    ids = select(CrmOportunidade.id).where(CrmOportunidade.tomador_id == tid)
    return list(ctx.db.scalars(select(CrmProposta).where(CrmProposta.oportunidade_id.in_(ids)).order_by(CrmProposta.numero.desc())))


@router.post("/oportunidades/{oid}/propostas", response_model=PropostaOut, status_code=201)
def criar_proposta(oid: int, dados: PropostaIn, ctx: Ctx):
    o = _op(ctx, oid)
    numero = (ctx.db.scalar(select(func.max(CrmProposta.numero)).where(CrmProposta.tenant_id == ctx.tenant_id)) or 0) + 1
    p = CrmProposta(tenant_id=ctx.tenant_id, numero=numero, oportunidade_id=o.id, **dados.model_dump(), criado_por_id=ctx.usuario.id)
    ctx.db.add(p)
    ctx.db.flush()
    o.ultima_movimentacao = date.today()
    service.evento(ctx.db, ctx.tenant_id, o.tomador_id, "proposta", f"Proposta nº {numero:04d} criada ({p.titulo}).", ctx.usuario.id, o.id)
    ctx.auditar("crm.proposta.criar", "crm_proposta", p.id, descricao=f"Nº {numero:04d} {p.titulo}")
    ctx.db.commit()
    return p


@router.put("/propostas/{pid}", response_model=PropostaOut)
def alterar_proposta(pid: int, dados: PropostaIn, ctx: Ctx):
    p = _proposta(ctx, pid)
    if p.status in ("aceita", "recusada"):
        raise HTTPException(409, "Proposta respondida não muda: crie uma nova versão.")
    for k, v in dados.model_dump().items():
        setattr(p, k, v)
    ctx.auditar("crm.proposta.alterar", "crm_proposta", p.id, descricao=f"Nº {p.numero:04d} {p.titulo}")
    ctx.db.commit()
    return p


def _pdf(ctx, p: CrmProposta) -> bytes:
    o = _op(ctx, p.oportunidade_id)
    return pdf_proposta.gerar(p, o, _tomador(ctx, o.tomador_id), ctx.db.get(Identidade, ctx.tenant_id))


@router.get("/propostas/{pid}/pdf")
def pdf(pid: int, ctx: Ctx):
    p = _proposta(ctx, pid)
    return Response(_pdf(ctx, p), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="proposta-{p.numero:04d}.pdf"'})


@router.post("/propostas/{pid}/status", response_model=PropostaOut)
def status_proposta(pid: int, dados: StatusPropostaIn, ctx: Ctx):
    """Aceita/recusada só registra a resposta: a oportunidade continua aberta até alguém ganhar ou perder."""
    p = _proposta(ctx, pid)
    o = _op(ctx, p.oportunidade_id)
    p.status = dados.status
    p.respondida_em = date.today() if dados.status in ("aceita", "recusada") else None
    o.ultima_movimentacao = date.today()
    service.evento(ctx.db, ctx.tenant_id, o.tomador_id, "proposta", f"Proposta nº {p.numero:04d}: {dados.status}.", ctx.usuario.id, o.id)
    ctx.auditar("crm.proposta.status", "crm_proposta", p.id, descricao=f"Nº {p.numero:04d}: {dados.status}")
    ctx.db.commit()
    return p


@router.post("/propostas/{pid}/enviar", response_model=PropostaOut)
def enviar_proposta(pid: int, dados: EnviarPropostaIn, ctx: Ctx):
    """Envia o PDF pelo e-mail do sistema (Configurações › Notificações e e-mail) e marca a proposta como enviada."""
    from app.core import email

    p = _proposta(ctx, pid)
    o = _op(ctx, p.oportunidade_id)
    t = _tomador(ctx, o.tomador_id)
    para = [e.strip().lower() for e in dados.para if "@" in e]
    if not para:
        raise HTTPException(400, "Informe ao menos um e-mail válido.")
    ident = ctx.db.get(Identidade, ctx.tenant_id)
    escritorio = ident.nome_exibicao if ident else "Escritório"
    assunto = dados.assunto or f"Proposta de honorários nº {p.numero:04d} — {escritorio}"
    corpo = dados.mensagem or (f"Prezados(as),\n\nSegue em anexo a nossa proposta de honorários para “{p.titulo}”."
                               + (f" Ela é válida até {p.validade:%d/%m/%Y}." if p.validade else "")
                               + f"\n\nFicamos à disposição.\n\n{escritorio}")
    try:
        email.enviar(para, assunto, corpo, anexos=[(f"Proposta {p.numero:04d} - {t.nome}.pdf"[:120], _pdf(ctx, p), "application/pdf")],
                     config=ctx.db.get(ConfigNotificacao, ctx.tenant_id))
    except Exception as e:  # SMTP fora do ar: a tela mostra, nada muda
        raise HTTPException(502, f"Não foi possível enviar o e-mail: {e}") from e
    if p.status == "rascunho":
        p.status = "enviada"
    p.enviada_em, p.enviada_para = agora(), ", ".join(para)[:500]
    o.ultima_movimentacao = date.today()
    service.evento(ctx.db, ctx.tenant_id, t.id, "proposta", f"Proposta nº {p.numero:04d} enviada para {', '.join(para)}.",
                   ctx.usuario.id, o.id)
    ctx.auditar("crm.proposta.enviar", "crm_proposta", p.id, descricao=f"Nº {p.numero:04d} para {', '.join(para)}")
    ctx.db.commit()
    return p
