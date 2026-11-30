"""Rotas do ponto: a tela do RH (/rh/ponto, permissão rh_ponto) e o "Meu ponto" de cada um (/rh/eu/ponto, livre).

O gestor direto (ficha do RH) também decide os ajustes da equipe dele, por /rh/eu/equipe/ajustes.
"""

from datetime import date, datetime, time

from fastapi import APIRouter, HTTPException, Query
from openpyxl import Workbook
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select

from app.core.db import agora
from app.core.deps import Contexto, Ctx
from app.core.models import Usuario
from app.core.schemas import Mensagem, Schema
from app.modules.rh_ponto import ponto
from app.modules.rh_ponto.comum import (
    arquivo,
    avisar,
    equipe,
    equipe_de,
    gestor_de,
    hhmm,
    hoje,
    nome_escritorio,
    obter,
    usuario_do_escritorio,
)
from app.modules.rh_ponto.models import (
    ORIGENS_BATIDA,
    ROTULO_BATIDA,
    TIPOS_BATIDA,
    PontoAjuste,
    PontoBatida,
    PontoEscala,
    PontoEscalaUsuario,
    PontoFechamento,
)

rh = APIRouter(prefix="/rh/ponto", tags=["RH · ponto"])
eu = APIRouter(prefix="/rh/eu", tags=["RH · ponto"])
TIPO = "^(entrada|saida_intervalo|volta_intervalo|saida)$"


# ================================================================ schemas
class EscalaIn(BaseModel):
    nome: str = Field(min_length=1, max_length=80)
    entrada: time
    saida: time
    intervalo_minutos: int = Field(60, ge=0, le=600)
    dias_semana: list[int] = Field(default_factory=lambda: [1, 2, 3, 4, 5])
    tolerancia_minutos: int = Field(10, ge=0, le=240)
    ativa: bool = True

    @field_validator("dias_semana")
    @classmethod
    def _dias(cls, v: list[int]) -> list[int]:
        v = sorted({d for d in v if 1 <= d <= 7})
        if not v:
            raise ValueError("Escolha ao menos um dia da semana.")
        return v


class EscalaOut(Schema):
    id: int
    nome: str
    entrada: time
    saida: time
    intervalo_minutos: int
    dias_semana: list[int]
    tolerancia_minutos: int
    ativa: bool
    minutos_dia: int
    minutos_semana: int
    colaboradores: int = 0


class VinculoIn(BaseModel):
    usuario_id: int
    escala_id: int
    vigente_desde: date


class VinculoOut(Schema):
    id: int
    usuario_id: int
    usuario: str
    escala_id: int
    escala: str
    vigente_desde: date
    vigente: bool


class BatidaIn(BaseModel):
    usuario_id: int
    data: date
    tipo: str = Field(pattern=TIPO)
    hora: str
    observacao: str | None = Field(None, max_length=200)


class BatidaOut(Schema):
    id: int
    usuario_id: int
    data: date
    tipo: str
    tipo_rotulo: str
    hora: str
    origem: str
    origem_rotulo: str
    ip: str | None
    observacao: str | None


class RegistroIn(BaseModel):
    tipo: str = Field(pattern=TIPO)
    hora: str | None = None


class AjusteIn(BaseModel):
    data: date
    registros: list[RegistroIn]
    justificativa: str = Field(min_length=3, max_length=2000)


class DecisaoIn(BaseModel):
    motivo: str | None = Field(None, max_length=255)


class AjusteOut(Schema):
    id: int
    usuario_id: int
    usuario: str
    data: date
    registros: list[dict]
    atuais: dict[str, str | None] = {}
    justificativa: str
    status: str
    decidido_por: str | None = None
    decidido_em: datetime | None
    motivo_decisao: str | None
    criado_em: datetime


class FechamentoIn(BaseModel):
    ano: int
    mes: int = Field(ge=1, le=12)
    usuario_ids: list[int] | None = None  # vazio = todos os colaboradores ativos


class FechamentoOut(Schema):
    id: int
    usuario_id: int
    usuario: str = ""
    competencia: str
    previsto_min: int
    trabalhado_min: int
    saldo_min: int
    extras_min: int
    atrasos_min: int
    faltas: int
    fechado_por: str | None = None
    criado_em: datetime


# ================================================================ ajudantes
def _nomes(ctx: Contexto, ids) -> dict[int, str]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return dict(ctx.db.execute(select(Usuario.id, Usuario.nome).where(Usuario.id.in_(ids))).all())


def _escala_out(ctx: Contexto, e: PontoEscala) -> EscalaOut:
    n = ctx.db.scalar(select(func.count(func.distinct(PontoEscalaUsuario.usuario_id))).where(PontoEscalaUsuario.escala_id == e.id)) or 0
    return EscalaOut(id=e.id, nome=e.nome, entrada=e.entrada, saida=e.saida, intervalo_minutos=e.intervalo_minutos,
                     dias_semana=sorted(e.dias), tolerancia_minutos=e.tolerancia_minutos, ativa=e.ativa,
                     minutos_dia=e.minutos_dia, minutos_semana=e.minutos_semana, colaboradores=n)


def _batida_out(b: PontoBatida) -> BatidaOut:
    return BatidaOut(id=b.id, usuario_id=b.usuario_id, data=b.data, tipo=b.tipo, tipo_rotulo=ROTULO_BATIDA[b.tipo],
                     hora=b.hora.strftime("%H:%M"), origem=b.origem, origem_rotulo=ORIGENS_BATIDA.get(b.origem, b.origem),
                     ip=b.ip, observacao=b.observacao)


def _ajustes_out(ctx: Contexto, ajustes: list[PontoAjuste]) -> list[AjusteOut]:
    nomes = _nomes(ctx, [a.usuario_id for a in ajustes] + [a.decidido_por_id for a in ajustes])
    out = []
    for a in ajustes:
        atuais = {t: None for t in TIPOS_BATIDA}
        for b in ctx.db.scalars(select(PontoBatida).where(PontoBatida.usuario_id == a.usuario_id, PontoBatida.data == a.data)):
            atuais[b.tipo] = b.hora.strftime("%H:%M")
        out.append(AjusteOut(id=a.id, usuario_id=a.usuario_id, usuario=nomes.get(a.usuario_id, "?"), data=a.data,
                             registros=a.registros, atuais=atuais, justificativa=a.justificativa, status=a.status,
                             decidido_por=nomes.get(a.decidido_por_id), decidido_em=a.decidido_em,
                             motivo_decisao=a.motivo_decisao, criado_em=a.criado_em))
    return out


def _mes(ano: int | None, mes: int | None) -> tuple[int, int]:
    h = hoje()
    ano, mes = ano or h.year, mes or h.month
    ponto.competencia(ano, mes)
    return ano, mes


def _decidir(ctx: Contexto, aj: PontoAjuste, aprovar: bool, motivo: str | None) -> PontoAjuste:
    if aj.status != "pendente":
        raise HTTPException(409, "Este ajuste já foi decidido.")
    if aj.usuario_id == ctx.usuario.id and not ctx.usuario.administrador:
        raise HTTPException(403, "Você não pode decidir o seu próprio ajuste.")
    if aprovar:
        ponto.aplicar_ajuste(ctx.db, aj, ctx.usuario)
    aj.status = "aprovado" if aprovar else "recusado"
    aj.decidido_por_id, aj.decidido_em, aj.motivo_decisao = ctx.usuario.id, agora(), (motivo or "").strip() or None
    ctx.auditar("aprovar" if aprovar else "recusar", "ponto_ajuste", aj.id,
                f"Ajuste de ponto de {aj.data:%d/%m/%Y} {'aprovado' if aprovar else 'recusado'}")
    ctx.db.commit()
    u = ctx.db.get(Usuario, aj.usuario_id)
    avisar(ctx.db, ctx.tenant_id, [u.email if u else None], f"Seu ajuste de ponto de {aj.data:%d/%m/%Y} foi "
           f"{'aprovado' if aprovar else 'recusado'}",
           f"Olá, {u.nome if u else ''}.\n\nO ajuste de ponto do dia {aj.data:%d/%m/%Y} foi "
           f"{'aprovado e as batidas do dia foram corrigidas' if aprovar else 'recusado'}."
           + (f"\n\nMotivo: {aj.motivo_decisao}" if aj.motivo_decisao else ""))
    return aj


# ================================================================ RH: hoje, escalas, vínculos
@rh.get("/hoje")
def painel_do_dia(ctx: Ctx):
    """Quem já bateu o ponto hoje, atrasos e quem ainda não registrou."""
    h = hoje()
    linhas = []
    for u in equipe(ctx.db, ctx.tenant_id):
        bat = ponto.batidas_do_periodo(ctx.db, u.id, h, h).get(h, {})
        esc = ponto.escala_vigente(ctx.db, u.id, h)
        aus = ponto.ausencias(ctx.db, u.id, h, h).get(h)
        d = ponto.resumo_dia(h, bat, esc, aus).saida()
        linhas.append({"usuario_id": u.id, "nome": u.nome, "cargo": u.cargo.nome if u.cargo else None, **d,
                       "banco_min": ponto.banco_de_horas(ctx.db, u.id)})
    pend = ctx.db.scalar(select(func.count(PontoAjuste.id)).where(PontoAjuste.tenant_id == ctx.tenant_id,
                                                                  PontoAjuste.status == "pendente")) or 0
    return {"data": h, "linhas": linhas, "bateram": sum(1 for x in linhas if x["entrada"]),
            "atrasados": sum(1 for x in linhas if x["atraso_min"]),
            "sem_registro": sum(1 for x in linhas if x["status"] == "sem_registro"), "ajustes_pendentes": pend}


@rh.get("/escalas", response_model=list[EscalaOut])
def listar_escalas(ctx: Ctx):
    es = ctx.db.scalars(select(PontoEscala).where(PontoEscala.tenant_id == ctx.tenant_id).order_by(PontoEscala.ativa.desc(), PontoEscala.nome))
    return [_escala_out(ctx, e) for e in es]


def _aplicar_escala(e: PontoEscala, d: EscalaIn) -> None:
    if (d.saida.hour * 60 + d.saida.minute) <= (d.entrada.hour * 60 + d.entrada.minute):
        raise HTTPException(400, "A saída precisa ser depois da entrada.")
    e.nome, e.entrada, e.saida = d.nome.strip(), d.entrada, d.saida
    e.intervalo_minutos, e.tolerancia_minutos, e.ativa = d.intervalo_minutos, d.tolerancia_minutos, d.ativa
    e.dias_semana = ",".join(str(x) for x in d.dias_semana)


@rh.post("/escalas", response_model=EscalaOut, status_code=201)
def criar_escala(dados: EscalaIn, ctx: Ctx):
    e = PontoEscala(tenant_id=ctx.tenant_id)
    _aplicar_escala(e, dados)
    ctx.db.add(e)
    ctx.db.flush()
    ctx.auditar("criar", "ponto_escala", e.id, f"Escala {e.nome}")
    ctx.db.commit()
    return _escala_out(ctx, e)


@rh.put("/escalas/{eid}", response_model=EscalaOut)
def alterar_escala(eid: int, dados: EscalaIn, ctx: Ctx):
    e = obter(ctx.db, ctx.tenant_id, PontoEscala, eid, "Escala")
    _aplicar_escala(e, dados)
    ctx.auditar("alterar", "ponto_escala", e.id, f"Escala {e.nome}")
    ctx.db.commit()
    return _escala_out(ctx, e)


@rh.delete("/escalas/{eid}", response_model=Mensagem)
def excluir_escala(eid: int, ctx: Ctx):
    e = obter(ctx.db, ctx.tenant_id, PontoEscala, eid, "Escala")
    if ctx.db.scalar(select(PontoEscalaUsuario.id).where(PontoEscalaUsuario.escala_id == e.id).limit(1)):
        e.ativa = False
        msg = "A escala já foi usada: ficou inativa (o histórico do ponto depende dela)."
    else:
        ctx.db.delete(e)
        msg = "Escala excluída."
    ctx.auditar("excluir", "ponto_escala", eid, msg)
    ctx.db.commit()
    return Mensagem(mensagem=msg)


@rh.get("/vinculos", response_model=list[VinculoOut])
def listar_vinculos(ctx: Ctx, usuario_id: int | None = None):
    q = select(PontoEscalaUsuario).where(PontoEscalaUsuario.tenant_id == ctx.tenant_id)
    if usuario_id:
        q = q.where(PontoEscalaUsuario.usuario_id == usuario_id)
    vs = list(ctx.db.scalars(q.order_by(PontoEscalaUsuario.vigente_desde.desc())))
    nomes = _nomes(ctx, [v.usuario_id for v in vs])
    escalas = {e.id: e.nome for e in ctx.db.scalars(select(PontoEscala).where(PontoEscala.tenant_id == ctx.tenant_id))}
    h = hoje()
    atual: dict[int, int] = {}
    for v in sorted(vs, key=lambda v: v.vigente_desde):
        if v.vigente_desde <= h:
            atual[v.usuario_id] = v.id
    out = [VinculoOut(id=v.id, usuario_id=v.usuario_id, usuario=nomes.get(v.usuario_id, "?"), escala_id=v.escala_id,
                      escala=escalas.get(v.escala_id, "?"), vigente_desde=v.vigente_desde, vigente=atual.get(v.usuario_id) == v.id)
           for v in vs]
    return sorted(out, key=lambda x: (x.usuario, -x.vigente_desde.toordinal()))


@rh.post("/vinculos", response_model=VinculoOut, status_code=201)
def vincular(dados: VinculoIn, ctx: Ctx):
    u = usuario_do_escritorio(ctx.db, ctx.tenant_id, dados.usuario_id)
    e = obter(ctx.db, ctx.tenant_id, PontoEscala, dados.escala_id, "Escala")
    if not e.ativa:
        raise HTTPException(400, "Esta escala está inativa.")
    v = ctx.db.scalar(select(PontoEscalaUsuario).where(PontoEscalaUsuario.usuario_id == u.id,
                                                  PontoEscalaUsuario.vigente_desde == dados.vigente_desde))
    if v:
        v.escala_id = e.id  # mesma data: troca a escala
    else:
        v = PontoEscalaUsuario(tenant_id=ctx.tenant_id, usuario_id=u.id, escala_id=e.id, vigente_desde=dados.vigente_desde)
        ctx.db.add(v)
    ctx.db.flush()
    ctx.auditar("alterar", "ponto_escala_usuario", v.id, f"{u.nome}: escala {e.nome} desde {dados.vigente_desde:%d/%m/%Y}")
    ctx.db.commit()
    return next(x for x in listar_vinculos(ctx, u.id) if x.id == v.id)


@rh.delete("/vinculos/{vid}", response_model=Mensagem)
def desvincular(vid: int, ctx: Ctx):
    v = obter(ctx.db, ctx.tenant_id, PontoEscalaUsuario, vid, "Vínculo")
    ctx.db.delete(v)
    ctx.auditar("excluir", "ponto_escala_usuario", vid, f"Vínculo de escala desde {v.vigente_desde:%d/%m/%Y}")
    ctx.db.commit()
    return Mensagem(mensagem="Vínculo removido.")


# ================================================================ RH: espelho, batidas, ajustes, fechamento
@rh.get("/espelho")
def espelho(ctx: Ctx, usuario_id: int, ano: int | None = None, mes: int | None = None):
    u = usuario_do_escritorio(ctx.db, ctx.tenant_id, usuario_id)
    ano, mes = _mes(ano, mes)
    r = ponto.resumo_mes(ctx.db, u.id, ano, mes)
    bat = ctx.db.scalars(select(PontoBatida).where(PontoBatida.usuario_id == u.id, PontoBatida.data >= date(ano, mes, 1),
                                              PontoBatida.data <= ponto.dias_do_mes(ano, mes)[-1]).order_by(PontoBatida.data, PontoBatida.hora))
    return {**r, "usuario_id": u.id, "nome": u.nome, "banco_min": ponto.banco_de_horas(ctx.db, u.id),
            "batidas": [_batida_out(b) for b in bat]}


@rh.get("/espelho/pdf")
def espelho_pdf(ctx: Ctx, usuario_id: int, ano: int | None = None, mes: int | None = None):
    u = usuario_do_escritorio(ctx.db, ctx.tenant_id, usuario_id)
    ano, mes = _mes(ano, mes)
    r = ponto.resumo_mes(ctx.db, u.id, ano, mes)
    pdf = ponto.pdf_espelho(u, r, nome_escritorio(ctx.db, ctx.tenant_id))
    return arquivo(pdf, f"espelho_{u.nome.split()[0]}_{ano}-{mes:02d}.pdf", "application/pdf")


@rh.post("/batidas", response_model=BatidaOut, status_code=201)
def lancar_batida(dados: BatidaIn, ctx: Ctx):
    """Batida lançada pelo RH (esquecimento, falha de acesso). Substitui a do mesmo tipo no dia."""
    u = usuario_do_escritorio(ctx.db, ctx.tenant_id, dados.usuario_id)
    ponto.exigir_aberto(ctx.db, u.id, dados.data)
    hora = ponto.ler_hora(dados.hora)
    b = ctx.db.scalar(select(PontoBatida).where(PontoBatida.usuario_id == u.id, PontoBatida.data == dados.data, PontoBatida.tipo == dados.tipo))
    if not b:
        b = PontoBatida(tenant_id=ctx.tenant_id, usuario_id=u.id, data=dados.data, tipo=dados.tipo)
        ctx.db.add(b)
    b.hora, b.origem, b.criado_por_id = hora, "manual", ctx.usuario.id
    b.observacao = (dados.observacao or "").strip() or None
    ctx.db.flush()
    ctx.auditar("alterar", "ponto_batida", b.id,
                f"{u.nome}: {ROTULO_BATIDA[b.tipo]} em {b.data:%d/%m/%Y} às {hora:%H:%M} (lançada pelo RH)")
    ctx.db.commit()
    return _batida_out(b)


@rh.delete("/batidas/{bid}", response_model=Mensagem)
def excluir_batida(bid: int, ctx: Ctx):
    b = obter(ctx.db, ctx.tenant_id, PontoBatida, bid, "Batida")
    ponto.exigir_aberto(ctx.db, b.usuario_id, b.data)
    ctx.auditar("excluir", "ponto_batida", b.id, f"{ROTULO_BATIDA[b.tipo]} de {b.data:%d/%m/%Y} às {b.hora:%H:%M}")
    ctx.db.delete(b)
    ctx.db.commit()
    return Mensagem(mensagem="Batida excluída.")


@rh.get("/ajustes", response_model=list[AjusteOut])
def listar_ajustes(ctx: Ctx, status: str | None = Query(None, pattern="^(pendente|aprovado|recusado)$"),
                   usuario_id: int | None = None):
    q = select(PontoAjuste).where(PontoAjuste.tenant_id == ctx.tenant_id)
    if status:
        q = q.where(PontoAjuste.status == status)
    if usuario_id:
        q = q.where(PontoAjuste.usuario_id == usuario_id)
    return _ajustes_out(ctx, list(ctx.db.scalars(q.order_by(PontoAjuste.criado_em.desc()).limit(300))))


@rh.post("/ajustes/{aid}/aprovar", response_model=AjusteOut)
def aprovar_ajuste(aid: int, ctx: Ctx, dados: DecisaoIn | None = None):
    aj = _decidir(ctx, obter(ctx.db, ctx.tenant_id, PontoAjuste, aid, "Ajuste"), True, dados.motivo if dados else None)
    return _ajustes_out(ctx, [aj])[0]


@rh.post("/ajustes/{aid}/recusar", response_model=AjusteOut)
def recusar_ajuste(aid: int, ctx: Ctx, dados: DecisaoIn | None = None):
    aj = _decidir(ctx, obter(ctx.db, ctx.tenant_id, PontoAjuste, aid, "Ajuste"), False, dados.motivo if dados else None)
    return _ajustes_out(ctx, [aj])[0]


@rh.get("/fechamentos", response_model=list[FechamentoOut])
def listar_fechamentos(ctx: Ctx, ano: int | None = None, mes: int | None = None, usuario_id: int | None = None):
    q = select(PontoFechamento).where(PontoFechamento.tenant_id == ctx.tenant_id)
    if ano and mes:
        q = q.where(PontoFechamento.competencia == ponto.competencia(ano, mes))
    if usuario_id:
        q = q.where(PontoFechamento.usuario_id == usuario_id)
    fs = list(ctx.db.scalars(q.order_by(PontoFechamento.competencia.desc()).limit(500)))
    nomes = _nomes(ctx, [f.usuario_id for f in fs] + [f.fechado_por_id for f in fs])
    out = [FechamentoOut.model_validate(f).model_copy(update={"usuario": nomes.get(f.usuario_id, "?"),
                                                               "fechado_por": nomes.get(f.fechado_por_id)})
           for f in fs]
    return sorted(out, key=lambda f: (f.competencia, f.usuario), reverse=False) if ano else out


@rh.post("/fechamentos")
def fechar(dados: FechamentoIn, ctx: Ctx):
    """Fecha o mês (só depois que ele terminou): grava os totais e trava as batidas e os ajustes daquele mês."""
    comp = ponto.competencia(dados.ano, dados.mes)
    if ponto.dias_do_mes(dados.ano, dados.mes)[-1] >= hoje():
        raise HTTPException(400, "Só dá para fechar um mês que já terminou.")
    pessoas = equipe(ctx.db, ctx.tenant_id)
    if dados.usuario_ids:
        pessoas = [u for u in pessoas if u.id in set(dados.usuario_ids)]
    pend = ctx.db.scalar(select(func.count(PontoAjuste.id)).where(
        PontoAjuste.tenant_id == ctx.tenant_id, PontoAjuste.status == "pendente",
        PontoAjuste.usuario_id.in_([u.id for u in pessoas] or [0]),
        PontoAjuste.data >= date(dados.ano, dados.mes, 1), PontoAjuste.data <= ponto.dias_do_mes(dados.ano, dados.mes)[-1]))
    if pend:
        raise HTTPException(409, f"Há {pend} ajuste(s) de ponto pendente(s) neste mês. Decida-os antes de fechar.")
    feitos = [f for u in pessoas if (f := ponto.fechar_mes(ctx.db, u, dados.ano, dados.mes, ctx.usuario))]
    ctx.auditar("fechar", "ponto_fechamento", None, f"Fechamento do ponto de {comp}: {len(feitos)} colaborador(es)")
    ctx.db.commit()
    return {"fechados": len(feitos), "ja_fechados": len(pessoas) - len(feitos), "competencia": comp}


@rh.delete("/fechamentos/{fid}", response_model=Mensagem)
def reabrir(fid: int, ctx: Ctx):
    f = obter(ctx.db, ctx.tenant_id, PontoFechamento, fid, "Fechamento")
    u = ctx.db.get(Usuario, f.usuario_id)
    ctx.auditar("reabrir", "ponto_fechamento", f.id, f"Ponto de {f.competencia} de {u.nome if u else '?'} reaberto",
                antes={"saldo_min": f.saldo_min, "trabalhado_min": f.trabalhado_min})
    ctx.db.delete(f)
    ctx.db.commit()
    return Mensagem(mensagem=f"Mês {f.competencia} reaberto.")


@rh.get("/banco-horas")
def banco_horas(ctx: Ctx):
    return [{"usuario_id": u.id, "nome": u.nome, "banco_min": ponto.banco_de_horas(ctx.db, u.id)}
            for u in equipe(ctx.db, ctx.tenant_id)]


@rh.get("/exportar")
def exportar(ctx: Ctx, ano: int | None = None, mes: int | None = None):
    ano, mes = _mes(ano, mes)
    wb = Workbook()
    ws = wb.active
    ws.title = "Resumo"
    ws.append(["Colaborador", "Previsto", "Trabalhado", "Saldo do mês", "Extras", "Faltas", "Atrasos (min)", "Fechado"])
    for u in equipe(ctx.db, ctx.tenant_id):
        r = ponto.resumo_mes(ctx.db, u.id, ano, mes)
        ws.append([u.nome, hhmm(r["previsto_min"]), hhmm(r["trabalhado_min"]), hhmm(r["saldo_min"], sinal=True),
                   hhmm(r["extras_min"]), r["faltas"], r["atrasos_min"], "Sim" if r["fechado"] else "Não"])
    ws2 = wb.create_sheet("Batidas")
    ws2.append(["Colaborador", "Data", "Tipo", "Horário", "Origem", "IP", "Observação"])
    for b, nome in ponto.batidas_do_mes(ctx.db, ctx.tenant_id, ano, mes):
        ws2.append([nome, b.data, ROTULO_BATIDA[b.tipo], b.hora.strftime("%H:%M"), ORIGENS_BATIDA.get(b.origem, b.origem),
                    b.ip or "", b.observacao or ""])
    for w in (ws, ws2):
        w.column_dimensions["A"].width = 34
    import io

    buf = io.BytesIO()
    wb.save(buf)
    return arquivo(buf.getvalue(), f"ponto_{ano}-{mes:02d}.xlsx")


# ================================================================ "Meu ponto" (o próprio usuário)
@eu.get("/ponto")
def meu_ponto(ctx: Ctx, ano: int | None = None, mes: int | None = None):
    u = ctx.usuario
    ano, mes = _mes(ano, mes)
    h = hoje()
    hoje_bat = ponto.batidas_do_periodo(ctx.db, u.id, h, h).get(h, {})
    proximo = ponto.proximo_tipo(ctx.db, u.id, h)
    esc = ponto.escala_vigente(ctx.db, u.id, h)
    return {
        "hoje": ponto.resumo_dia(h, hoje_bat, esc, ponto.ausencias(ctx.db, u.id, h, h).get(h)).saida(),
        "proximo": proximo, "proximo_rotulo": ROTULO_BATIDA.get(proximo or "", None),
        "escala": esc.nome if esc else None, "banco_min": ponto.banco_de_horas(ctx.db, u.id),
        "mes": ponto.resumo_mes(ctx.db, u.id, ano, mes),
        "ajustes": [a.model_dump() for a in _ajustes_out(ctx, list(ctx.db.scalars(
            select(PontoAjuste).where(PontoAjuste.usuario_id == u.id).order_by(PontoAjuste.criado_em.desc()).limit(10))))],
    }


@eu.post("/ponto/bater", response_model=BatidaOut, status_code=201)
def bater_ponto(ctx: Ctx):
    b = ponto.bater(ctx.db, ctx.usuario, ctx.ip)
    ctx.db.flush()
    ctx.auditar("bater_ponto", "ponto_batida", b.id, f"{ROTULO_BATIDA[b.tipo]} às {b.hora:%H:%M}")
    ctx.db.commit()
    return _batida_out(b)


@eu.get("/ponto/pdf")
def meu_espelho_pdf(ctx: Ctx, ano: int | None = None, mes: int | None = None):
    ano, mes = _mes(ano, mes)
    r = ponto.resumo_mes(ctx.db, ctx.usuario.id, ano, mes)
    return arquivo(ponto.pdf_espelho(ctx.usuario, r, nome_escritorio(ctx.db, ctx.tenant_id)),
                   f"meu_ponto_{ano}-{mes:02d}.pdf", "application/pdf")


@eu.post("/ponto/ajustes", response_model=AjusteOut, status_code=201)
def pedir_ajuste(dados: AjusteIn, ctx: Ctx):
    u = ctx.usuario
    if dados.data > hoje():
        raise HTTPException(400, "Não dá para pedir ajuste de um dia que ainda não chegou.")
    ponto.exigir_aberto(ctx.db, u.id, dados.data)
    if ctx.db.scalar(select(PontoAjuste.id).where(PontoAjuste.usuario_id == u.id, PontoAjuste.data == dados.data,
                                                  PontoAjuste.status == "pendente")):
        raise HTTPException(409, "Já existe um pedido de ajuste pendente para este dia.")
    regs = ponto.validar_registros([r.model_dump() for r in dados.registros])
    aj = PontoAjuste(tenant_id=ctx.tenant_id, usuario_id=u.id, data=dados.data, registros=regs,
                     justificativa=dados.justificativa.strip())
    ctx.db.add(aj)
    ctx.db.flush()
    ctx.auditar("criar", "ponto_ajuste", aj.id, f"Pedido de ajuste do ponto de {dados.data:%d/%m/%Y}")
    ctx.db.commit()
    if (g := gestor_de(ctx.db, u.id)) and (gu := ctx.db.get(Usuario, g)):
        avisar(ctx.db, ctx.tenant_id, [gu.email], f"{u.nome} pediu um ajuste de ponto",
               f"{u.nome} pediu para corrigir o ponto do dia {dados.data:%d/%m/%Y}.\n\nJustificativa: {aj.justificativa}\n\n"
               "Decida em Meu RH › Minha equipe ou em RH › Ponto.")
    return _ajustes_out(ctx, [aj])[0]


@eu.delete("/ponto/ajustes/{aid}", response_model=Mensagem)
def cancelar_ajuste(aid: int, ctx: Ctx):
    aj = obter(ctx.db, ctx.tenant_id, PontoAjuste, aid, "Ajuste")
    if aj.usuario_id != ctx.usuario.id:
        raise HTTPException(404, "Ajuste não encontrado.")
    if aj.status != "pendente":
        raise HTTPException(409, "Este ajuste já foi decidido.")
    ctx.db.delete(aj)
    ctx.db.commit()
    return Mensagem(mensagem="Pedido de ajuste cancelado.")


# ---------------------------------------------------------------- o gestor e a equipe dele
@eu.get("/equipe/ajustes", response_model=list[AjusteOut])
def ajustes_da_equipe(ctx: Ctx):
    ids = equipe_de(ctx.db, ctx.usuario.id)
    if not ids:
        return []
    q = select(PontoAjuste).where(PontoAjuste.usuario_id.in_(ids), PontoAjuste.status == "pendente")
    return _ajustes_out(ctx, list(ctx.db.scalars(q.order_by(PontoAjuste.data))))


def _da_minha_equipe(ctx: Contexto, aid: int) -> PontoAjuste:
    aj = obter(ctx.db, ctx.tenant_id, PontoAjuste, aid, "Ajuste")
    if aj.usuario_id not in equipe_de(ctx.db, ctx.usuario.id) and not ctx.pode("rh_ponto.aprovar"):
        raise HTTPException(403, "Só o gestor direto ou o RH decide este ajuste.")
    return aj


@eu.post("/equipe/ajustes/{aid}/aprovar", response_model=AjusteOut)
def gestor_aprova(aid: int, ctx: Ctx, dados: DecisaoIn | None = None):
    return _ajustes_out(ctx, [_decidir(ctx, _da_minha_equipe(ctx, aid), True, dados.motivo if dados else None)])[0]


@eu.post("/equipe/ajustes/{aid}/recusar", response_model=AjusteOut)
def gestor_recusa(aid: int, ctx: Ctx, dados: DecisaoIn | None = None):
    return _ajustes_out(ctx, [_decidir(ctx, _da_minha_equipe(ctx, aid), False, dados.motivo if dados else None)])[0]


@eu.get("/equipe/ponto")
def ponto_da_equipe(ctx: Ctx):
    """O dia de hoje de quem tem o usuário como gestor."""
    ids = equipe_de(ctx.db, ctx.usuario.id)
    h = hoje()
    out = []
    for u in equipe(ctx.db, ctx.tenant_id):
        if u.id in ids:
            bat = ponto.batidas_do_periodo(ctx.db, u.id, h, h).get(h, {})
            d = ponto.resumo_dia(h, bat, ponto.escala_vigente(ctx.db, u.id, h), None).saida()
            out.append({"usuario_id": u.id, "nome": u.nome, **d})
    return out
