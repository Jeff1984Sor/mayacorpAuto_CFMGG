"""Ponto e jornada: o dia, o mês e o banco de horas são sempre calculados a partir das batidas (nada disso é gravado),
exceto no fechamento do mês, que guarda os totais e trava as batidas daquele mês.

Regras (as do RCA):
- previsto do dia = (saída − entrada − intervalo) da escala vigente, nos dias da semana da escala; ausência aprovada = 0;
- trabalhado = saída − entrada − (volta − saída para intervalo); hoje, com o dia em aberto, conta até agora;
- atraso = entrada depois do horário da escala além da tolerância;
- falta = dia útil que já passou sem nenhuma batida; dia de folga com batidas vira hora extra inteira;
- saldo do mês = trabalhado − previsto (só até hoje); extras = soma dos saldos positivos dos dias;
- banco de horas = saldos dos meses fechados + o mês corrente (se ainda não fechado).
"""

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from io import BytesIO
from xml.sax.saxutils import escape

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.models import Usuario
from app.modules.rh_ponto.comum import agora_local, hhmm
from app.modules.rh_ponto.models import (
    ROTULO_BATIDA,
    TIPOS_BATIDA,
    PontoAjuste,
    PontoBatida,
    PontoEscala,
    PontoEscalaUsuario,
    PontoFechamento,
)

ROTULO_STATUS = {"ok": "Normal", "atraso": "Atraso", "falta": "Falta", "incompleto": "Incompleto", "folga": "Folga",
                 "extra": "Trabalho em folga", "ausente": "Ausência", "sem_registro": "Sem registro", "futuro": ""}
DIAS_SEMANA = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


def competencia(ano: int, mes: int) -> str:
    if not (1 <= mes <= 12 and 2000 <= ano <= 2100):
        raise HTTPException(400, "Mês inválido.")
    return f"{ano:04d}-{mes:02d}"


def dias_do_mes(ano: int, mes: int) -> list[date]:
    d, out = date(ano, mes, 1), []
    while d.month == mes:
        out.append(d)
        d += timedelta(days=1)
    return out


def _min(t: time | None) -> int | None:
    return None if t is None else t.hour * 60 + t.minute


# ------------------------------------------------------------------ escala vigente e ausências
def escala_vigente(db: Session, usuario_id: int, dia: date, vinculos: list[PontoEscalaUsuario] | None = None) -> PontoEscala | None:
    if vinculos is None:
        vinculos = list(db.scalars(select(PontoEscalaUsuario).where(PontoEscalaUsuario.usuario_id == usuario_id)))
    validos = [v for v in vinculos if v.vigente_desde <= dia]
    if not validos:
        return None
    return db.get(PontoEscala, max(validos, key=lambda v: v.vigente_desde).escala_id)


def ausencias(db: Session, usuario_id: int, de: date, ate: date) -> dict[date, str]:
    """Dias de ausência aprovada (férias, licença...) do pacote rh_ausencias, quando ele existir. Nunca levanta."""
    try:
        from app.modules.rh_ausencias import models as am

        A = am.Ausencia  # noqa: N806
        filtro = (A.usuario_id == usuario_id, A.data_inicio <= ate, A.data_fim >= de)
    except Exception:  # noqa: BLE001 — sem o pacote de ausências (ou com outro formato), ninguém está ausente
        return {}
    out: dict[date, str] = {}
    for a in db.scalars(select(A).where(*filtro)):
        if str(getattr(a, "status", "")).lower() not in ("aprovada", "aprovado"):
            continue
        nome = getattr(getattr(a, "tipo", None), "nome", None) or "Ausência"
        d = max(a.data_inicio, de)
        while d <= min(a.data_fim, ate):
            out[d] = nome
            d += timedelta(days=1)
    return out


# ------------------------------------------------------------------ o dia e o mês
@dataclass
class Dia:
    data: date
    batidas: dict[str, time] = field(default_factory=dict)
    previsto: int = 0
    trabalhado: int = 0
    saldo: int = 0
    atraso: int = 0
    status: str = "ok"
    ausencia: str | None = None
    escala: str | None = None

    def saida(self) -> dict:
        return {
            "data": self.data, "dia_semana": DIAS_SEMANA[self.data.weekday()],
            **{t: (self.batidas[t].strftime("%H:%M") if t in self.batidas else None) for t in TIPOS_BATIDA},
            "previsto_min": self.previsto, "trabalhado_min": self.trabalhado, "saldo_min": self.saldo,
            "atraso_min": self.atraso, "status": self.status, "status_rotulo": self.ausencia or ROTULO_STATUS[self.status],
            "ausencia": self.ausencia, "escala": self.escala,
        }


def resumo_dia(dia: date, batidas: dict[str, time], escala: PontoEscala | None, ausencia: str | None,
               agora: datetime | None = None) -> Dia:
    agora = agora or agora_local()
    hj = agora.date()
    util = bool(escala and escala.trabalha_em(dia))
    d = Dia(data=dia, batidas=batidas, escala=escala.nome if escala else None, ausencia=ausencia)
    d.previsto = escala.minutos_dia if util else 0
    e, si, vi, s = (_min(batidas.get(t)) for t in TIPOS_BATIDA)
    if e is not None and s is not None:
        d.trabalhado = max(s - e - ((vi - si) if si is not None and vi is not None and vi > si else 0), 0)
    elif e is not None and dia == hj:
        ag = agora.hour * 60 + agora.minute
        pausa = (ag - si) if si is not None and vi is None else ((vi - si) if si is not None and vi is not None else 0)
        d.trabalhado = max(ag - e - pausa, 0)
    if e is not None and util:
        excesso = e - _min(escala.entrada)
        if excesso > escala.tolerancia_minutos:
            d.atraso = excesso

    if ausencia:
        d.status, d.previsto = "ausente", 0
    elif not util:
        d.status = "extra" if d.trabalhado else "folga"
    elif dia > hj:
        d.status = "futuro"
    elif e is None:
        d.status = "falta" if dia < hj else "sem_registro"
    elif s is None:
        d.status = "incompleto"
    elif d.atraso:
        d.status = "atraso"
    if d.status in ("folga", "futuro", "ausente"):
        d.saldo = d.trabalhado if d.status == "ausente" else 0
    elif d.status == "sem_registro" or (d.status == "incompleto" and dia == hj):
        d.saldo = 0  # o dia ainda está correndo
    else:
        d.saldo = d.trabalhado - d.previsto
    return d


def batidas_do_periodo(db: Session, usuario_id: int, de: date, ate: date) -> dict[date, dict[str, time]]:
    out: dict[date, dict[str, time]] = {}
    for b in db.scalars(select(PontoBatida).where(PontoBatida.usuario_id == usuario_id, PontoBatida.data >= de, PontoBatida.data <= ate)):
        out.setdefault(b.data, {})[b.tipo] = b.hora
    return out


def resumo_mes(db: Session, usuario_id: int, ano: int, mes: int, agora: datetime | None = None) -> dict:
    agora = agora or agora_local()
    dias = dias_do_mes(ano, mes)
    bat = batidas_do_periodo(db, usuario_id, dias[0], dias[-1])
    aus = ausencias(db, usuario_id, dias[0], dias[-1])
    vinculos = list(db.scalars(select(PontoEscalaUsuario).where(PontoEscalaUsuario.usuario_id == usuario_id)))
    cache: dict[int, PontoEscala | None] = {}
    lista = []
    for d in dias:
        validos = [v for v in vinculos if v.vigente_desde <= d]
        vid = max(validos, key=lambda v: v.vigente_desde).escala_id if validos else 0
        if vid not in cache:
            cache[vid] = db.get(PontoEscala, vid) if vid else None
        lista.append(resumo_dia(d, bat.get(d, {}), cache[vid], aus.get(d), agora))
    trabalhado = sum(x.trabalhado for x in lista)
    previsto = sum(x.previsto for x in lista if x.data <= agora.date())
    saldo = sum(x.saldo for x in lista)
    fech = db.scalar(select(PontoFechamento).where(PontoFechamento.usuario_id == usuario_id,
                                                   PontoFechamento.competencia == competencia(ano, mes)))
    return {
        "ano": ano, "mes": mes, "competencia": competencia(ano, mes),
        "dias": [x.saida() for x in lista],
        "previsto_min": previsto, "trabalhado_min": trabalhado, "saldo_min": saldo,
        "extras_min": sum(x.saldo for x in lista if x.saldo > 0),
        "faltas": sum(1 for x in lista if x.status == "falta"),
        "atrasos_min": sum(x.atraso for x in lista),
        "fechado": fech is not None, "fechado_em": fech.criado_em if fech else None,
    }


def banco_de_horas(db: Session, usuario_id: int, agora: datetime | None = None) -> int:
    """Minutos (com sinal): meses fechados + o mês corrente, se ainda aberto."""
    agora = agora or agora_local()
    fechados = db.scalar(select(func.coalesce(func.sum(PontoFechamento.saldo_min), 0))
                         .where(PontoFechamento.usuario_id == usuario_id)) or 0
    comp = competencia(agora.year, agora.month)
    if not db.scalar(select(PontoFechamento.id).where(PontoFechamento.usuario_id == usuario_id,
                                                      PontoFechamento.competencia == comp)):
        fechados += resumo_mes(db, usuario_id, agora.year, agora.month, agora)["saldo_min"]
    return int(fechados)


# ------------------------------------------------------------------ travas e gravação
def mes_fechado(db: Session, usuario_id: int, dia: date) -> bool:
    return bool(db.scalar(select(PontoFechamento.id).where(PontoFechamento.usuario_id == usuario_id,
                                                           PontoFechamento.competencia == competencia(dia.year, dia.month))))


def exigir_aberto(db: Session, usuario_id: int, dia: date) -> None:
    if mes_fechado(db, usuario_id, dia):
        raise HTTPException(409, f"O ponto de {dia:%m/%Y} já foi fechado. Peça ao RH para reabrir o mês.")


def proximo_tipo(db: Session, usuario_id: int, dia: date) -> str | None:
    feitos = set(db.scalars(select(PontoBatida.tipo).where(PontoBatida.usuario_id == usuario_id, PontoBatida.data == dia)))
    return next((t for t in TIPOS_BATIDA if t not in feitos), None)


def bater(db: Session, u: Usuario, ip: str | None, agora: datetime | None = None) -> PontoBatida:
    agora = agora or agora_local()
    dia = agora.date()
    exigir_aberto(db, u.id, dia)
    tipo = proximo_tipo(db, u.id, dia)
    if not tipo:
        raise HTTPException(409, "As quatro batidas de hoje já foram feitas. Para corrigir, peça um ajuste.")
    b = PontoBatida(tenant_id=u.tenant_id, usuario_id=u.id, data=dia, tipo=tipo, hora=agora.time().replace(second=0, microsecond=0),
               origem="web", ip=ip, criado_por_id=u.id)
    db.add(b)
    return b


def ler_hora(txt: str) -> time:
    try:
        h, m = str(txt).strip().split(":")[:2]
        return time(int(h), int(m))
    except (ValueError, TypeError):
        raise HTTPException(400, f"Horário inválido: {txt!r} (use HH:MM).") from None


def validar_registros(registros: list[dict]) -> list[dict]:
    """Os horários propostos, na ordem da sequência e sem voltar no tempo."""
    por_tipo: dict[str, time] = {}
    for r in registros:
        tipo = r.get("tipo")
        if tipo not in TIPOS_BATIDA:
            raise HTTPException(400, f"Tipo de batida inválido: {tipo!r}.")
        if r.get("hora"):
            por_tipo[tipo] = ler_hora(r["hora"])
    if not por_tipo:
        raise HTTPException(400, "Informe ao menos um horário.")
    horas = [por_tipo[t] for t in TIPOS_BATIDA if t in por_tipo]
    if horas != sorted(horas):
        raise HTTPException(400, "Os horários precisam estar em ordem: entrada, saída para intervalo, volta e saída.")
    return [{"tipo": t, "hora": por_tipo[t].strftime("%H:%M")} for t in TIPOS_BATIDA if t in por_tipo]


def aplicar_ajuste(db: Session, aj: PontoAjuste, quem: Usuario) -> None:
    """Troca as batidas do dia pelas propostas (origem "ajuste")."""
    exigir_aberto(db, aj.usuario_id, aj.data)
    for b in db.scalars(select(PontoBatida).where(PontoBatida.usuario_id == aj.usuario_id, PontoBatida.data == aj.data)):
        db.delete(b)
    db.flush()
    for r in aj.registros:
        db.add(PontoBatida(tenant_id=aj.tenant_id, usuario_id=aj.usuario_id, data=aj.data, tipo=r["tipo"],
                      hora=ler_hora(r["hora"]), origem="ajuste", criado_por_id=quem.id, observacao="Ajuste aprovado"))


def fechar_mes(db: Session, u: Usuario, ano: int, mes: int, quem: Usuario, agora: datetime | None = None
               ) -> PontoFechamento | None:
    comp = competencia(ano, mes)
    if db.scalar(select(PontoFechamento.id).where(PontoFechamento.usuario_id == u.id, PontoFechamento.competencia == comp)):
        return None
    r = resumo_mes(db, u.id, ano, mes, agora)
    f = PontoFechamento(tenant_id=u.tenant_id, usuario_id=u.id, competencia=comp, previsto_min=r["previsto_min"],
                        trabalhado_min=r["trabalhado_min"], saldo_min=r["saldo_min"], extras_min=r["extras_min"],
                        atrasos_min=r["atrasos_min"], faltas=r["faltas"], fechado_por_id=quem.id)
    db.add(f)
    return f


def batidas_do_mes(db: Session, tenant_id: int, ano: int, mes: int):
    return db.execute(
        select(PontoBatida, Usuario.nome).join(Usuario, Usuario.id == PontoBatida.usuario_id)
        .where(PontoBatida.tenant_id == tenant_id, PontoBatida.data >= date(ano, mes, 1), PontoBatida.data <= dias_do_mes(ano, mes)[-1])
        .order_by(Usuario.nome, PontoBatida.data, PontoBatida.hora)).all()


# ------------------------------------------------------------------ arquivos
def pdf_espelho(u: Usuario, r: dict, escritorio: str) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    ss = getSampleStyleSheet()
    p = ParagraphStyle("p", parent=ss["Normal"], fontSize=8)
    t = ParagraphStyle("t", parent=ss["Normal"], fontSize=13, fontName="Helvetica-Bold")
    cargo = u.cargo.nome if u.cargo else ""
    story = [Paragraph(f"Espelho de ponto · {r['mes']:02d}/{r['ano']}", t),
             Paragraph(f"<b>{escape(u.nome)}</b>{' · ' + escape(cargo) if cargo else ''} · {escape(escritorio)}", p), Spacer(1, 4 * mm)]
    linhas = [["Data", "Entrada", "Saída int.", "Volta int.", "Saída", "Trabalhado", "Previsto", "Situação"]]
    for d in r["dias"]:
        linhas.append([f"{d['data']:%d/%m} {d['dia_semana']}", *(d[x] or "--:--" for x in TIPOS_BATIDA),
                       hhmm(d["trabalhado_min"]), hhmm(d["previsto_min"]), d["status_rotulo"]])
    tb = Table(linhas, colWidths=[20 * mm, 17 * mm, 17 * mm, 17 * mm, 17 * mm, 20 * mm, 18 * mm, 42 * mm], repeatRows=1)
    tb.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 7.5), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E2D6B")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#DDDDDD")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F8FC")])]))
    story += [tb, Spacer(1, 5 * mm), Paragraph(
        f"Trabalhado: <b>{hhmm(r['trabalhado_min'])}</b> · Previsto: <b>{hhmm(r['previsto_min'])}</b> · "
        f"Saldo do mês: <b>{hhmm(r['saldo_min'], sinal=True)}</b> · Extras: <b>{hhmm(r['extras_min'])}</b> · "
        f"Faltas: <b>{r['faltas']}</b> · Atrasos: <b>{r['atrasos_min']} min</b>", p), Spacer(1, 16 * mm)]
    ass = Table([["_" * 42, "_" * 42], [u.nome, escritorio]], colWidths=[90 * mm, 90 * mm])
    ass.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 8), ("ALIGN", (0, 0), (-1, -1), "CENTER")]))
    story.append(ass)
    buf = BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm,
                      title=f"Espelho de ponto {r['mes']:02d}/{r['ano']}").build(story)
    return buf.getvalue()


def rotulo_batida(tipo: str) -> str:
    return ROTULO_BATIDA.get(tipo, tipo)
