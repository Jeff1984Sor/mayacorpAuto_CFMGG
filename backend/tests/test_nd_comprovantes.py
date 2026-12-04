"""A Nota de Débito (ND) leva no fim os comprovantes das despesas faturadas nela (PDF e imagem), quando houver."""

import io
from datetime import date

from PIL import Image
from pypdf import PdfReader, PdfWriter

from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)
from tests.test_faturamento import _base


def _pdf(paginas: int) -> bytes:
    w = PdfWriter()
    for _ in range(paginas):
        w.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (300, 200), "white").save(buf, "PNG")
    return buf.getvalue()


def test_nd_sai_com_os_comprovantes(cliente):  # noqa: F811
    h = _login(cliente)
    cli, contrato, caso = _base(cliente, h, "NDcomprov")
    hoje = date.today().isoformat()

    def despesa(desc, arquivo=None):
        d = cliente.post(f"/api/faturamento/casos/{caso['id']}/despesas", headers=h, json={
            "data": hoje, "tipo": "custas", "descricao": desc, "valor": "50.00"}).json()
        if arquivo:
            r = cliente.post(f"/api/faturamento/despesas/{d['id']}/comprovante", headers=h, files={"arquivo": arquivo})
            assert r.status_code == 200, r.text
        return d

    despesa("Guia com PDF de 2 páginas", ("guia.pdf", _pdf(2), "application/pdf"))
    despesa("Táxi com foto do recibo", ("taxi.png", _png(), "image/png"))
    despesa("Correio sem comprovante")

    params = {"de": hoje, "ate": hoje, "cliente_ids": [cli["id"]]}
    itens = cliente.get("/api/faturamento/itens-a-faturar", headers=h, params={**params, "aba": "despesas"}).json()
    chaves = [i["chave"] for c in itens["clientes"] for k in c["contratos"] for i in k["itens"]]
    assert len(chaves) == 3
    r = cliente.post("/api/faturamento/faturar", headers=h, json={"aba": "despesas", **params, "chaves": chaves})
    assert r.status_code in (200, 201), r.text

    fat = next(f for f in cliente.get("/api/nfse/faturas", headers=h, params={"tipo": "despesas", "q": cli["nome"]}).json()["itens"])
    pdf = cliente.get(f"/api/nfse/faturas/{fat['id']}/pdf", headers=h)
    assert pdf.status_code == 200
    paginas = len(PdfReader(io.BytesIO(pdf.content)).pages)
    # a ND (1 página ou mais) + 2 páginas da guia + 1 da foto; a despesa sem comprovante não acrescenta nada
    assert paginas >= 4
    from app.core.db import SessionLocal
    from app.modules.rpa_nfse import anexos_nd

    with SessionLocal() as db:
        assert [p.suffix for p in anexos_nd.comprovantes(db, fat["id"])] == [".pdf", ".png"]
