"""Despesa do caso encaminhada para Contas a pagar: a conta nasce ligada à despesa, e a despesa segue igual no faturamento."""

import io
from datetime import date, timedelta

from PIL import Image

from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)
from tests.test_faturamento import _base
from tests.test_perfis import _usuario_com_perfil

F = "/api/financeiro"


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (60, 40), "white").save(buf, "PNG")
    return buf.getvalue()


def _despesa(c, h, caso, desc, valor="80.00", data=None, **kw):
    r = c.post(f"/api/faturamento/casos/{caso['id']}/despesas", headers=h, json={
        "data": (data or date.today()).isoformat(), "tipo": "custas", "descricao": desc, "valor": valor, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def _conta(c, h, cid):
    r = c.get(f"{F}/contas-pagar/{cid}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _limpar(c, h, cliente_nome):
    """Exclui as contas em aberto que o teste criou (o banco é o mesmo dos outros testes: projeções do mês)."""
    for cp in c.get(f"{F}/contas-pagar", headers=h, params={"q": cliente_nome, "status": "aberto"}).json()["itens"]:
        assert c.delete(f"{F}/contas-pagar/{cp['id']}", headers=h).status_code == 200


def _perfil(c, h, nome, permissoes):
    r = c.post("/api/config/perfis", headers=h, json={"nome": nome, "permissoes": permissoes})
    assert r.status_code == 201, r.text
    return r.json()


def test_encaminhar_despesa_ao_lancar_e_depois(cliente):  # noqa: F811
    c, h = cliente, _login(cliente)
    cli, _contrato, caso = _base(c, h, "DespCP")
    banco = c.post(f"{F}/contas", headers=h, json={"nome": "Banco despesas CP", "saldo_inicial": "1000.00"}).json()
    forn = c.post(f"{F}/fornecedores", headers=h, json={"nome": "Cartório Central CP", "tipo": "PJ"}).json()
    opc = c.get("/api/faturamento/despesas/conta-pagar/opcoes", headers=h)
    assert opc.status_code == 200, opc.text
    opc = opc.json()
    cats = {x["id"]: x["nome"] for x in opc["categorias"]}
    assert cats[opc["categoria_reembolsavel_id"]] == "Despesas de clientes (reembolsáveis)"
    grupo = {x["id"]: x["grupo_dre"] for x in c.get(f"{F}/categorias", headers=h).json()}
    assert grupo[opc["categoria_reembolsavel_id"]] == "custos"
    assert any(f["id"] == forn["id"] for f in opc["fornecedores"]) and opc["pode_pagar"]

    # ---- ao lançar: conta com descrição, categoria, favorecido, vencimento (padrão = data da despesa)
    ontem = date.today() - timedelta(days=1)
    d1 = _despesa(c, h, caso, "Custas iniciais", "150.00", data=ontem,
                  conta_pagar={"fornecedor_id": forn["id"], "documento": "GUIA-1", "forma_pagamento": "boleto"})
    assert d1["conta_pagar"] and d1["conta_pagar"]["status"] in ("pendente", "atrasado")
    cp = _conta(c, h, d1["conta_pagar"]["id"])
    assert cp["descricao"] == f"Caso #{caso['numero']} — Custas iniciais (cliente {cli['nome']})"
    assert cp["categoria_id"] == opc["categoria_reembolsavel_id"] and cp["valor"] == "150.00"
    assert cp["favorecido_nome"] == "Cartório Central CP" and cp["data_vencimento"] == ontem.isoformat()
    assert cp["data_competencia"] == ontem.isoformat() and cp["documento"] == "GUIA-1" and cp["forma_pagamento"] == "boleto"
    assert cp["despesas"] == [{"despesa_id": d1["id"], "caso_id": caso["id"], "caso_numero": caso["numero"],
                               "caso_titulo": caso["titulo"], "cliente": cli["nome"], "faturada": False, "reembolso": False}]

    # o comprovante enviado depois vira o anexo da conta (o mesmo arquivo)
    r = c.post(f"/api/faturamento/despesas/{d1['id']}/comprovante", headers=h, files={"arquivo": ("guia.png", _png(), "image/png")})
    assert r.status_code == 200, r.text
    cp = _conta(c, h, d1["conta_pagar"]["id"])
    assert cp["tem_anexo"]
    assert c.get(f"{F}/contas-pagar/{cp['id']}/arquivo", headers=h).content == _png()

    # não duplica: a mesma despesa não ganha segunda conta
    r = c.post("/api/faturamento/despesas/conta-pagar", headers=h, json={"despesa_ids": [d1["id"]], "conta": {}})
    assert r.status_code == 200 and not r.json()["criadas"] and "já está no Contas a pagar" in r.json()["falhas"][0]["motivo"]

    # ---- "já paga": baixa e débito no extrato; profissional reembolsado
    me = c.get("/api/auth/me", headers=h).json()
    d2 = _despesa(c, h, caso, "Táxi ao fórum", "45.50", conta_pagar={
        "funcionario_id": me["id"], "ja_paga": True, "data_pagamento": date.today().isoformat(), "conta_pagamento_id": banco["id"]})
    assert d2["conta_pagar"]["status"] == "pago" and d2["conta_pagar"]["data_pagamento"] == date.today().isoformat()
    cp2 = _conta(c, h, d2["conta_pagar"]["id"])
    assert cp2["funcionario_id"] == me["id"] and cp2["conta_bancaria_id"] == banco["id"]
    ext = c.get(f"{F}/contas/{banco['id']}/extrato", headers=h).json()
    assert ext["saldo_final"] == "954.50"
    assert any(x["origem"] == "conta_pagar" and x["valor"] == "45.50" for x in ext["linhas"])

    # ---- depois, em lote (uma conta por despesa, a mesma configuração); não reembolsável cai na outra categoria
    d3 = _despesa(c, h, caso, "Correio", "12.00")
    d4 = _despesa(c, h, caso, "Cópias", "8.00", reembolsavel=False)
    r = c.post("/api/faturamento/despesas/conta-pagar", headers=h, json={
        "despesa_ids": [d3["id"], d4["id"], d1["id"]], "conta": {"reembolsar_quem_lancou": True, "conta_bancaria_id": banco["id"]}})
    assert r.status_code == 200, r.text
    lote = r.json()
    assert len(lote["criadas"]) == 2 and [f["despesa_id"] for f in lote["falhas"]] == [d1["id"]]
    por_desp = {x["despesa_id"]: x["conta_pagar_id"] for x in lote["criadas"]}
    cp3, cp4 = _conta(c, h, por_desp[d3["id"]]), _conta(c, h, por_desp[d4["id"]])
    assert cp3["funcionario_id"] == me["id"] and cp3["conta_bancaria_id"] == banco["id"]
    assert cp3["categoria_id"] == opc["categoria_reembolsavel_id"]
    assert cp4["categoria_id"] == opc["categoria_nao_reembolsavel_id"]

    # ---- a despesa segue no faturamento: Itens a faturar → ND, com a conta já criada
    hoje = date.today().isoformat()
    params = {"de": ontem.isoformat(), "ate": hoje, "cliente_ids": [cli["id"]]}
    itens = c.get("/api/faturamento/itens-a-faturar", headers=h, params={**params, "aba": "despesas"}).json()
    chaves = [i["chave"] for cl in itens["clientes"] for k in cl["contratos"] for i in k["itens"]]
    assert len(chaves) == 3  # as reembolsáveis, como hoje (a não reembolsável não vai para a ND, mesmo com conta)
    r = c.post("/api/faturamento/faturar", headers=h, json={"aba": "despesas", **params, "chaves": chaves})
    assert r.status_code in (200, 201), r.text
    lista = {x["id"]: x for x in c.get(f"/api/faturamento/casos/{caso['id']}/despesas", headers=h).json()}
    assert all(lista[d["id"]]["faturado"] for d in (d1, d2, d3)) and lista[d1["id"]]["conta_pagar"]["id"] == cp["id"]
    assert _conta(c, h, cp["id"])["despesas"][0]["faturada"]

    # despesa já faturada também pode ser encaminhada, e a conta continua podendo ser paga
    d5 = _despesa(c, h, caso, "Diligência", "30.00")
    itens = c.get("/api/faturamento/itens-a-faturar", headers=h, params={**params, "aba": "despesas"}).json()
    chaves = [i["chave"] for cl in itens["clientes"] for k in cl["contratos"] for i in k["itens"]]
    assert c.post("/api/faturamento/faturar", headers=h, json={"aba": "despesas", **params, "chaves": chaves}).status_code in (200, 201)
    r = c.post("/api/faturamento/despesas/conta-pagar", headers=h, json={"despesa_ids": [d5["id"]], "conta": {"favorecido": "Oficial"}})
    assert len(r.json()["criadas"]) == 1
    cp5 = r.json()["criadas"][0]["conta_pagar_id"]
    assert c.post(f"{F}/contas-pagar/{cp5}/pagar", headers=h, json={"data": hoje, "conta_bancaria_id": banco["id"]}).status_code == 200

    # auditoria nos dois lados
    for acao in ("faturamento.despesa.encaminhar", "financeiro.conta_pagar.criar"):
        assert c.get("/api/auditoria", headers=h, params={"acao": acao}).json()["total"] > 0
    _limpar(c, h, cli["nome"])


def test_sincronizacao_e_exclusao(cliente):  # noqa: F811
    c, h = cliente, _login(cliente)
    cli, _contrato, caso = _base(cliente, h, "DespSync")
    banco = c.post(f"{F}/contas", headers=h, json={"nome": "Banco sync CP"}).json()
    hoje = date.today()

    # editar confirmando: valor, data (vencimento era a data da despesa) e descrição automática acompanham
    d = _despesa(c, h, caso, "Perícia", "100.00", data=hoje, conta_pagar={"favorecido": "Perito"})
    cid = d["conta_pagar"]["id"]
    novo = {"data": (hoje + timedelta(days=3)).isoformat(), "tipo": "custas", "descricao": "Perícia contábil", "valor": "120.00"}
    r = c.put(f"/api/faturamento/despesas/{d['id']}", headers=h, json={**novo, "atualizar_conta": True})
    assert r.status_code == 200 and "atualizada" in r.json()["aviso"]
    cp = _conta(c, h, cid)
    assert cp["valor"] == "120.00" and cp["rateio"][0]["valor"] == "120.00" and cp["data_vencimento"] == novo["data"]
    assert cp["descricao"].startswith(f"Caso #{caso['numero']} — Perícia contábil")
    # sem confirmar: a conta fica como antes (aviso)
    r = c.put(f"/api/faturamento/despesas/{d['id']}", headers=h, json={**novo, "valor": "130.00"})
    assert r.status_code == 200 and "continua com os valores de antes" in r.json()["aviso"]
    assert _conta(c, h, cid)["valor"] == "120.00"

    # conta paga não muda
    assert c.post(f"{F}/contas-pagar/{cid}/pagar", headers=h, json={"data": hoje.isoformat(), "conta_bancaria_id": banco["id"]}).status_code == 200
    r = c.put(f"/api/faturamento/despesas/{d['id']}", headers=h, json={**novo, "valor": "999.00", "atualizar_conta": True})
    assert "já foi paga" in r.json()["aviso"] and _conta(c, h, cid)["valor"] == "120.00"

    # excluir a despesa com conta paga: a conta fica (desvinculada, com observação)
    r = c.delete(f"/api/faturamento/despesas/{d['id']}", headers=h)
    assert r.status_code == 200 and "já estava paga" in r.json()["mensagem"]
    cp = _conta(c, h, cid)
    assert cp["despesas"] == [] and cp["status"] == "pago" and "foi excluída" in cp["observacao"]

    # excluir a despesa com conta em aberto: sem pedir, a conta fica; pedindo, sai junto
    a = _despesa(c, h, caso, "Despesa A", conta_pagar={})
    r = c.delete(f"/api/faturamento/despesas/{a['id']}", headers=h)
    assert "continua em aberto" in r.json()["mensagem"] and _conta(c, h, a["conta_pagar"]["id"])["despesas"] == []
    b = _despesa(c, h, caso, "Despesa B", conta_pagar={})
    r = c.delete(f"/api/faturamento/despesas/{b['id']}", headers=h, params={"excluir_conta": True})
    assert "também foi excluída" in r.json()["mensagem"]
    assert c.get(f"{F}/contas-pagar/{b['conta_pagar']['id']}", headers=h).status_code == 404

    # excluir a conta no Financeiro só desvincula: a despesa continua para o faturamento e pode ser encaminhada de novo
    e = _despesa(c, h, caso, "Despesa E", conta_pagar={})
    assert c.delete(f"{F}/contas-pagar/{e['conta_pagar']['id']}", headers=h).status_code == 200
    lista = {x["id"]: x for x in c.get(f"/api/faturamento/casos/{caso['id']}/despesas", headers=h).json()}
    assert lista[e["id"]]["conta_pagar"] is None and not lista[e["id"]]["faturado"]
    itens = c.get("/api/faturamento/itens-a-faturar", headers=h, params={
        "de": hoje.isoformat(), "ate": hoje.isoformat(), "cliente_ids": [cli["id"]], "aba": "despesas"}).json()
    assert any("Despesa E" in i["descricao"] for cl in itens["clientes"] for k in cl["contratos"] for i in k["itens"])
    r = c.post("/api/faturamento/despesas/conta-pagar", headers=h, json={"despesa_ids": [e["id"]], "conta": {}})
    assert len(r.json()["criadas"]) == 1
    assert c.get("/api/auditoria", headers=h, params={"acao": "faturamento.despesa.desvincular"}).json()["total"] > 0
    _limpar(c, h, cli["nome"])


def test_permissoes(cliente):  # noqa: F811
    c, h = cliente, _login(cliente)
    cli, _contrato, caso = _base(c, h, "DespPerm")
    so_caso = _perfil(c, h, "Casos sem contas a pagar", ["casos.editar"])
    sem_pagar = _perfil(c, h, "Casos e contas sem baixa", ["casos.editar", "contas_pagar.editar"])
    _, h1, _ = _usuario_com_perfil(c, h, "so.caso.cp@cfme.com.br", so_caso["id"])
    _, h2, _ = _usuario_com_perfil(c, h, "sem.pagar.cp@cfme.com.br", sem_pagar["id"])

    # sem contas_pagar.editar: lança a despesa normal, mas não encaminha (nem vê as opções)
    assert c.get("/api/faturamento/despesas/conta-pagar/opcoes", headers=h1).status_code == 403
    r = c.post(f"/api/faturamento/casos/{caso['id']}/despesas", headers=h1, json={
        "data": date.today().isoformat(), "descricao": "Sem permissão", "valor": "10.00", "conta_pagar": {}})
    assert r.status_code == 403
    d = _despesa(c, h1, caso, "Lançada sem conta")
    assert c.post("/api/faturamento/despesas/conta-pagar", headers=h1, json={"despesa_ids": [d["id"]]}).status_code == 403

    # com contas_pagar.editar sem .pagar: encaminha, mas não dá a baixa "já paga"
    assert c.get("/api/faturamento/despesas/conta-pagar/opcoes", headers=h2).json()["pode_pagar"] is False
    r = c.post("/api/faturamento/despesas/conta-pagar", headers=h2, json={"despesa_ids": [d["id"]], "conta": {"ja_paga": True}})
    assert r.status_code == 403
    r = c.post("/api/faturamento/despesas/conta-pagar", headers=h2, json={"despesa_ids": [d["id"]]})
    assert r.status_code == 200 and len(r.json()["criadas"]) == 1
    # atualizar a conta pela despesa exige contas_pagar.editar; excluir a conta junto, contas_pagar.excluir
    r = c.put(f"/api/faturamento/despesas/{d['id']}", headers=h1, json={
        "data": date.today().isoformat(), "descricao": "Lançada sem conta", "valor": "11.00", "atualizar_conta": True})
    assert r.status_code == 403
    assert c.delete(f"/api/faturamento/despesas/{d['id']}", headers=h2, params={"excluir_conta": True}).status_code == 403
    _limpar(c, h, cli["nome"])
