"""Botão "Enviar NH e NF" na fatura (Faturas e Fluxo): com NFS-e emitida vai a NF (PDF) e a fatura, no histórico
da nota; sem nota (ND ou NH ainda sem NFS-e) vai só a fatura. Roda depois do financeiro: emite notas novas."""

from app.core.db import SessionLocal
from app.modules.rpa_nfse.models import Fatura
from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)
from tests.test_email_notas import _caixa, _emitir, _ler


def test_enviar_nh_e_nf_da_fatura(cliente):  # noqa: F811
    h = _login(cliente)
    nota = _emitir(cliente, h, [9911, 9912])
    fats = cliente.get("/api/nfse/faturas", headers=h, params={"q": str(nota[0]["numero"])}).json()["itens"]
    fat = next(f for f in fats if f["nfse_numero"] == nota[0]["numero"])

    p = cliente.get(f"/api/nfse/faturas/{fat['id']}/email/previa", headers=h).json()
    marcados = {a["tipo"] for a in p["anexos"] if a["padrao"]}
    assert {"pdf", "fatura"} <= marcados and p["para"]
    antes = _caixa()
    r = cliente.post(f"/api/nfse/faturas/{fat['id']}/enviar-email", headers=h, json={"anexos": ["pdf", "fatura"]})
    assert r.status_code == 200, r.text
    msg = _ler(_caixa() - antes)[0]
    nomes = [a.get_filename() for a in msg.iter_attachments()]
    assert any(n.startswith("NFSe_") for n in nomes) and any(n.startswith("Fatura_") for n in nomes)
    # o envio fica no histórico da nota
    assert cliente.get(f"/api/nfse/faturas/{fat['id']}/email/previa", headers=h).json()["envios"]

    # fatura sem nota: só a fatura, com texto próprio
    outra = next(f for f in cliente.get("/api/nfse/faturas", headers=h, params={"q": str(nota[1]["numero"])}).json()["itens"]
                 if f["nfse_numero"] == nota[1]["numero"])
    with SessionLocal() as db:
        db.get(Fatura, outra["id"]).nfse_id = None
        db.commit()
    p = cliente.get(f"/api/nfse/faturas/{outra['id']}/email/previa", headers=h).json()
    assert [a["tipo"] for a in p["anexos"]] == ["fatura"] and "Nota de Honorários" in p["assunto"]
    antes = _caixa()
    r = cliente.post(f"/api/nfse/faturas/{outra['id']}/enviar-email", headers=h, json={"destinatarios": ["financeiro@cliente-nh.com.br"]})
    assert r.status_code == 200, r.text
    msg = _ler(_caixa() - antes)[0]
    assert msg["To"] == "financeiro@cliente-nh.com.br"
    assert [a.get_filename() for a in msg.iter_attachments()][0].startswith("NH")

    # sem permissão de enviar e-mail: recusado no servidor
    vis = _login(cliente, "visualizador@cfme.com.br")
    assert cliente.post(f"/api/nfse/faturas/{fat['id']}/enviar-email", headers=vis, json={}).status_code == 403
