"""Nota de Débito (ND) com os comprovantes das despesas: o PDF da ND leva, depois das páginas dela, o comprovante de
cada despesa faturada nela (PDF: as páginas; imagem: uma página), na ordem dos itens. Despesa sem comprovante, ou com
arquivo que não abre, é pulada sem impedir a ND (fica no log).
"""

import io
import logging
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

log = logging.getLogger("fatura.nd")

IMAGENS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff"}


def comprovantes(db: Session, fatura_id: int) -> list[Path]:
    """Arquivos de comprovante das despesas desta fatura, na ordem dos itens (sem repetir)."""
    from app.modules.faturamento.models import Despesa, FaturaItem

    linhas = db.execute(
        select(Despesa.comprovante_path)
        .join(FaturaItem, Despesa.fatura_item_id == FaturaItem.id)
        .where(FaturaItem.fatura_id == fatura_id, Despesa.comprovante_path.is_not(None))
        .order_by(FaturaItem.id, Despesa.data, Despesa.id)
    ).scalars()
    vistos: list[Path] = []
    for caminho in linhas:
        p = Path(caminho)
        if p.exists() and p not in vistos:
            vistos.append(p)
    return vistos


def _imagem_em_pdf(p: Path) -> bytes:
    from PIL import Image

    with Image.open(p) as im:
        im = im.convert("RGB")
        buf = io.BytesIO()
        im.save(buf, "PDF", resolution=150)
        return buf.getvalue()


def anexar_comprovantes(db: Session, fatura_id: int, pdf_nd: bytes) -> bytes:
    """O PDF da ND seguido dos comprovantes. Sem comprovante, devolve o PDF da ND como veio."""
    arquivos = comprovantes(db, fatura_id)
    if not arquivos:
        return pdf_nd
    from pypdf import PdfReader, PdfWriter

    saida = PdfWriter()
    saida.append(PdfReader(io.BytesIO(pdf_nd)))
    for p in arquivos:
        try:
            ext = p.suffix.lower()
            if ext == ".pdf":
                saida.append(PdfReader(str(p)))
            elif ext in IMAGENS:
                saida.append(PdfReader(io.BytesIO(_imagem_em_pdf(p))))
            else:
                log.info("Comprovante %s não é PDF nem imagem: fica fora da ND %s", p.name, fatura_id)
        except Exception:  # arquivo corrompido ou protegido: a ND sai sem ele
            log.warning("Comprovante %s não abriu: fica fora da ND %s", p.name, fatura_id, exc_info=True)
    buf = io.BytesIO()
    saida.write(buf)
    return buf.getvalue()
