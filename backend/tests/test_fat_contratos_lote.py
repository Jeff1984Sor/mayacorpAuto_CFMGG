"""Cobrança do contrato: alteração em lote (aba Contratos do cliente), vencimento/forma/revisor do contrato usados na
fatura e na revisão, e o "Alterar" do Fluxo de Faturamento (só nesta fatura ou também no contrato/caso)."""

from datetime import date, timedelta

from app.modules.faturamento import contrato_cobranca as cc
from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)

F = "/api/faturamento"


def _cliente(c, h, nome: str) -> dict:
    r = c.post("/api/nfse/tomadores", headers=h, json={
        "tipo": "PJ", "nome": nome, "cidade": "São Paulo", "uf": "SP", "tipo_logradouro": "R", "logradouro": "RUA X",
        "numero": "1", "bairro": "CENTRO", "cep": "01001000", "emails": ["fin@lote.com.br"]})
    assert r.status_code in (200, 201), r.text
    return r.json()


def _contrato(c, h, tomador_id: int, nome: str, **extra) -> dict:
    r = c.post(f"{F}/contratos", headers=h, json={"tomador_id": tomador_id, "nome": nome, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def _usuarios(c, h) -> tuple[int, int]:
    eu = c.get("/api/auth/me", headers=h).json()["id"]
    outro = next(p["id"] for p in c.get(f"{F}/profissionais", headers=h, params={"todos": True}).json() if p["id"] != eu)
    return eu, outro


def test_vencimento_do_contrato_calculado():
    base = date(2026, 1, 20)
    padrao = {"padrao_dias": 10, "padrao_emissao": False}
    assert cc.calcular(base, None, None, None, **padrao) == date(2026, 1, 30)
    assert cc.calcular(base, "padrao", None, None, padrao_dias=10, padrao_emissao=True) == base
    assert cc.calcular(base, "emissao", None, None, **padrao) == base
    assert cc.calcular(base, "dias", 25, None, **padrao) == date(2026, 2, 14)
    assert cc.calcular(base, "dia_mes", 25, None, **padrao) == date(2026, 1, 25)  # ainda neste mês
    assert cc.calcular(base, "dia_mes", 5, None, **padrao) == date(2026, 2, 5)  # já passou: o do mês seguinte
    assert cc.calcular(base, "dia_mes", 31, None, **padrao) == date(2026, 1, 31)
    assert cc.calcular(date(2026, 2, 10), "dia_mes", 31, None, **padrao) == date(2026, 2, 28)  # mês sem o dia
    assert cc.calcular(base, "data", None, date(2026, 3, 3), **padrao) == date(2026, 3, 3)


def test_alterar_contratos_em_lote(cliente):  # noqa: F811
    h = _login(cliente)
    eu, outro_usuario = _usuarios(cliente, h)
    cli = _cliente(cliente, h, "Cliente Lote Contratos")
    pagador = _cliente(cliente, h, "Holding Lote Pagadora")
    a = _contrato(cliente, h, cli["id"], "Lote A", observacao="obs A", data_inicio="2026-01-01")
    b = _contrato(cliente, h, cli["id"], "Lote B", observacao="obs B", forma_pagamento="boleto")
    c = _contrato(cliente, h, cli["id"], "Lote C (fica de fora)")

    # só os campos ligados mudam: forma de pagamento, vencimento e revisor; a observação de cada um fica
    r = cliente.post(f"{F}/contratos/alterar-lote", headers=h, json={"ids": [a["id"], b["id"]], "campos": {
        "forma_pagamento": "pix", "vencimento_modo": "dia_mes", "vencimento_dia": 15, "revisor_id": outro_usuario}})
    assert r.status_code == 200, r.text
    assert r.json()["alterados"] == 2
    assert set(next(x for x in r.json()["contratos"] if x["id"] == a["id"])["mudancas"]) == {"Forma de pagamento", "Vencimento", "Revisor"}
    na, nb, nc = (cliente.get(f"{F}/contratos/{x['id']}", headers=h).json() for x in (a, b, c))
    assert (na["forma_pagamento"], na["vencimento_modo"], na["vencimento_dia"], na["revisor_id"]) == ("pix", "dia_mes", 15, outro_usuario)
    assert nb["forma_pagamento"] == "pix" and nb["revisor_nome"]
    assert (na["observacao"], nb["observacao"]) == ("obs A", "obs B")  # campo não ligado: cada um como estava
    assert nc["forma_pagamento"] is None and nc["revisor_id"] is None  # não selecionado

    # pagadores em lote: substitui a lista de todos (mesma validação do formulário)
    r = cliente.post(f"{F}/contratos/alterar-lote", headers=h, json={"ids": [a["id"], b["id"]], "campos": {
        "pagadores": [{"tomador_id": cli["id"], "percentual": "70"}, {"tomador_id": pagador["id"], "percentual": "20"}]}})
    assert r.status_code == 400 and "100%" in r.json()["detail"]
    r = cliente.post(f"{F}/contratos/alterar-lote", headers=h, json={"ids": [a["id"], b["id"]], "campos": {
        "pagadores": [{"tomador_id": cli["id"], "percentual": "70"}, {"tomador_id": pagador["id"], "percentual": "30"}],
        "observacao": None}})
    assert r.status_code == 200, r.text
    for x in (a, b):
        ct = cliente.get(f"{F}/contratos/{x['id']}", headers=h).json()
        assert [(p["tomador_id"], p["percentual"]) for p in ct["pagadores"]] == [(cli["id"], "70.00"), (pagador["id"], "30.00")]
        assert ct["observacao"] is None and ct["forma_pagamento"] == "pix"  # o lote anterior continua valendo

    # de novo, igual: nada muda, sem auditoria nova
    r = cliente.post(f"{F}/contratos/alterar-lote", headers=h, json={"ids": [a["id"]], "campos": {
        "pagadores": [{"tomador_id": cli["id"], "percentual": "70"}, {"tomador_id": pagador["id"], "percentual": "30"}]}}).json()
    assert (r["alterados"], r["sem_mudanca"]) == (0, 1)
    r = cliente.post(f"{F}/contratos/alterar-lote", headers=h, json={"ids": [a["id"]], "campos": {"forma_pagamento": "pix"}}).json()
    assert (r["alterados"], r["sem_mudanca"]) == (0, 1)

    # fim antes do início de um deles: nada é gravado em nenhum
    r = cliente.post(f"{F}/contratos/alterar-lote", headers=h, json={"ids": [a["id"], b["id"]], "campos": {
        "data_fim": "2025-12-31", "ativo": False}})
    assert r.status_code == 400 and "Lote A" in r.json()["detail"]
    assert cliente.get(f"{F}/contratos/{b['id']}", headers=h).json()["ativo"] is True
    # encerrar em lote
    r = cliente.post(f"{F}/contratos/alterar-lote", headers=h, json={"ids": [a["id"], b["id"]], "campos": {
        "data_fim": "2026-12-31", "ativo": False}})
    assert r.status_code == 200 and r.json()["alterados"] == 2
    assert cliente.get(f"{F}/contratos/{a['id']}", headers=h).json()["ativo"] is False

    # auditoria por contrato, com antes/depois
    aud = cliente.get("/api/auditoria", headers=h, params={"acao": "faturamento.contrato.alterar_lote"})
    if aud.status_code == 200:
        itens = aud.json()["itens"] if isinstance(aud.json(), dict) else aud.json()
        assert any(str(i.get("entidade_id")) == str(a["id"]) for i in itens)

    # nada ligado, contrato de outro escritório/inexistente
    assert cliente.post(f"{F}/contratos/alterar-lote", headers=h, json={"ids": [a["id"]], "campos": {}}).status_code == 400
    assert cliente.post(f"{F}/contratos/alterar-lote", headers=h, json={"ids": [999999], "campos": {"ativo": True}}).status_code == 404

    # PUT do formulário sem os campos novos (tela antiga) não apaga a cobrança
    r = cliente.put(f"{F}/contratos/{c['id']}", headers=h, json={"tomador_id": cli["id"], "nome": "Lote C", "forma_pagamento": "cartao"})
    assert r.json()["forma_pagamento"] == "cartao"
    r = cliente.put(f"{F}/contratos/{c['id']}", headers=h, json={"tomador_id": cli["id"], "nome": "Lote C renomeado"})
    assert r.json()["forma_pagamento"] == "cartao"

    # sem permissão de editar contratos: 403 no servidor
    vis = _login(cliente, "visualizador@cfme.com.br")
    assert cliente.post(f"{F}/contratos/alterar-lote", headers=vis, json={"ids": [a["id"]], "campos": {"ativo": True}}).status_code == 403


def _regra_fixa(c, h, contrato_id: int, descricao: str, valor: str = "1000.00") -> None:
    r = c.post(f"{F}/contratos/{contrato_id}/regras", headers=h, json={
        "tipo": "fixo", "descricao": descricao, "valor": valor, "data_pagamento": "2026-05-10"})
    assert r.status_code == 201, r.text


def _pendentes(c, h, cli_id: int) -> list[dict]:
    params = {"de": "2026-05-01", "ate": "2026-05-31", "cliente_ids": [cli_id]}
    r = c.get(f"{F}/itens-a-faturar", headers=h, params=params).json()["clientes"]
    return r[0]["contratos"][0]["itens"] if r else []


def _revisao(c, h, cli_id: int) -> int:
    itens = _pendentes(c, h, cli_id)
    r = c.post(f"{F}/revisoes", headers=h, json={"aba": "honorarios", "de": "2026-05-01", "ate": "2026-05-31",
                                                 "cliente_ids": [cli_id], "chaves": [i["chave"] for i in itens]})
    assert r.status_code == 201, r.text
    return r.json()[0]["id"]


def test_contrato_define_vencimento_forma_e_revisor(cliente):  # noqa: F811
    h = _login(cliente)
    _eu, outro_usuario = _usuarios(cliente, h)
    cli = _cliente(cliente, h, "Cliente Vencimento Contrato")
    ct = _contrato(cliente, h, cli["id"], "Contrato vencimento", vencimento_modo="dias", vencimento_dia=25,
                   forma_pagamento="transferencia", revisor_id=outro_usuario)
    assert ct["vencimento_modo"] == "dias" and ct["revisor_id"] == outro_usuario
    r = cliente.post(f"{F}/contratos", headers=h, json={"tomador_id": cli["id"], "nome": "xx", "vencimento_modo": "dia_mes",
                                                          "vencimento_dia": 40})
    assert r.status_code == 400 and "dia do mês" in r.json()["detail"], r.text
    _regra_fixa(cliente, h, ct["id"], "Parecer vencimento")
    itens = _pendentes(cliente, h, cli["id"])
    fats = cliente.post(f"{F}/faturar", headers=h, json={"aba": "honorarios", "de": "2026-05-01", "ate": "2026-05-31",
                                                         "cliente_ids": [cli["id"]], "chaves": [itens[0]["chave"]]}).json()["faturas"]
    cob = cliente.get(f"{F}/faturas/{fats[0]['id']}/cobranca", headers=h).json()
    assert cob["vencimento_data"] == (date.today() + timedelta(days=25)).isoformat()
    assert cob["forma_pagamento"] == "transferencia"

    # revisão nova: o revisor do contrato vira o responsável; o do caso vence o do contrato
    _regra_fixa(cliente, h, ct["id"], "Consulta revisor")
    rid = _revisao(cliente, h, cli["id"])
    assert cliente.get(f"{F}/revisoes/{rid}", headers=h).json()["responsavel_id"] == outro_usuario
    cliente.post(f"{F}/revisoes/{rid}/descartar", headers=h, json={})
    eu = cliente.get("/api/auth/me", headers=h).json()["id"]
    caso = cliente.post(f"{F}/contratos/{ct['id']}/casos", headers=h, json={"titulo": "Caso revisor", "revisor_id": eu}).json()
    assert caso["revisor_id"] == eu
    cliente.post(f"{F}/casos/{caso['id']}/regras", headers=h, json={
        "tipo": "fixo", "descricao": "Do caso", "valor": "300.00", "data_pagamento": "2026-05-12"})
    params = {"de": "2026-05-01", "ate": "2026-05-31", "cliente_ids": [cli["id"]]}
    itens = cliente.get(f"{F}/itens-a-faturar", headers=h, params=params).json()["clientes"][0]["contratos"][0]["itens"]
    do_caso = next((i["chave"] for i in itens if "Do caso" in i["descricao"]), None)
    assert do_caso, itens
    rid = cliente.post(f"{F}/revisoes", headers=h, json={"aba": "honorarios", **params, "chaves": [do_caso]}).json()[0]["id"]
    assert cliente.get(f"{F}/revisoes/{rid}", headers=h).json()["responsavel_id"] == eu
    cliente.post(f"{F}/revisoes/{rid}/descartar", headers=h, json={})


def test_alterar_no_fluxo_so_nesta_fatura_e_no_contrato(cliente):  # noqa: F811
    h = _login(cliente)
    eu, outro_usuario = _usuarios(cliente, h)
    cli = _cliente(cliente, h, "Cliente Fluxo Alterar")
    pagador = _cliente(cliente, h, "Pagador Fluxo Alterar")
    ct = _contrato(cliente, h, cli["id"], "Contrato fluxo")
    _regra_fixa(cliente, h, ct["id"], "Mensal fluxo", "800.00")
    rid = _revisao(cliente, h, cli["id"])
    cob = cliente.get(f"{F}/revisoes/{rid}/cobranca", headers=h).json()
    assert cob["editavel"] and cob["pagadores"][0]["tomador_id"] == cli["id"] and cob["pode_contrato"]

    # só nesta fatura: o contrato não muda
    r = cliente.put(f"{F}/revisoes/{rid}/cobranca", headers=h, json={
        "pagadores": [{"tomador_id": pagador["id"], "percentual": "100"}], "vencimento_modo": "dias", "vencimento_dia": 7,
        "forma_pagamento": "pix", "responsavel_id": outro_usuario})
    assert r.status_code == 200, r.text
    assert r.json()["cobranca"]["pagadores_proprios"] and r.json()["cobranca"]["responsavel_id"] == outro_usuario
    ctr = cliente.get(f"{F}/contratos/{ct['id']}", headers=h).json()
    assert ctr["pagadores"] == [] and ctr["forma_pagamento"] is None and ctr["vencimento_modo"] is None and ctr["revisor_id"] is None
    # aprovar: a fatura sai com o que foi mudado na revisão
    rev = cliente.post(f"{F}/revisoes/{rid}/aprovar", headers=h).json()
    fid = rev["fatura_id"]
    fc = cliente.get(f"{F}/faturas/{fid}/cobranca", headers=h).json()
    assert fc["pagadores"][0]["tomador_id"] == pagador["id"] and fc["forma_pagamento"] == "pix"
    assert fc["vencimento_data"] == (date.today() + timedelta(days=7)).isoformat()

    # na fatura gerada: vencimento, forma e tomador; "também no contrato" leva a forma e o pagador
    r = cliente.put(f"{F}/faturas/{fid}/cobranca", headers=h, json={
        "vencimento_modo": "data", "vencimento_data": (date.today() + timedelta(days=40)).isoformat(),
        "forma_pagamento": "boleto", "tomador_id": cli["id"], "aplicar_contrato": True})
    assert r.status_code == 200, r.text
    assert "data fixa" in r.json()["mensagem"]
    fc = r.json()["cobranca"]
    assert fc["vencimento_data"] == (date.today() + timedelta(days=40)).isoformat() and fc["pagadores"][0]["tomador_id"] == cli["id"]
    ctr = cliente.get(f"{F}/contratos/{ct['id']}", headers=h).json()
    assert ctr["forma_pagamento"] == "boleto" and ctr["vencimento_modo"] is None
    assert ctr["pagadores"] == []  # o próprio cliente com 100% é o padrão
    pdf = cliente.get(f"/api/nfse/faturas/{fid}/pdf", headers=h)
    assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-"

    # revisão nova: também no contrato e no caso (revisor)
    caso = cliente.post(f"{F}/contratos/{ct['id']}/casos", headers=h, json={"titulo": "Caso fluxo"}).json()
    cliente.post(f"{F}/casos/{caso['id']}/regras", headers=h, json={
        "tipo": "fixo", "descricao": "Do caso fluxo", "valor": "200.00", "data_pagamento": "2026-05-15"})
    params = {"de": "2026-05-01", "ate": "2026-05-31", "cliente_ids": [cli["id"]]}
    itens = cliente.get(f"{F}/itens-a-faturar", headers=h, params=params).json()["clientes"][0]["contratos"][0]["itens"]
    rid2 = cliente.post(f"{F}/revisoes", headers=h, json={"aba": "honorarios", **params, "chaves": [i["chave"] for i in itens]}).json()[0]["id"]
    cob = cliente.get(f"{F}/revisoes/{rid2}/cobranca", headers=h).json()
    assert cob["caso_id"] == caso["id"] and cob["vencimento_modo"] is None
    r = cliente.put(f"{F}/revisoes/{rid2}/cobranca", headers=h, json={
        "responsavel_id": eu, "vencimento_modo": "dia_mes", "vencimento_dia": 20, "forma_pagamento": "cartao",
        "aplicar_contrato": True, "aplicar_caso": True})
    assert r.status_code == 200, r.text
    ctr = cliente.get(f"{F}/contratos/{ct['id']}", headers=h).json()
    assert (ctr["revisor_id"], ctr["vencimento_modo"], ctr["vencimento_dia"], ctr["forma_pagamento"]) == (eu, "dia_mes", 20, "cartao")
    assert cliente.get(f"{F}/casos/{caso['id']}", headers=h).json()["revisor_id"] == eu
    cob = r.json()["cobranca"]
    assert cob["vencimento_modo"] is None and cob["forma_pagamento"] is None  # a revisão segue o contrato
    cliente.post(f"{F}/revisoes/{rid2}/descartar", headers=h, json={})

    # permissões: visualizador não altera; sem poder editar contratos não propaga
    vis = _login(cliente, "visualizador@cfme.com.br")
    assert cliente.put(f"{F}/faturas/{fid}/cobranca", headers=vis, json={"forma_pagamento": "pix"}).status_code == 403
    assert cliente.get(f"{F}/faturas/{fid}/cobranca", headers=vis).status_code == 200

    # fatura paga não muda
    assert cliente.post(f"/api/nfse/faturas/{fid}/baixa", headers=h, json={"data": date.today().isoformat()}).status_code == 200
    fc = cliente.get(f"{F}/faturas/{fid}/cobranca", headers=h).json()
    assert not fc["editavel"] and "paga" in fc["motivo"]
    assert cliente.put(f"{F}/faturas/{fid}/cobranca", headers=h, json={"forma_pagamento": "pix"}).status_code == 400
