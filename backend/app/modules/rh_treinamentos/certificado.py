"""Certificado de conclusão: PDF (nome, curso, carga horária, data, nota, código e QR de validação) e o link público.

O link de validação abre sem login. Ele leva um token assinado com o código do certificado e o escritório (claim
`cli`), como os links de e-mail do sistema: é assim que o EscritorioMiddleware acha o banco certo.
"""

import html
from io import BytesIO
from pathlib import Path

import jwt
from sqlalchemy.orm import Session

from app.core import tenancy
from app.core.config import settings
from app.core.models import Identidade
from app.modules.rh_treinamentos.models import TrnCertificado, TrnMatricula
from app.modules.rh_treinamentos.service import fmt_nota, nome_de

NAVY, INDIGO, DARK, CINZA = "#1E2D6B", "#7C8FFF", "#0F1729", "#F7F8FC"
TIPO_TOKEN = "trn_cert"


def token(codigo: str) -> str:
    corpo = {"sub": codigo, "typ": TIPO_TOKEN}
    if (esc := tenancy.atual()) is not None:
        corpo["cli"] = esc.slug
    return jwt.encode(corpo, settings.jwt_secret, algorithm="HS256")


def codigo_do_token(tok: str) -> str:
    p = jwt.decode(tok, settings.jwt_secret, algorithms=["HS256"])
    if p.get("typ") != TIPO_TOKEN:
        raise jwt.InvalidTokenError("tipo de token inválido")
    return str(p["sub"])


def url_validacao(codigo: str) -> str:
    return f"{settings.frontend_url.rstrip('/')}/api/public/treinamentos/certificado?token={token(codigo)}"


def carga(minutos: int) -> str:
    h, m = divmod(minutos, 60)
    if not h:
        return f"{m} minutos"
    return f"{h} hora{'s' if h != 1 else ''}" + (f" e {m} minutos" if m else "")


def escritorio(db: Session, tenant_id: int) -> tuple[str, Path | None]:
    ident = db.get(Identidade, tenant_id)
    logo = Path(ident.logo_path) if ident and ident.logo_path else None
    return (ident.nome_exibicao if ident else "Escritório"), (logo if logo and logo.exists() else None)


def gerar_pdf(db: Session, cert: TrnCertificado) -> bytes:
    from reportlab.graphics import renderPDF
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    m: TrnMatricula = cert.matricula
    curso = m.curso
    nome_esc, logo = escritorio(db, cert.tenant_id)
    url = url_validacao(cert.codigo)
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=landscape(A4))
    c.setTitle(f"Certificado - {curso.titulo}")
    c.setAuthor(nome_esc)
    w, h = landscape(A4)

    c.setFillColor(colors.white)
    c.rect(0, 0, w, h, stroke=0, fill=1)
    c.setStrokeColor(colors.HexColor(NAVY))
    c.setLineWidth(4)
    c.rect(10 * mm, 10 * mm, w - 20 * mm, h - 20 * mm)
    c.setStrokeColor(colors.HexColor(INDIGO))
    c.setLineWidth(0.8)
    c.rect(14 * mm, 14 * mm, w - 28 * mm, h - 28 * mm)
    c.setFillColor(colors.HexColor(NAVY))
    c.rect(14 * mm, 14 * mm, 8 * mm, h - 28 * mm, stroke=0, fill=1)

    topo = h - 34 * mm
    if logo:
        try:
            c.drawImage(str(logo), w / 2 - 25 * mm, topo - 6 * mm, width=50 * mm, height=18 * mm, preserveAspectRatio=True, mask="auto")
            topo -= 14 * mm
        except Exception:  # noqa: BLE001 — sem logo, segue só com o texto
            pass

    centro = w / 2 + 4 * mm
    c.setFillColor(colors.HexColor(INDIGO))
    c.setFont("Helvetica-Bold", 10)
    c.drawCentredString(centro, topo, nome_esc.upper()[:80])
    c.setFillColor(colors.HexColor(DARK))
    c.setFont("Helvetica-Bold", 28)
    c.drawCentredString(centro, topo - 16 * mm, "CERTIFICADO DE CONCLUSÃO")
    c.setFont("Helvetica", 13)
    c.drawCentredString(centro, topo - 31 * mm, "Certificamos que")
    nome = nome_de(db, m.usuario_id)
    tam = 24
    while c.stringWidth(nome, "Helvetica-Bold", tam) > 200 * mm and tam > 14:
        tam -= 1
    c.setFont("Helvetica-Bold", tam)
    c.drawCentredString(centro, topo - 45 * mm, nome)
    c.setStrokeColor(colors.HexColor(INDIGO))
    c.setLineWidth(1)
    c.line(centro - 85 * mm, topo - 49 * mm, centro + 85 * mm, topo - 49 * mm)
    c.setFont("Helvetica", 13)
    c.drawCentredString(centro, topo - 60 * mm, "concluiu com aproveitamento o curso")
    titulo, tam = curso.titulo, 18
    while c.stringWidth(titulo, "Helvetica-Bold", tam) > 220 * mm and tam > 11:
        tam -= 1
    c.setFont("Helvetica-Bold", tam)
    c.drawCentredString(centro, topo - 73 * mm, titulo)
    partes = [f"Carga horária de {carga(curso.carga_horaria_min)}"]
    if cert.nota is not None:
        partes.append(f"nota {fmt_nota(cert.nota)}%")
    partes.append(f"concluído em {cert.concluido_em.strftime('%d/%m/%Y')}")
    if m.valido_ate and cert.ciclo == m.ciclo:
        partes.append(f"válido até {m.valido_ate.strftime('%d/%m/%Y')}")
    c.setFont("Helvetica", 11.5)
    c.drawCentredString(centro, topo - 86 * mm, " · ".join(partes))

    c.setFont("Helvetica-Bold", 11)
    c.setFillColor(colors.HexColor(DARK))
    c.drawString(32 * mm, 30 * mm, nome_esc[:60])
    c.setFont("Helvetica", 9)
    c.setFillColor(colors.HexColor("#5b6478"))
    c.drawString(32 * mm, 25 * mm, "Treinamento interno")

    qr = QrCodeWidget(url)
    x0, y0, x1, y1 = qr.getBounds()
    lado = 26 * mm
    d = Drawing(lado, lado, transform=[lado / (x1 - x0), 0, 0, lado / (y1 - y0), 0, 0])
    d.add(qr)
    renderPDF.draw(d, c, w - 24 * mm - lado, 20 * mm)
    c.setFont("Helvetica-Bold", 10)
    c.setFillColor(colors.HexColor(DARK))
    c.drawRightString(w - 54 * mm, 34 * mm, f"Código de verificação: {cert.codigo}")
    c.setFont("Helvetica", 8)
    c.setFillColor(colors.HexColor("#5b6478"))
    c.drawRightString(w - 54 * mm, 29 * mm, "Confira a autenticidade lendo o QR Code ao lado.")
    c.showPage()
    c.save()
    return buf.getvalue()


def pdf(db: Session, cert: TrnCertificado) -> tuple[bytes, str]:
    """PDF guardado na pasta do escritório; refeito quando some ou quando a aprovação muda."""
    nome = f"certificado_{cert.codigo}.pdf"
    if cert.pdf_path and Path(cert.pdf_path).exists():
        return Path(cert.pdf_path).read_bytes(), nome
    dados = gerar_pdf(db, cert)
    pasta = tenancy.pasta_base() / "treinamentos" / "certificados"
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / nome
    destino.write_bytes(dados)
    cert.pdf_path = str(destino)
    db.commit()
    return dados, nome


def pagina_validacao(db: Session, cert: TrnCertificado | None) -> str:
    """HTML simples da validação pública (sem login, sem o sistema em volta)."""
    e = html.escape
    if cert is None:
        corpo = ('<h1 style="color:#C94343">Certificado não encontrado</h1>'
                 "<p>O código informado não corresponde a um certificado emitido.</p>")
        titulo = "Certificado não encontrado"
    else:
        m = cert.matricula
        nome_esc, _ = escritorio(db, cert.tenant_id)
        linhas = [("Nome", nome_de(db, m.usuario_id)), ("Curso", m.curso.titulo), ("Carga horária", carga(m.curso.carga_horaria_min)),
                  ("Concluído em", cert.concluido_em.strftime("%d/%m/%Y"))]
        if cert.nota is not None:
            linhas.append(("Nota", f"{fmt_nota(cert.nota)}%"))
        if m.valido_ate and cert.ciclo == m.ciclo:
            linhas.append(("Válido até", m.valido_ate.strftime("%d/%m/%Y")))
        linhas += [("Emitido por", nome_esc), ("Código", cert.codigo)]
        tabela = "".join(f'<tr><th>{e(k)}</th><td>{e(v)}</td></tr>' for k, v in linhas)
        corpo = (f'<p style="color:#1A8F5E;font-weight:600;margin:0 0 4px">&#10003; Certificado válido</p>'
                 f"<h1>{e(m.curso.titulo)}</h1><table>{tabela}</table>")
        titulo = "Certificado válido"
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{titulo}</title>
<style>body{{margin:0;background:{CINZA};font-family:'DM Sans',Arial,sans-serif;color:{DARK}}}
main{{max-width:560px;margin:48px auto;padding:28px;background:#fff;border-radius:14px;border:1px solid #e6e8f0;border-top:4px solid {NAVY}}}
h1{{font-size:22px;margin:0 0 16px}}table{{width:100%;border-collapse:collapse;font-size:14px}}
th{{text-align:left;color:#5b6478;font-weight:500;padding:8px 12px 8px 0;width:40%;vertical-align:top}}td{{padding:8px 0}}
tr+tr{{border-top:1px solid #eef0f6}}@media(max-width:600px){{main{{margin:16px;padding:20px}}}}</style></head>
<body><main>{corpo}</main></body></html>"""
