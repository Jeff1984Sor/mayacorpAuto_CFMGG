"""PDF da proposta de honorários: identidade do escritório (logo, nome e cor de Configurações › Identidade), dados do
destinatário, escopo, forma de cobrança e valores, condições, validade e espaço para o aceite."""

from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.documentos import formatar_documento
from app.core.models import Identidade
from app.modules.crm.models import FORMAS_COBRANCA, CrmOportunidade, CrmProposta
from app.modules.rpa_nfse.models import Tomador

NAVY = colors.HexColor("#1E2D6B")
CINZA = colors.HexColor("#64748B")
FUNDO = colors.HexColor("#F7F8FC")


def moeda(v: Decimal | None) -> str:
    if v is None:
        return "—"
    return "R$ " + f"{Decimal(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _p(texto: str | None) -> str:
    return escape(texto or "").replace("\n", "<br/>")


def condicoes_de_cobranca(p: CrmProposta) -> list[tuple[str, str]]:
    """As linhas do quadro "Honorários" conforme a forma de cobrança."""
    linhas = [("Forma de cobrança", FORMAS_COBRANCA.get(p.forma_cobranca, p.forma_cobranca))]
    if p.forma_cobranca == "fixo":
        linhas.append(("Valor dos honorários", moeda(p.valor)))
    elif p.forma_cobranca == "mensal":
        linhas.append(("Valor mensal", moeda(p.valor)))
        if p.parcelas:
            linhas.append(("Prazo", f"{p.parcelas} meses (total {moeda(p.valor * p.parcelas)})"))
    elif p.forma_cobranca == "hora":
        linhas.append(("Valor da hora", moeda(p.valor_hora)))
        if p.horas_estimadas:
            linhas.append(("Horas estimadas", f"{p.horas_estimadas}".replace(".", ",")))
            if p.valor_hora:
                linhas.append(("Estimativa", moeda(p.valor_hora * p.horas_estimadas)))
    elif p.forma_cobranca == "exito":
        linhas.append(("Honorários de êxito", f"{p.percentual_exito or 0}% do proveito econômico".replace(".", ",")))
    elif p.forma_cobranca == "misto":
        linhas.append(("Parte fixa", moeda(p.valor)))
        linhas.append(("Honorários de êxito", f"{p.percentual_exito or 0}% do proveito econômico".replace(".", ",")))
    return linhas


def gerar(p: CrmProposta, op: CrmOportunidade, t: Tomador, identidade: Identidade | None) -> bytes:
    buf = BytesIO()
    destaque = colors.HexColor(identidade.cor_destaque) if identidade and identidade.cor_destaque else NAVY
    nome_escritorio = identidade.nome_exibicao if identidade else "Escritório"
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=40 * mm, bottomMargin=18 * mm,
                            title=f"Proposta {p.numero:04d} - {t.nome}", author=nome_escritorio)
    base = ParagraphStyle("base", fontName="Helvetica", fontSize=10, leading=14, textColor=colors.HexColor("#0F1729"))
    h2 = ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=12, textColor=destaque, spaceBefore=8, spaceAfter=4)
    peq = ParagraphStyle("peq", parent=base, fontSize=8.5, leading=11, textColor=CINZA)

    def cabecalho(c, _doc):
        w, h = A4
        c.saveState()
        c.setFillColor(destaque)
        c.rect(0, h - 30 * mm, w, 30 * mm, stroke=0, fill=1)
        x = 18 * mm
        if identidade and identidade.logo_path and Path(identidade.logo_path).exists():
            try:
                img = ImageReader(identidade.logo_path)
                iw, ih = img.getSize()
                alt = 14 * mm
                larg = min(alt * iw / ih, 45 * mm)
                c.drawImage(img, x, h - 22 * mm, larg, alt, mask="auto", preserveAspectRatio=True)
                x += larg + 6 * mm
            except Exception:  # logo corrompido não impede a proposta
                pass
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 14)
        c.drawString(x, h - 14 * mm, nome_escritorio[:50])
        c.setFont("Helvetica", 9)
        c.drawString(x, h - 20 * mm, "PROPOSTA DE HONORÁRIOS")
        c.setFont("Helvetica-Bold", 16)
        c.drawRightString(w - 18 * mm, h - 14 * mm, f"Nº {p.numero:04d}")
        c.setFont("Helvetica", 8.5)
        c.drawRightString(w - 18 * mm, h - 20 * mm, f"Emitida em {date.today():%d/%m/%Y}")
        c.setFillColor(CINZA)
        c.setFont("Helvetica", 7.5)
        c.drawCentredString(w / 2, 10 * mm, f"{nome_escritorio} · Proposta {p.numero:04d} · página {c.getPageNumber()}")
        c.restoreState()

    contato = next((x for x in (t.contatos or []) if x.get("principal")), (t.contatos or [None])[0] if t.contatos else None)
    dest = [f"<b>{_p(t.nome)}</b>"]
    if t.cpf_cnpj:
        dest.append(("CPF " if len(t.cpf_cnpj) == 11 else "CNPJ ") + formatar_documento(t.cpf_cnpj))
    if contato and contato.get("nome"):
        dest.append(f"A/C {_p(contato['nome'])}" + (f" · {_p(contato.get('cargo'))}" if contato.get("cargo") else ""))
    if t.cidade:
        dest.append(f"{_p(t.cidade)}{'/' + t.uf if t.uf else ''}")

    hist = [Paragraph("<br/>".join(dest), base), Spacer(1, 6 * mm),
            Paragraph(_p(p.titulo), ParagraphStyle("tit", parent=base, fontName="Helvetica-Bold", fontSize=15, leading=19)),
            Spacer(1, 2 * mm)]
    if op.titulo and op.titulo != p.titulo:
        hist.append(Paragraph(f"Referente a: {_p(op.titulo)}", peq))
    hist += [Paragraph("Escopo dos serviços", h2), Paragraph(_p(p.escopo), base), Paragraph("Honorários", h2)]
    tab = Table([[Paragraph(k, peq), Paragraph(f"<b>{_p(v)}</b>", base)] for k, v in condicoes_de_cobranca(p)],
                colWidths=[55 * mm, None])
    tab.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), FUNDO), ("LINEBELOW", (0, 0), (-1, -2), 0.3, colors.white),
                             ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 8),
                             ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    hist.append(tab)
    if p.condicoes:
        hist += [Paragraph("Condições", h2), Paragraph(_p(p.condicoes), base)]
    if p.validade:
        hist += [Spacer(1, 4 * mm), Paragraph(f"Esta proposta é válida até <b>{p.validade:%d/%m/%Y}</b>.", base)]
    hist += [Spacer(1, 18 * mm)]
    assin = Table([["", ""], [Paragraph(f"{_p(nome_escritorio)}", peq), Paragraph(f"De acordo: {_p(t.nome)}", peq)]],
                  colWidths=["50%", "50%"])
    assin.setStyle(TableStyle([("LINEABOVE", (0, 1), (0, 1), 0.6, CINZA), ("LINEABOVE", (1, 1), (1, 1), 0.6, CINZA),
                               ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10)]))
    hist.append(assin)
    doc.build(hist, onFirstPage=cabecalho, onLaterPages=cabecalho)
    return buf.getvalue()
