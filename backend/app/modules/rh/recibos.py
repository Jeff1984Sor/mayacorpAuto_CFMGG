"""Recibo de pagamento do colaborador: PDF (reportlab) a partir do modelo de recibo e das verbas do mês.

O corpo do modelo é texto com marcadores ({nome}, {cpf}, {competencia}, {valor}...). Se o texto não traz
{tabela_pagamentos} e o modelo pede, a tabela das verbas com o TOTAL entra depois do texto. No fim vão o local e a
data por extenso e a linha de assinatura. O arquivo fica na pasta do escritório (`rh/recibos/<usuário>/`).
"""

import html
from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import tenancy
from app.core.models import Identidade, Usuario
from app.modules.rh import service, textos
from app.modules.rh.models import RhModeloRecibo, RhRecibo

CORPO_PADRAO = (
    "Eu, {nome}, {nacionalidade}, {profissao}, inscrito(a) no CPF sob o nº {cpf}, declaro que recebi de {escritorio} "
    "a importância de R$ {valor} ({total_extenso}), referente aos pagamentos da competência de {competencia}, "
    "conforme discriminado abaixo, dando plena e geral quitação."
)


def modelo_padrao(db: Session, tenant_id: int) -> RhModeloRecibo:
    """O modelo marcado como padrão; sem nenhum cadastrado, cria um (o escritório edita à vontade)."""
    m = db.scalar(select(RhModeloRecibo).where(RhModeloRecibo.tenant_id == tenant_id, RhModeloRecibo.ativo)
                  .order_by(RhModeloRecibo.padrao.desc(), RhModeloRecibo.id).limit(1))
    if not m:
        m = RhModeloRecibo(tenant_id=tenant_id, nome="Recibo de pagamento", titulo="RECIBO DE PAGAMENTO", corpo=CORPO_PADRAO,
                         incluir_tabela=True, padrao=True, ativo=True)
        db.add(m)
        db.flush()
    return m


def gerar_pdf(db: Session, u: Usuario, modelo: RhModeloRecibo, competencia: date, hoje: date | None = None) -> tuple[bytes, Decimal]:
    from io import BytesIO

    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    hoje = hoje or date.today()
    ctx, verbas, total = service.contexto(db, u, competencia, hoje)
    ident = db.get(Identidade, u.tenant_id)
    cfg = service.config(db, u.tenant_id)
    escuro = colors.HexColor("#222222")
    destaque = colors.HexColor((ident.cor_destaque or "#1E2D6B")[:7]) if ident and ident.cor_destaque else colors.HexColor("#1E2D6B")
    p = ParagraphStyle("p", fontName="Helvetica", fontSize=11, leading=16, textColor=escuro, alignment=TA_JUSTIFY)
    tit = ParagraphStyle("t", parent=p, fontName="Helvetica-Bold", fontSize=14, leading=18, alignment=TA_CENTER,
                         textColor=destaque, spaceAfter=14)
    centro = ParagraphStyle("c", parent=p, alignment=TA_CENTER)
    story = []

    if ident and ident.logo_path and Path(ident.logo_path).exists() and not ident.logo_path.lower().endswith(".svg"):
        try:
            logo = Image(ident.logo_path)
            ratio = logo.imageWidth / float(logo.imageHeight or 1)
            logo.drawHeight = 18 * mm
            logo.drawWidth = min(60 * mm, 18 * mm * ratio)
            story += [logo, Spacer(1, 8 * mm)]
        except Exception:  # noqa: BLE001 — logo ilegível não pode impedir o recibo
            pass
    story.append(Paragraph(html.escape(textos.renderizar(modelo.titulo, ctx)), tit))

    corpo = (modelo.corpo or "").replace("{{tabela_pagamentos}}", "{tabela_pagamentos}")
    partes = corpo.split("{tabela_pagamentos}")
    tem_marcador = len(partes) > 1

    def tabela():
        linhas = [[Paragraph(html.escape(n), p), Paragraph(f"R$ {textos.brl(v)}", p)] for n, v in verbas]
        linhas.append([Paragraph("<b>TOTAL</b>", p), Paragraph(f"<b>R$ {textos.brl(total)}</b>", p)])
        t = Table(linhas, colWidths=[120 * mm, 45 * mm])
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#999999")),
                               ("ALIGN", (1, 0), (1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                               ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#F7F8FC"))]))
        return [Spacer(1, 4 * mm), t, Spacer(1, 4 * mm)]

    contexto_sem_tabela = {**ctx, "tabela_pagamentos": ""}
    for i, parte in enumerate(partes):
        texto = textos.renderizar(parte, contexto_sem_tabela)
        for paragrafo in texto.replace("\r\n", "\n").split("\n\n"):
            if paragrafo.strip():
                story += [Paragraph(html.escape(paragrafo).replace("\n", "<br/>"), p), Spacer(1, 3 * mm)]
        if i < len(partes) - 1 and verbas:
            story += tabela()
    if (modelo.incluir_tabela and not tem_marcador) and verbas:
        story += tabela()

    local = cfg.cidade_documentos or ""
    story += [Spacer(1, 10 * mm), Paragraph(f"{html.escape(local) + ', ' if local else ''}{textos.data_extenso(hoje)}.", centro),
              Spacer(1, 22 * mm), Paragraph("_______________________________________________", centro),
              Paragraph(f"<b>{html.escape(ctx['nome'])}</b>", centro)]
    if ctx["cpf"]:
        story.append(Paragraph(f"CPF {html.escape(ctx['cpf'])}", centro))

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=22 * mm, rightMargin=22 * mm, topMargin=20 * mm, bottomMargin=20 * mm,
                            title=f"Recibo {competencia:%m/%Y} - {u.nome}", author=ident.nome_exibicao if ident else "")
    doc.build(story)
    return buf.getvalue(), total


def pasta(usuario_id: int) -> Path:
    p = tenancy.pasta_base() / "rh" / "recibos" / str(usuario_id)
    p.mkdir(parents=True, exist_ok=True)
    return p


def recibo_do_mes(db: Session, u: Usuario, competencia: date) -> RhRecibo | None:
    return db.scalar(select(RhRecibo).where(RhRecibo.usuario_id == u.id, RhRecibo.competencia == competencia.replace(day=1)))


def gerar(db: Session, u: Usuario, competencia: date, modelo: RhModeloRecibo | None, autor: Usuario | None) -> RhRecibo:
    """Gera (ou refaz) o PDF do recibo do mês. O assinado, se já houver, fica."""
    competencia = competencia.replace(day=1)
    modelo = modelo or modelo_padrao(db, u.tenant_id)
    conteudo, total = gerar_pdf(db, u, modelo, competencia)
    destino = pasta(u.id) / f"recibo_{competencia:%Y%m}.pdf"
    destino.write_bytes(conteudo)
    r = recibo_do_mes(db, u, competencia)
    if not r:
        r = RhRecibo(tenant_id=u.tenant_id, usuario_id=u.id, competencia=competencia, criado_por_id=autor.id if autor else None)
        db.add(r)
    r.valor, r.modelo_id, r.caminho = total, modelo.id, str(destino)
    r.descricao = f"Recibo de pagamento {competencia:%m/%Y}"
    db.flush()
    return r


def nome_arquivo(u: Usuario, r: RhRecibo, assinado: bool = False) -> str:
    base = "".join(ch for ch in u.nome if ch.isalnum() or ch in " -_").strip().replace(" ", "_")
    return f"recibo_{r.competencia:%Y-%m}_{base}{'_assinado' if assinado else ''}" + (
        Path(r.assinado_nome or "x.pdf").suffix if assinado else ".pdf")
