"""Regras da avaliação de desempenho (as do RCA).

- Ciclo em rascunho → aberto: uma avaliação por colaborador ativo, com uma nota por competência do ciclo; o avaliador é
  o gestor da ficha do RH (sem gestor, fica vazio e quem avalia é o RH, que pode trocar o avaliador).
- Autoavaliação: só o avaliado, só com o ciclo aberto e enquanto aguarda autoavaliação. Enviar → aguardando gestor.
- Gestor: o avaliador (ou o RH) dá as notas e os textos; concluir calcula a nota final = média das notas do gestor.
- Concluída ou ciclo encerrado = travada. O avaliado só vê as notas e os comentários do gestor depois de concluída.
"""

from decimal import Decimal
from io import BytesIO
from xml.sax.saxutils import escape

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import agora
from app.core.models import Usuario
from app.modules.rh_ponto.comum import avisar, equipe, gestor_de
from app.modules.rh_ponto.desempenho.models import DesempAvaliacao, DesempCiclo, DesempCompetencia, DesempNota

ROTULO_STATUS = {"pendente_auto": "Aguardando autoavaliação", "pendente_gestor": "Aguardando gestor",
                 "concluida": "Concluída"}


def competencias_do_ciclo(db: Session, c: DesempCiclo) -> list[DesempCompetencia]:
    q = select(DesempCompetencia).where(DesempCompetencia.tenant_id == c.tenant_id, DesempCompetencia.ativo.is_(True))
    if c.competencia_ids:
        q = q.where(DesempCompetencia.id.in_(c.competencia_ids))
    return list(db.scalars(q.order_by(DesempCompetencia.nome)))


def abrir(db: Session, c: DesempCiclo) -> dict:
    if c.status != "rascunho":
        raise HTTPException(409, "Só um ciclo em rascunho pode ser aberto.")
    comps = competencias_do_ciclo(db, c)
    if not comps:
        raise HTTPException(400, "Cadastre ao menos uma competência ativa antes de abrir o ciclo.")
    if db.scalar(select(DesempCiclo.id).where(DesempCiclo.tenant_id == c.tenant_id,
                                                 DesempCiclo.status == "aberto", DesempCiclo.id != c.id)):
        raise HTTPException(409, "Já existe um ciclo aberto. Encerre-o antes de abrir outro.")
    sem_gestor, criadas = [], []
    for u in equipe(db, c.tenant_id):
        g = gestor_de(db, u.id)
        if g == u.id:
            g = None
        if g is None:
            sem_gestor.append(u.nome)
        av = db.scalar(select(DesempAvaliacao).where(DesempAvaliacao.ciclo_id == c.id, DesempAvaliacao.avaliado_id == u.id))
        if av:
            continue
        av = DesempAvaliacao(tenant_id=c.tenant_id, ciclo_id=c.id, avaliado_id=u.id, avaliador_id=g)
        av.notas = [DesempNota(tenant_id=c.tenant_id, competencia_id=k.id) for k in comps]
        db.add(av)
        criadas.append(u)
    c.status = "aberto"
    db.flush()
    return {"criadas": criadas, "sem_gestor": sem_gestor}


def travada(av: DesempAvaliacao) -> bool:
    return av.status == "concluida" or av.ciclo.status == "encerrado"


def _nota(v: int | None) -> int | None:
    if v in (None, 0):
        return None
    if not 1 <= int(v) <= 5:
        raise HTTPException(400, "As notas vão de 1 a 5.")
    return int(v)


def autoavaliar(db: Session, av: DesempAvaliacao, notas: list[dict], comentario: str | None, enviar: bool) -> None:
    if av.ciclo.status != "aberto" or av.status != "pendente_auto":
        raise HTTPException(409, "A autoavaliação desta avaliação não está aberta.")
    por_id = {n.id: n for n in av.notas}
    for x in notas:
        n = por_id.get(x.get("id"))
        if n is None:
            raise HTTPException(400, "Competência não pertence a esta avaliação.")
        n.nota_auto, n.comentario_auto = _nota(x.get("nota")), (x.get("comentario") or "")[:300] or None
    av.comentario_avaliado = (comentario or "").strip() or None
    if enviar:
        if any(n.nota_auto is None for n in av.notas):
            raise HTTPException(400, "Dê uma nota a todas as competências antes de enviar.")
        av.status, av.autoavaliada_em = "pendente_gestor", agora()


def avaliar_gestor(db: Session, av: DesempAvaliacao, dados: dict, concluir: bool) -> None:
    if travada(av):
        raise HTTPException(409, "Esta avaliação está concluída (ou o ciclo foi encerrado).")
    if av.ciclo.status != "aberto":
        raise HTTPException(409, "O ciclo desta avaliação não está aberto.")
    por_id = {n.id: n for n in av.notas}
    for x in dados.get("notas") or []:
        n = por_id.get(x.get("id"))
        if n is None:
            raise HTTPException(400, "Competência não pertence a esta avaliação.")
        n.nota_gestor, n.comentario_gestor = _nota(x.get("nota")), (x.get("comentario") or "")[:300] or None
    for campo in ("comentario_gestor", "pontos_fortes", "pontos_melhoria", "plano_desenvolvimento"):
        if campo in dados:
            setattr(av, campo, (dados[campo] or "").strip() or None)
    if concluir:
        notas = [n.nota_gestor for n in av.notas if n.nota_gestor]
        if len(notas) < len(av.notas):
            raise HTTPException(400, "Dê uma nota a todas as competências antes de concluir.")
        av.nota_final = (Decimal(sum(notas)) / Decimal(len(notas))).quantize(Decimal("0.01")) if notas else None
        av.status, av.concluida_em = "concluida", agora()


def avisar_abertura(db: Session, c: DesempCiclo, pessoas: list[Usuario]) -> None:
    for u in pessoas:
        avisar(db, c.tenant_id, [u.email], f"Ciclo de avaliação {c.nome} aberto",
               f"Olá, {u.nome}.\n\nO ciclo de avaliação de desempenho {c.nome} foi aberto. Faça a sua autoavaliação até "
               f"{c.prazo_auto:%d/%m/%Y} em Meu RH › Avaliação.")


def pdf(av: DesempAvaliacao, avaliado: str, avaliador: str | None, escritorio: str) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    ss = getSampleStyleSheet()
    p = ParagraphStyle("p", parent=ss["Normal"], fontSize=9)
    t = ParagraphStyle("t", parent=ss["Normal"], fontSize=13, fontName="Helvetica-Bold")
    story = [Paragraph(f"Avaliação de desempenho · {escape(av.ciclo.nome)}", t),
             Paragraph(f"<b>{escape(avaliado)}</b> · avaliado por {escape(avaliador or 'RH')} · {escape(escritorio)} · nota final "
                       f"<b>{av.nota_final if av.nota_final is not None else '-'}</b>", p), Spacer(1, 4 * mm)]
    linhas = [["Competência", "Auto", "Gestor", "Comentário do gestor"]]
    linhas += [[Paragraph(escape(n.competencia.nome), p), n.nota_auto or "-", n.nota_gestor or "-",
                Paragraph(escape(n.comentario_gestor or ""), p)] for n in av.notas]
    tb = Table(linhas, colWidths=[55 * mm, 15 * mm, 15 * mm, 95 * mm], repeatRows=1)
    tb.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 8), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E2D6B")),
                            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#DDDDDD"))]))
    story += [tb, Spacer(1, 4 * mm)]
    for rot, txt in (("Pontos fortes", av.pontos_fortes), ("Pontos de melhoria", av.pontos_melhoria),
                     ("Plano de desenvolvimento", av.plano_desenvolvimento), ("Comentário do avaliado", av.comentario_avaliado),
                     ("Comentário do gestor", av.comentario_gestor)):
        if txt:
            story += [Paragraph(f"<b>{rot}</b>", p), Paragraph(txt.replace("\n", "<br/>"), p), Spacer(1, 2 * mm)]
    buf = BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm,
                      title=f"Avaliação {av.ciclo.nome}").build(story)
    return buf.getvalue()
