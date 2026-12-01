"""Recebimentos em lote (Faturas › selecionadas › Dar baixa): cada fatura vira o SEU crédito no extrato (valores
quebrados, nunca um total somado), com data/valor/conta ajustáveis por fatura; a que falhar não impede as outras."""

from datetime import date

from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)
from tests.test_financeiro import _emitir

F = "/api/financeiro"


def test_baixa_em_lote_lanca_um_credito_por_fatura(cliente):  # noqa: F811
    h = _login(cliente)
    conta = cliente.post(f"{F}/contas", headers=h, json={"nome": "Recebimentos lote", "banco": "Itaú", "tipo": "corrente",
                                                        "saldo_inicial": "0"}).json()
    lote = _emitir(cliente, h, [9901, 9902, 9903], "300.00")
    fats = cliente.get("/api/nfse/faturas", headers=h, params={"lote_id": lote["id"]}).json()["itens"]
    a, b, c = (f["id"] for f in fats)
    hoje = date.today().isoformat()
    r = cliente.post("/api/nfse/faturas/baixa-lote", headers=h, json={"data": hoje, "conta_bancaria_id": conta["id"], "itens": [
        {"id": a}, {"id": b, "valor": "250.00"}, {"id": c}]})
    assert r.status_code == 200, r.text
    assert sorted(r.json()["pagas"]) == sorted([a, b, c]) and not r.json()["falhas"]

    linhas = [x for x in cliente.get(f"{F}/contas/{conta['id']}/extrato", headers=h).json()["linhas"] if x.get("fatura_id")]
    assert len(linhas) == 3  # um crédito por fatura, não um total
    assert sorted(x["valor"] for x in linhas) == ["250.00", "300.00", "300.00"]
    assert {x["fatura_id"] for x in linhas} == {a, b, c}

    # de novo: já pagas viram falha com motivo, sem erro e sem crédito a mais
    r = cliente.post("/api/nfse/faturas/baixa-lote", headers=h, json={"data": hoje, "itens": [{"id": a}]}).json()
    assert r["pagas"] == [] and r["falhas"][0]["motivo"] == "Esta fatura não está em aberto."
    assert len([x for x in cliente.get(f"{F}/contas/{conta['id']}/extrato", headers=h).json()["linhas"] if x.get("fatura_id")]) == 3

    # sem permissão de dar baixa: recusado no servidor
    vis = _login(cliente, "visualizador@cfme.com.br")
    assert cliente.post("/api/nfse/faturas/baixa-lote", headers=vis, json={"data": hoje, "itens": [{"id": a}]}).status_code == 403

    # isola dos outros testes (previsão de caixa soma as contas ativas): a conta deste teste sai de cena
    assert "desativada" in cliente.delete(f"{F}/contas/{conta['id']}", headers=h).json()["mensagem"]
