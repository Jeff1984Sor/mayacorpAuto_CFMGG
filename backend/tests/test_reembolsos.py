"""Pedidos de reembolso dos profissionais: fluxo, quem aprova, contas a pagar (individual e agrupada) e a tela unificada."""

import io
from datetime import date

from PIL import Image

from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)
from tests.test_faturamento import _base
from tests.test_perfis import _usuario_com_perfil

F = "/api/financeiro"
HOJE = date.today().isoformat()


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), "white").save(buf, "PNG")
    return buf.getvalue()


def _perfil(c, h, nome, permissoes):
    r = c.post("/api/config/perfis", headers=h, json={"nome": nome, "permissoes": permissoes})
    assert r.status_code == 201, r.text
    return r.json()


def _pedir(c, h, caso, desc, valor="50.00", comprovante=True):
    r = c.post("/api/reembolsos/pedidos", headers=h, json={"caso_id": caso["id"], "data": HOJE, "tipo": "deslocamento",
                                                           "descricao": desc, "valor": valor})
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["situacao"] == "pendente"
    if comprovante:
        r = c.post(f"/api/reembolsos/{p['id']}/comprovante", headers=h, files={"arquivo": ("recibo.png", _png(), "image/png")})
        assert r.status_code == 200, r.text
    return p


def _lista(c, h, **params):
    r = c.get("/api/reembolsos", headers=h, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def _sit(c, h, pid):
    return next(x for x in _lista(c, h)["itens"] if x["id"] == pid)


def test_fluxo_completo_dos_reembolsos(cliente):  # noqa: F811
    c, h = cliente, _login(cliente)
    me = c.get("/api/auth/me", headers=h).json()
    cli, _contrato, caso = _base(c, h, "Reemb")
    colab = _perfil(c, h, "Colaborador reembolso", ["timesheet.lancar"])
    fin_ = _perfil(c, h, "Financeiro reembolso", ["reembolsos.ver", "reembolsos.pagar", "casos.ver"])
    ana, h_ana, _ = _usuario_com_perfil(c, h, "ana.reemb@cfme.com.br", colab["id"])
    beto, h_beto, _ = _usuario_com_perfil(c, h, "beto.reemb@cfme.com.br", colab["id"])
    carla, h_carla, _ = _usuario_com_perfil(c, h, "carla.reemb@cfme.com.br", fin_["id"])
    banco = c.post(f"{F}/contas", headers=h, json={"nome": "Banco reembolsos"}).json()

    # ---- pedido pelo colaborador (qualquer usuário) e pelo caso, para outro profissional
    p1 = _pedir(c, h_ana, caso, "Uber ao fórum", "48.90")
    r = c.post(f"/api/faturamento/casos/{caso['id']}/despesas", headers=h, json={
        "data": HOJE, "tipo": "outros", "descricao": "Cópias autenticadas", "valor": "30.00", "reembolso": True,
        "reembolso_usuario_id": beto["id"]})
    assert r.status_code == 201, r.text
    p2 = r.json()
    assert p2["reembolso_situacao"] == "pendente" and p2["reembolso_usuario_id"] == beto["id"]
    assert c.post(f"/api/faturamento/despesas/{p2['id']}/comprovante", headers=h, files={"arquivo": ("c.png", _png(), "image/png")}).status_code == 200

    # pedido de reembolso não é encaminhado direto para Contas a pagar
    r = c.post("/api/faturamento/despesas/conta-pagar", headers=h, json={"despesa_ids": [p1["id"]]})
    assert not r.json()["criadas"] and "pedido de reembolso" in r.json()["falhas"][0]["motivo"]

    # ---- o pedido continua indo para a ND do cliente, como qualquer despesa
    params = {"de": HOJE, "ate": HOJE, "cliente_ids": [cli["id"]]}
    itens = c.get("/api/faturamento/itens-a-faturar", headers=h, params={**params, "aba": "despesas"}).json()
    chaves = [i["chave"] for cl in itens["clientes"] for k in cl["contratos"] for i in k["itens"]]
    assert {f"desp:{p1['id']}", f"desp:{p2['id']}"} <= set(chaves)
    assert c.post("/api/faturamento/faturar", headers=h, json={"aba": "despesas", **params, "chaves": chaves}).status_code in (200, 201)
    assert _sit(c, h, p1["id"])["situacao"] == "pendente" and _sit(c, h, p1["id"])["faturado"]

    # ---- permissões: o colaborador vê só os seus e não aprova nem paga
    assert c.get("/api/reembolsos", headers=h_ana).status_code == 403
    assert c.post("/api/reembolsos/aprovar", headers=h_ana, json={"ids": [p2["id"]]}).status_code == 403
    assert c.post("/api/reembolsos/pagar", headers=h_ana, json={"ids": [p1["id"]], "data": HOJE}).status_code == 403
    assert [x["id"] for x in c.get("/api/reembolsos/meus", headers=h_ana).json()] == [p1["id"]]
    assert c.get(f"/api/reembolsos/{p2['id']}/comprovante", headers=h_ana).status_code == 403
    assert c.get(f"/api/reembolsos/{p1['id']}/comprovante", headers=h_ana).status_code == 200

    # ---- só administradores aprovam/recusam (nem o financeiro com a permissão de reembolsos)
    for rota, corpo in (("aprovar", {"ids": [p1["id"]]}), ("recusar", {"ids": [p1["id"]], "motivo": "teste"}),
                        ("gerar-conta", {"ids": [p1["id"]]})):
        r = c.post(f"/api/reembolsos/{rota}", headers=h_carla, json=corpo)
        assert r.status_code == 403 and r.json()["detail"] == "Só administradores aprovam reembolsos.", rota
    assert not any(x["pode_aprovar"] for x in _lista(c, h_carla)["itens"])
    assert _sit(c, h, p1["id"])["pode_aprovar"]

    # ---- aprovar gera a conta ao profissional (categoria Reembolso de despesas)
    r = c.post("/api/reembolsos/aprovar", headers=h, json={"ids": [p1["id"]]})
    assert r.status_code == 200, r.text
    conta1 = r.json()["contas"][0]
    cp = c.get(f"{F}/contas-pagar/{conta1}", headers=h).json()
    assert cp["funcionario_id"] == ana["id"] and cp["valor"] == "48.90" and cp["categoria_nome"] == "Reembolso de despesas"
    assert cp["despesas"][0]["despesa_id"] == p1["id"] and cp["despesas"][0]["reembolso"] and cp["tem_anexo"]
    assert _sit(c, h, p1["id"])["situacao"] == "aprovado"

    # ---- o próprio pedido: quem não é administrador não aprova; o administrador aprova o seu
    proprio = _pedir(c, h_carla, caso, "Estacionamento", "20.00")
    assert c.post("/api/reembolsos/aprovar", headers=h_carla, json={"ids": [proprio["id"]]}).status_code == 403
    do_admin = _pedir(c, h, caso, "Táxi do administrador", "35.00")
    assert c.post("/api/reembolsos/aprovar", headers=h, json={"ids": [do_admin["id"]]}).status_code == 200
    assert c.post("/api/reembolsos/aprovar", headers=h, json={"ids": [proprio["id"]]}).status_code == 200

    # ---- recusar exige motivo; cancelar só o próprio e pendente
    rec = _pedir(c, h_ana, caso, "Almoço", "60.00")
    assert c.post("/api/reembolsos/recusar", headers=h, json={"ids": [rec["id"]], "motivo": ""}).status_code == 422
    assert c.post("/api/reembolsos/recusar", headers=h, json={"ids": [rec["id"]], "motivo": "Não é despesa do caso"}).status_code == 200
    x = _sit(c, h, rec["id"])
    assert x["situacao"] == "recusado" and x["motivo"] == "Não é despesa do caso" and x["decidido_por"] == me["nome"]
    can = _pedir(c, h_ana, caso, "Pedido errado", "10.00")
    assert c.post(f"/api/reembolsos/{can['id']}/cancelar", headers=h_beto).status_code == 400
    assert c.post(f"/api/reembolsos/{can['id']}/cancelar", headers=h_ana).json()["situacao"] == "cancelado"
    assert c.post(f"/api/reembolsos/{rec['id']}/cancelar", headers=h_ana).status_code == 400  # já decidido

    # ---- comprovante exigido para aprovar; o limite por pedido é só alerta
    sem = _pedir(c, h_ana, caso, "Sem recibo", "15.00", comprovante=False)
    r = c.post("/api/reembolsos/aprovar", headers=h, json={"ids": [sem["id"]]})
    assert r.status_code == 400 and "comprovante" in r.json()["detail"]
    r = c.put("/api/faturamento/config/reembolsos", headers=h, json={"exige_comprovante": False, "limite": "100.00"})
    assert r.status_code == 200 and r.json()["limite"] == "100.00"
    assert c.put("/api/faturamento/config/reembolsos", headers=h_carla, json={"exige_comprovante": False}).status_code == 403
    assert c.get("/api/reembolsos/regras", headers=h_ana).json()["exige_comprovante"] is False
    assert c.post("/api/reembolsos/aprovar", headers=h, json={"ids": [sem["id"]]}).status_code == 200
    alto = _pedir(c, h_ana, caso, "Hotel", "150.00")
    assert _sit(c, h, alto["id"])["acima_limite"] and not _sit(c, h, sem["id"])["acima_limite"]
    c.put("/api/faturamento/config/reembolsos", headers=h, json={"exige_comprovante": True, "limite": None})

    # ---- aprovação em lote agrupada: uma conta só por profissional
    b2 = _pedir(c, h_beto, caso, "Correio", "12.00")
    r = c.post("/api/reembolsos/aprovar", headers=h, json={"ids": [p2["id"], b2["id"], alto["id"]], "agrupar": True})
    assert r.status_code == 200, r.text
    contas = r.json()["contas"]
    assert len(contas) == 2  # beto (2 despesas, agrupadas) e ana (1)
    agrupada = next(c.get(f"{F}/contas-pagar/{i}", headers=h).json() for i in contas
                    if c.get(f"{F}/contas-pagar/{i}", headers=h).json()["funcionario_id"] == beto["id"])
    assert agrupada["descricao"] == f"Reembolso de {beto['nome']} — 2 despesas" and agrupada["valor"] == "42.00"
    assert {d["despesa_id"] for d in agrupada["despesas"]} == {p2["id"], b2["id"]}

    # ---- tela unificada: filtros, cartões e subtotal por colaborador
    t = _lista(c, h, cliente_id=cli["id"])
    assert t["pendente"]["qtd"] == 0
    assert t["a_pagar"]["qtd"] == 7 and t["a_pagar"]["valor"] == "310.90"
    so_beto = _lista(c, h, situacao="aprovado", usuario_id=beto["id"])
    assert {x["id"] for x in so_beto["itens"]} == {p2["id"], b2["id"]}
    assert so_beto["por_colaborador"][0]["a_pagar"] == "42.00"
    assert {x["situacao"] for x in _lista(c, h, cliente_id=cli["id"], situacao="recusado")["itens"]} == {"recusado"}
    assert c.get("/api/reembolsos/exportar.xlsx", headers=h, params={"cliente_id": cli["id"]}).status_code == 200
    opc = c.get("/api/reembolsos/opcoes", headers=h_carla).json()
    assert any(x["id"] == cli["id"] for x in opc["clientes"]) and any(x["id"] == banco["id"] for x in opc["contas_bancarias"])

    # ---- pagar (em lote): marca pago; a conta agrupada é paga uma vez só; reabrir a conta volta para aprovado
    r = c.post("/api/reembolsos/pagar", headers=h_carla, json={"ids": [p1["id"], p2["id"], b2["id"]], "data": HOJE,
                                                          "conta_bancaria_id": banco["id"]})
    assert r.status_code == 200, r.text
    assert len(r.json()["contas"]) == 2 and set(r.json()["feitos"]) == {p1["id"], p2["id"], b2["id"]}
    assert _sit(c, h, p2["id"])["situacao"] == "pago"
    assert c.get(f"{F}/contas/{banco['id']}/extrato", headers=h).json()["saldo_final"] == "-90.90"
    t = _lista(c, h, cliente_id=cli["id"])
    assert t["pago_mes"]["qtd"] == 3 and t["pago_mes"]["valor"] == "90.90"
    assert c.post(f"{F}/contas-pagar/{agrupada['id']}/reabrir", headers=h).status_code == 200
    assert _sit(c, h, p2["id"])["situacao"] == "aprovado" and _sit(c, h, b2["id"])["situacao"] == "aprovado"
    assert _sit(c, h, p1["id"])["situacao"] == "pago"

    # ---- excluir a conta no Financeiro: o pedido fica aprovado sem conta, e a tela gera de novo
    assert c.delete(f"{F}/contas-pagar/{agrupada['id']}", headers=h).status_code == 200
    assert _sit(c, h, p2["id"])["conta_pagar"] is None
    r = c.post("/api/reembolsos/gerar-conta", headers=h, json={"ids": [p2["id"], b2["id"]], "agrupar": True})
    assert r.status_code == 200 and len(r.json()["contas"]) == 1

    # auditoria
    for acao in ("faturamento.reembolso.pedir", "faturamento.reembolso.aprovar", "faturamento.reembolso.recusar",
                 "faturamento.reembolso.cancelar", "faturamento.reembolso.pagar"):
        assert c.get("/api/auditoria", headers=h, params={"acao": acao}).json()["total"] > 0, acao

    # limpa as contas em aberto (o banco é o mesmo dos outros testes)
    for x in _lista(c, h, cliente_id=cli["id"], situacao="aprovado")["itens"]:
        if x["conta_pagar"]:
            c.delete(f"{F}/contas-pagar/{x['conta_pagar']['id']}", headers=h)


def test_categoria_do_pedido_e_reembolso_sem_aprovador(cliente):  # noqa: F811
    c, h = cliente, _login(cliente)
    _cli, _contrato, caso = _base(c, h, "ReembCat")
    colab = _perfil(c, h, "Colaborador reembolso cat", ["timesheet.lancar"])
    _ana, h_ana, _ = _usuario_com_perfil(c, h, "ana.reembcat@cfme.com.br", colab["id"])
    op = c.get("/api/reembolsos/regras", headers=h_ana).json()  # qualquer usuário vê as categorias de despesa
    assert "categorias" in op, op
    assert op["categoria_padrao_id"] in {x["id"] for x in op["categorias"]}
    cat = c.post(f"{F}/categorias", headers=h, json={"nome": "Viagens reemb", "tipo": "despesa", "grupo_dre": "administrativas"}).json()
    sub = c.post(f"{F}/categorias/{cat['id']}/subcategorias", headers=h, json={"nome": "Uber"}).json()
    receita = c.post(f"{F}/categorias", headers=h, json={"nome": "Receita reemb", "tipo": "receita"}).json()
    base = {"caso_id": caso["id"], "data": HOJE, "tipo": "deslocamento", "descricao": "Uber fórum", "valor": "42.00"}

    # categoria de receita ou subcategoria de outra categoria: recusado
    assert c.post("/api/reembolsos/pedidos", headers=h_ana, json={**base, "fin_categoria_id": receita["id"]}).status_code == 400
    outra = op["categoria_padrao_id"]
    assert c.post("/api/reembolsos/pedidos", headers=h_ana, json={**base, "fin_categoria_id": outra,
                                                                    "fin_subcategoria_id": sub["id"]}).status_code == 400

    # a conta a pagar nasce na categoria/subcategoria do pedido
    r = c.post("/api/reembolsos/pedidos", headers=h_ana, json={**base, "fin_subcategoria_id": sub["id"]})
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["categoria_id"] == cat["id"] and p["categoria_nome"] == "Viagens reemb › Uber"
    c.post(f"/api/reembolsos/{p['id']}/comprovante", headers=h_ana, files={"arquivo": ("r.png", _png(), "image/png")})
    assert c.post("/api/reembolsos/aprovar", headers=h, json={"ids": [p["id"]]}).status_code == 200
    conta = c.get(f"{F}/contas-pagar/{_sit(c, h, p['id'])['conta_pagar']['id']}", headers=h).json()
    assert conta["rateio"][0]["categoria_id"] == cat["id"] and conta["rateio"][0]["subcategoria_id"] == sub["id"]

    # sem aprovador: com comprovante exigido, aprova sozinho quando o recibo chega
    assert c.put("/api/faturamento/config/reembolsos", headers=h,
                 json={"exige_comprovante": True, "exige_aprovacao": False, "limite": None}).status_code == 200
    assert c.get("/api/reembolsos/regras", headers=h_ana).json()["exige_aprovacao"] is False
    p2 = _pedir(c, h_ana, caso, "Táxi sem aprovador", "30.00", comprovante=False)
    assert _sit(c, h, p2["id"])["situacao"] == "pendente"
    c.post(f"/api/reembolsos/{p2['id']}/comprovante", headers=h_ana, files={"arquivo": ("r.png", _png(), "image/png")})
    x = _sit(c, h, p2["id"])
    assert x["situacao"] == "aprovado" and x["conta_pagar"] and x["decidido_por"] is None
    # sem comprovante exigido: aprovado já ao pedir
    c.put("/api/faturamento/config/reembolsos", headers=h, json={"exige_comprovante": False, "exige_aprovacao": False, "limite": None})
    r = c.post("/api/reembolsos/pedidos", headers=h_ana, json={**base, "descricao": "Pedágio"})
    assert r.status_code == 201 and r.json()["situacao"] == "aprovado" and r.json()["conta_pagar"]
    c.put("/api/faturamento/config/reembolsos", headers=h, json={"exige_comprovante": True, "exige_aprovacao": True, "limite": None})
