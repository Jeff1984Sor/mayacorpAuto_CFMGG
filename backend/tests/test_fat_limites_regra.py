"""Limites da regra por hora (`faturamento/limites.py`): mínimo/máximo por faturamento, banco de horas, crédito do
cliente, limite (teto) e estimativa da regra. Profissional a R$ 100/h: N horas = N × R$ 100."""

import io
from datetime import date, timedelta
from decimal import Decimal

import pytest

from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)

D = Decimal
_PESSOA: dict = {}
INICIO = date.today().replace(day=1)  # tudo no mês corrente (as faixas contam o mês do lançamento)
DE, ATE = INICIO.isoformat(), (INICIO + timedelta(days=27)).isoformat()


def _dia(n: int) -> str:
    return (INICIO + timedelta(days=n - 1)).isoformat()


def _cpf(base: str) -> str:
    def dv(nums: str) -> str:
        r = sum(int(n) * p for n, p in zip(nums, range(len(nums) + 1, 1, -1), strict=True)) % 11
        return "0" if r < 2 else str(11 - r)

    d1 = dv(base)
    return base + d1 + dv(base + d1)


def _cenario(c, h, sufixo: str):
    """Cliente + contrato + caso; um profissional a R$ 100/h (tabela "Limites", ligada ao contrato)."""
    if not _PESSOA:
        cargo = c.post("/api/config/cargos", headers=h, json={"nome": "Advogado (limites)"}).json()
        tab = c.post("/api/faturamento/tabelas", headers=h, json={"nome": "Limites", "itens": [
            {"cargo_id": cargo["id"], "valor_hora": "100.00"}]}).json()
        r = c.post("/api/config/usuarios", headers=h, json={
            "nome": "Prof limites", "email": "prof.limites@cfme.com.br", "perfil": "visualizador",
            "acesso_sistema": False, "cargo_id": cargo["id"], "cpf": _cpf("529982247"), "oab": None, "cep": "01310-100",
            "logradouro": "Av. Paulista", "numero_endereco": "1000", "bairro": "Bela Vista", "cidade": "São Paulo",
            "uf": "SP"})
        assert r.status_code == 200, r.text
        _PESSOA.update(id=r.json()["id"], tabela=tab["id"])
    cli = c.post("/api/nfse/tomadores", headers=h, json={
        "tipo": "PJ", "nome": f"Cliente Limites {sufixo}", "cidade": "São Paulo", "uf": "SP", "tipo_logradouro": "R",
        "logradouro": "RUA AUGUSTA", "numero": "100", "bairro": "CONSOLACAO", "cep": "01305000",
        "emails": [f"limites{sufixo.lower()}@cliente.com.br"]})
    assert cli.status_code in (200, 201), cli.text
    cli = cli.json()
    contrato = c.post("/api/faturamento/contratos", headers=h, json={
        "tomador_id": cli["id"], "nome": f"Consultivo {sufixo}", "tabela_preco_id": _PESSOA["tabela"]})
    assert contrato.status_code == 201, contrato.text
    contrato = contrato.json()
    caso = c.post(f"/api/faturamento/contratos/{contrato['id']}/casos", headers=h, json={"titulo": f"Caso {sufixo}"}).json()
    return cli, contrato, caso


def _regra(c, h, contrato, **limites) -> dict:
    r = c.post(f"/api/faturamento/contratos/{contrato['id']}/regras", headers=h, json={
        "tipo": "hora", "descricao": "Horas trabalhadas", "tabela_preco_id": _PESSOA["tabela"], **limites})
    assert r.status_code == 201, r.text
    return r.json()


def _hora(c, h, caso, dia: int, horas: float, descricao: str = "Trabalho") -> str:
    r = c.post(f"/api/faturamento/casos/{caso['id']}/timesheet", headers=h, json={
        "profissional_id": _PESSOA["id"], "data": _dia(dia), "minutos": int(horas * 60), "descricao": descricao})
    assert r.status_code == 201, r.text
    return f"ts:{r.json()['id']}"


def _pendentes(c, h, cli) -> tuple[dict, list]:
    dados = c.get("/api/faturamento/itens-a-faturar", headers=h, params={"de": DE, "ate": ATE, "cliente_ids": [cli["id"]]}).json()
    itens = {i["chave"]: i for cl in dados["clientes"] for ct in cl["contratos"] for i in ct["itens"]}
    resumos = [r for cl in dados["clientes"] for ct in cl["contratos"] for r in ct["limites"]]
    return itens, resumos


def _faturar(c, h, cli, chaves) -> list[dict]:
    r = c.post("/api/faturamento/faturar", headers=h, json={
        "aba": "honorarios", "de": DE, "ate": ATE, "cliente_ids": [cli["id"]], "chaves": list(chaves)})
    assert r.status_code == 200, r.text
    return r.json()["faturas"]


def _revisao(c, h, cli, chaves) -> dict:
    r = c.post("/api/faturamento/revisoes", headers=h, json={
        "aba": "honorarios", "de": DE, "ate": ATE, "cliente_ids": [cli["id"]], "chaves": list(chaves)})
    assert r.status_code == 201, r.text
    return c.get(f"/api/faturamento/revisoes/{r.json()[0]['id']}", headers=h).json()


def _aprovar(c, h, rev) -> dict:
    r = c.post(f"/api/faturamento/revisoes/{rev['id']}/aprovar", headers=h)
    assert r.status_code == 200, r.text
    return c.get(f"/api/nfse/faturas/{r.json()['fatura_id']}", headers=h).json()


def _saldos(c, h, regra) -> dict:
    r = c.get(f"/api/faturamento/regras/{regra['id']}/limites", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _itens_fatura(fid: int) -> list:
    from app.core.db import SessionLocal
    from app.modules.faturamento.models import FaturaItem

    with SessionLocal() as db:
        return [(i.tipo, i.chave_cobranca, i.valor, i.limite, i.descricao) for i in
                db.query(FaturaItem).filter(FaturaItem.fatura_id == fid).order_by(FaturaItem.id)]


def _lim(itens: dict, regra: dict, kind: str) -> dict:
    return itens[f"lim:{regra['id']}:{kind}"]


def _texto_pdf(conteudo: bytes) -> str:
    from pypdf import PdfReader

    return " ".join(pg.extract_text() for pg in PdfReader(io.BytesIO(conteudo)).pages)


# ---------------------------------------------------------------- sem limites: nada muda
def test_regra_sem_limites_igual_a_antes(cliente):  # noqa: F811
    h = _login(cliente)
    cli, contrato, caso = _cenario(cliente, h, "L0")
    regra = _regra(cliente, h, contrato)
    assert regra["limite_faturamento"] is False and regra["limite_regra"] is False and regra["limites"] is None
    a, b = _hora(cliente, h, caso, 2, 3), _hora(cliente, h, caso, 3, 12)
    itens, resumos = _pendentes(cliente, h, cli)
    assert set(itens) == {a, b} and resumos == []
    assert [itens[k]["valor"] for k in (a, b)] == ["300.00", "1200.00"]
    assert all(i["detalhe"] is None and not i["automatico"] and not i["oculto"] for i in itens.values())
    fats = _faturar(cliente, h, cli, [a, b])
    assert len(fats) == 1 and fats[0]["valor"] == "1500.00"
    assert all(t == "hora" and lim is None for t, _, _, lim, _ in _itens_fatura(fats[0]["id"]))
    assert _saldos(cliente, h, regra)["movimentos"] == []
    assert _pendentes(cliente, h, cli)[0] == {}


def test_validacao_dos_limites(cliente):  # noqa: F811
    h = _login(cliente)
    _, contrato, _ = _cenario(cliente, h, "LV")
    url = f"/api/faturamento/contratos/{contrato['id']}/regras"

    def erro(**kw):
        r = cliente.post(url, headers=h, json={"tipo": "hora", "descricao": "Horas", **kw})
        assert r.status_code == 422, r.text
        return r.text

    assert "mínimo, o valor máximo" in erro(limite_faturamento=True)
    assert "não pode ser maior" in erro(limite_faturamento=True, limite_minimo="500", limite_maximo="100")
    assert "limite de crédito do banco" in erro(limite_faturamento=True, limite_maximo="100", limite_banco=True)
    assert "limite para faturamento da regra" in erro(limite_regra=True)
    # padrões: excedente → banco; mínimo → com crédito; limite da regra → limitar com desconto
    r = cliente.post(url, headers=h, json={"tipo": "hora", "descricao": "Horas", "limite_faturamento": True,
                                          "limite_minimo": "100", "limite_maximo": "900", "limite_regra": True,
                                          "limite_regra_valor": "5000", "limite_desconto": "zero"})
    assert r.status_code == 201, r.text
    j = r.json()
    assert (j["limite_excedente"], j["limite_desconto"], j["limite_complemento"]) == ("banco", None, "credito")
    assert (j["limite_regra_modo"], j["limite_regra_forma"]) == ("limitar", "desconto")
    # outra regra que não é por hora não guarda limites
    r = cliente.post(url, headers=h, json={"tipo": "fixo", "descricao": "Êxito", "valor": "10", "data_pagamento": DE,
                                          "limite_faturamento": True, "limite_maximo": "5"})
    assert r.status_code == 201 and r.json()["limite_faturamento"] is False and r.json()["limite_maximo"] is None


# ---------------------------------------------------------------- mínimo por faturamento
def test_minimo_com_credito_usado_depois_e_estorno(cliente):  # noqa: F811
    h = _login(cliente)
    cli, contrato, caso = _cenario(cliente, h, "LMIN")
    regra = _regra(cliente, h, contrato, limite_faturamento=True, limite_minimo="1000", limite_complemento="credito")
    a = _hora(cliente, h, caso, 1, 4)
    itens, _ = _pendentes(cliente, h, cli)
    comp = _lim(itens, regra, "complem")
    assert comp["valor"] == "600.00" and comp["automatico"] and comp["tipo"] == "limite"
    assert "complemento do valor mínimo" in comp["descricao"]
    assert "Mínimo de R$ 1.000,00 no faturamento: trabalhado R$ 400,00, complemento de R$ 600,00" in comp["detalhe"]
    assert "vira crédito do cliente" in comp["detalhe"]
    # a linha automática não precisa ser marcada: vem sozinha com as horas escolhidas
    rev = _revisao(cliente, h, cli, [a])
    assert rev["total"] == "1000.00"
    assert {i["chave"] for i in rev["itens"]} == {a, f"lim:{regra['id']}:complem"}
    assert rev["limites"][0]["regra_id"] == regra["id"] and rev["limites"][0]["credito"] == "0.00"
    fat1 = _aprovar(cliente, h, rev)
    assert fat1["valor"] == "1000.00"
    s = _saldos(cliente, h, regra)
    assert s["resumo"]["credito"] == "600.00"
    assert [(m["tipo"], m["sentido"], m["valor"], m["fatura_codigo"]) for m in s["movimentos"]] == [
        ("credito", "entrada", "600.00", fat1["codigo"])]

    # faturamento seguinte acima do mínimo: o crédito é abatido sem descer do mínimo
    b = _hora(cliente, h, caso, 5, 15)
    itens, resumos = _pendentes(cliente, h, cli)
    usa = _lim(itens, regra, "creduso")
    assert usa["valor"] == "-500.00" and "R$ 500,00 abatidos" in usa["detalhe"] and "saldo passa a R$ 100,00" in usa["detalhe"]
    assert resumos[0]["credito"] == "600.00"
    fat2 = _faturar(cliente, h, cli, [b])[0]
    assert fat2["valor"] == "1000.00"
    assert _saldos(cliente, h, regra)["resumo"]["credito"] == "100.00"
    chaves = [ch for t, ch, *_ in _itens_fatura(fat2["id"]) if t == "limite"]
    assert chaves == [f"lim:{regra['id']}:creduso:{fat2['id']}"]

    # cancelar a fatura estorna o movimento dela e as horas voltam
    r = cliente.post(f"/api/faturamento/faturas/{fat2['id']}/cancelar", headers=h, json={"motivo": "teste dos limites"})
    assert r.status_code == 200, r.text
    s = _saldos(cliente, h, regra)
    assert s["resumo"]["credito"] == "600.00"
    assert s["movimentos"][0]["estorno"] and s["movimentos"][0]["sentido"] == "entrada"
    assert b in _pendentes(cliente, h, cli)[0]
    # o estorno é uma vez só
    from app.core.db import SessionLocal
    from app.modules.faturamento import limites
    from app.modules.rpa_nfse.models import Fatura

    with SessionLocal() as db:
        assert limites.estornar(db, db.get(Fatura, fat2["id"])) == 0


def test_minimo_sem_credito(cliente):  # noqa: F811
    h = _login(cliente)
    cli, contrato, caso = _cenario(cliente, h, "LMIN2")
    regra = _regra(cliente, h, contrato, limite_faturamento=True, limite_minimo="1000", limite_complemento="simples")
    a = _hora(cliente, h, caso, 1, 2)
    itens, _ = _pendentes(cliente, h, cli)
    assert _lim(itens, regra, "complem")["valor"] == "800.00" and "sem crédito" in _lim(itens, regra, "complem")["detalhe"]
    fat = _faturar(cliente, h, cli, [a])[0]
    assert fat["valor"] == "1000.00"
    assert _saldos(cliente, h, regra)["movimentos"] == []
    # depois, acima do mínimo, nada é abatido
    b = _hora(cliente, h, caso, 2, 12)
    itens, _ = _pendentes(cliente, h, cli)
    assert set(itens) == {b} and itens[b]["valor"] == "1200.00"


# ---------------------------------------------------------------- máximo por faturamento
def test_maximo_com_banco_de_horas_e_limite_do_banco(cliente):  # noqa: F811
    h = _login(cliente)
    cli, contrato, caso = _cenario(cliente, h, "LBAN")
    regra = _regra(cliente, h, contrato, limite_faturamento=True, limite_maximo="1000", limite_excedente="banco",
                   limite_banco=True, limite_banco_valor="700")
    a = _hora(cliente, h, caso, 1, 15)
    itens, _ = _pendentes(cliente, h, cli)
    banco = _lim(itens, regra, "banco")
    assert banco["valor"] == "-500.00"
    assert banco["detalhe"] == ("Teto de R$ 1.000,00 no faturamento (trabalhado R$ 1.500,00): R$ 500,00 excedentes "
                                "foram para o banco de horas (saldo passa a R$ 500,00).")
    assert itens[a]["valor"] == "1500.00"  # a hora continua com o valor cheio; o excedente sai na linha
    fat1 = _faturar(cliente, h, cli, [a])[0]
    assert fat1["valor"] == "1000.00"
    assert _saldos(cliente, h, regra)["resumo"]["banco"] == "500.00"

    # passou de novo: só cabem R$ 200 no banco (limite de R$ 700); o resto é desconto perdido
    b = _hora(cliente, h, caso, 2, 18)
    itens, _ = _pendentes(cliente, h, cli)
    det = _lim(itens, regra, "banco")["detalhe"]
    assert "R$ 200,00 excedentes foram para o banco de horas (saldo passa a R$ 700,00)" in det
    assert "R$ 600,00 viraram desconto: o banco chegou ao limite de crédito de R$ 700,00" in det
    fat2 = _faturar(cliente, h, cli, [b])[0]
    assert fat2["valor"] == "1000.00"
    assert _saldos(cliente, h, regra)["resumo"]["banco"] == "700.00"

    # abaixo do teto: o banco é cobrado até completar o máximo
    c_ = _hora(cliente, h, caso, 3, 4)
    itens, _ = _pendentes(cliente, h, cli)
    uso = _lim(itens, regra, "bancouso")
    assert uso["valor"] == "600.00" and "banco de horas (valores de faturamentos anteriores)" in uso["descricao"]
    rev = _revisao(cliente, h, cli, [c_])
    assert rev["total"] == "1000.00"
    assert next(i for i in rev["itens"] if i["automatico"])["detalhe"] == uso["detalhe"]
    _aprovar(cliente, h, rev)
    s = _saldos(cliente, h, regra)
    assert s["resumo"]["banco"] == "100.00"
    assert [(m["sentido"], m["valor"]) for m in reversed(s["movimentos"])] == [
        ("entrada", "500.00"), ("entrada", "200.00"), ("saida", "600.00")]

    # ajuste manual: só do administrador, com motivo; saída não passa do saldo
    url = f"/api/faturamento/regras/{regra['id']}/limites/ajuste"
    r = cliente.post(url, headers=h, json={"tipo": "banco", "sentido": "saida", "valor": "400", "motivo": "acerto"})
    assert r.status_code == 400 and "saldo é R$ 100,00" in r.text
    r = cliente.post(url, headers=h, json={"tipo": "banco", "sentido": "entrada", "valor": "700", "motivo": "acerto"})
    assert r.status_code == 400 and "limite de crédito" in r.text
    r = cliente.post(url, headers=h, json={"tipo": "banco", "sentido": "saida", "valor": "50", "motivo": "Combinado com o cliente"})
    assert r.status_code == 201, r.text
    assert r.json()["resumo"]["banco"] == "50.00" and r.json()["movimentos"][0]["manual"]
    assert "Ajuste manual: Combinado com o cliente" == r.json()["movimentos"][0]["descricao"]
    hop = _login(cliente, "operador@cfme.com.br")
    assert cliente.post(url, headers=hop, json={"tipo": "banco", "sentido": "saida", "valor": "1", "motivo": "x y z"}).status_code == 403


@pytest.mark.parametrize("modo", ["total", "zero", "oculto"])
def test_maximo_com_desconto(cliente, modo):  # noqa: F811
    h = _login(cliente)
    cli, contrato, caso = _cenario(cliente, h, f"LDES{modo}")
    regra = _regra(cliente, h, contrato, limite_faturamento=True, limite_maximo="1000", limite_excedente="desconto",
                   limite_desconto=modo)
    a, b = _hora(cliente, h, caso, 1, 5, "Parecer"), _hora(cliente, h, caso, 2, 5, "Reunião")
    c_ = _hora(cliente, h, caso, 3, 2, "Revisão final do contrato")
    itens, _ = _pendentes(cliente, h, cli)
    if modo == "total":
        assert _lim(itens, regra, "desconto")["valor"] == "-200.00"
        assert "R$ 200,00 concedidos como desconto sobre o valor total" in _lim(itens, regra, "desconto")["detalhe"]
        assert [itens[k]["valor"] for k in (a, b, c_)] == ["500.00", "500.00", "200.00"]
    else:
        assert not any(i["automatico"] for i in itens.values())
        assert [itens[k]["valor"] for k in (a, b, c_)] == ["500.00", "500.00", "0.00"]
        rotulo = "Não demonstrada na nota" if modo == "oculto" else "Valor zerado"
        assert itens[c_]["detalhe"] == f"{rotulo}: passou do teto de R$ 1.000,00 do faturamento (seria R$ 200,00)."
        assert itens[c_]["oculto"] is (modo == "oculto")

    # na revisão: tirar a hora excedente refaz o cálculo; pôr de volta, corta de novo
    rev = _revisao(cliente, h, cli, [a, b, c_])
    assert rev["total"] == "1000.00"
    item_c = next(i for i in rev["itens"] if i["chave"] == c_)
    r = cliente.patch(f"/api/faturamento/revisoes/{rev['id']}/itens/{item_c['id']}", headers=h, json={"excluido": True})
    assert r.status_code == 200, r.text
    assert r.json()["total"] == "1000.00" and not any(i["automatico"] for i in r.json()["itens"])
    assert all(i["valor"] == "500.00" for i in r.json()["itens"] if not i["excluido"])
    r = cliente.patch(f"/api/faturamento/revisoes/{rev['id']}/itens/{item_c['id']}", headers=h, json={"excluido": False})
    assert r.json()["total"] == "1000.00"
    fat = _aprovar(cliente, h, rev)
    assert fat["valor"] == "1000.00"
    linhas = _itens_fatura(fat["id"])
    if modo == "total":
        assert [(t, v) for t, _, v, *_ in linhas if t == "limite"] == [("limite", D("-200.00"))]
    else:
        hora_c = next(x for x in linhas if x[4] == "Revisão final do contrato")
        assert hora_c[2] == 0 and bool(hora_c[3]["oculto"]) is (modo == "oculto")
    pdf = cliente.get(f"/api/nfse/faturas/{fat['id']}/pdf", headers=h)
    assert pdf.status_code == 200
    assert ("Revisão final do contrato" in _texto_pdf(pdf.content)) is (modo != "oculto")
    # nada volta para Itens a faturar (nem a hora escondida)
    assert _pendentes(cliente, h, cli)[0] == {}


# ---------------------------------------------------------------- limite da regra inteira
@pytest.mark.parametrize("forma", ["desconto", "zero", "oculto"])
def test_limite_da_regra_limitando(cliente, forma):  # noqa: F811
    h = _login(cliente)
    cli, contrato, caso = _cenario(cliente, h, f"LTET{forma}")
    regra = _regra(cliente, h, contrato, limite_regra=True, limite_regra_valor="1000", limite_regra_modo="limitar",
                   limite_regra_forma=forma)
    fat1 = _faturar(cliente, h, cli, [_hora(cliente, h, caso, 1, 8)])[0]
    assert fat1["valor"] == "800.00"
    a, b = _hora(cliente, h, caso, 2, 3), _hora(cliente, h, caso, 3, 2)  # 500, cabem 200
    itens, resumos = _pendentes(cliente, h, cli)
    assert resumos[0]["faturado"] == "800.00" and resumos[0]["pct"] == "80.00"
    assert resumos[0]["pct_com_este"] == "100.00" and resumos[0]["alerta"] == "atencao"  # limitado: chega a 100%, não passa
    if forma == "desconto":
        teto = _lim(itens, regra, "teto")
        assert teto["valor"] == "-300.00" and "já faturado R$ 800,00, cabiam R$ 200,00" in teto["detalhe"]
    else:
        assert [itens[k]["valor"] for k in (a, b)] == ["200.00", "0.00"]
        assert itens[a]["detalhe"] == "Valor reduzido em R$ 100,00: passou do limite da regra de R$ 1.000,00 (já faturado R$ 800,00)."
        assert itens[b]["oculto"] is (forma == "oculto")
    fat2 = _faturar(cliente, h, cli, [a, b])[0]
    assert fat2["valor"] == "200.00"
    assert _saldos(cliente, h, regra)["resumo"]["faturado"] == "1000.00"
    # limite esgotado: as horas novas não geram fatura de valor zero nem ficam paradas em Itens a faturar
    c_ = _hora(cliente, h, caso, 4, 1)
    itens, _ = _pendentes(cliente, h, cli)
    assert set(itens) - {c_} <= {f"lim:{regra['id']}:teto"}
    r = cliente.post("/api/faturamento/faturar", headers=h, json={
        "aba": "honorarios", "de": DE, "ate": ATE, "cliente_ids": [cli["id"]], "chaves": [c_]})
    assert r.status_code == 200 and r.json()["faturas"] == []
    assert _pendentes(cliente, h, cli)[0] == {}


def test_limite_da_regra_como_estimativa(cliente):  # noqa: F811
    h = _login(cliente)
    cli, contrato, caso = _cenario(cliente, h, "LEST")
    regra = _regra(cliente, h, contrato, limite_regra=True, limite_regra_valor="1000", limite_regra_modo="estimativa",
                   limite_regra_forma="zero")
    assert regra["limite_regra_forma"] is None  # estimativa não limita: a forma não vale
    assert regra["limites"]["texto"] == "Faturado R$ 0,00 de R$ 1.000,00 estimados (0%)"
    a = _hora(cliente, h, caso, 1, 7)
    itens, resumos = _pendentes(cliente, h, cli)
    assert resumos[0]["pct_com_este"] == "70.00" and resumos[0]["alerta"] is None
    _faturar(cliente, h, cli, [a])
    b = _hora(cliente, h, caso, 2, 6)
    itens, resumos = _pendentes(cliente, h, cli)
    assert set(itens) == {b} and itens[b]["valor"] == "600.00"  # não limita nada
    assert resumos[0]["pct"] == "70.00" and resumos[0]["pct_com_este"] == "130.00" and resumos[0]["alerta"] == "excedido"
    assert "Faturado R$ 700,00 de R$ 1.000,00 estimados (70%); com este faturamento, 130%" == resumos[0]["texto"]
    rev = _revisao(cliente, h, cli, [b])
    assert rev["total"] == "600.00" and rev["limites"][0]["alerta"] == "excedido"
    assert _aprovar(cliente, h, rev)["valor"] == "600.00"
    regras = cliente.get("/api/faturamento/regras", headers=h, params={"contrato_id": contrato["id"]}).json()
    assert regras[0]["limites"]["faturado"] == "1300.00" and regras[0]["limites"]["alerta"] == "excedido"


# ---------------------------------------------------------------- sem dupla cobrança e faixas
def test_nada_cobrado_duas_vezes(cliente):  # noqa: F811
    h = _login(cliente)
    cli, contrato, caso = _cenario(cliente, h, "LDUP")
    regra = _regra(cliente, h, contrato, limite_faturamento=True, limite_minimo="500")
    a = _hora(cliente, h, caso, 1, 1)
    itens, _ = _pendentes(cliente, h, cli)
    fat = _faturar(cliente, h, cli, list(itens))[0]  # mandar a linha automática junto não muda nada
    assert fat["valor"] == "500.00"
    r = cliente.post("/api/faturamento/faturar", headers=h, json={
        "aba": "honorarios", "de": DE, "ate": ATE, "cliente_ids": [cli["id"]], "chaves": [a, f"lim:{regra['id']}:complem"]})
    assert r.status_code == 400
    # só a linha automática, sem horas: não há o que faturar
    _hora(cliente, h, caso, 2, 1)
    r = cliente.post("/api/faturamento/faturar", headers=h, json={
        "aba": "honorarios", "de": DE, "ate": ATE, "cliente_ids": [cli["id"]], "chaves": [f"lim:{regra['id']}:complem"]})
    assert r.status_code == 400
    # a linha da fatura tem chave única por regra × fatura
    from app.core.db import SessionLocal
    from app.modules.faturamento.models import FaturaItem

    with SessionLocal() as db:
        chaves = [i.chave_cobranca for i in db.query(FaturaItem).filter(FaturaItem.regra_id == regra["id"], FaturaItem.tipo == "limite")]
    assert chaves == [f"lim:{regra['id']}:complem:{fat['id']}"]


def test_limites_sobre_as_faixas(cliente):  # noqa: F811
    """0–10 h valor fixo de R$ 2.000; acima, R$ 300/h. O teto de R$ 2.500 vale sobre o valor já com as faixas."""
    h = _login(cliente)
    cli, contrato, caso = _cenario(cliente, h, "LFX")
    r = cliente.post(f"/api/faturamento/contratos/{contrato['id']}/regras", headers=h, json={
        "tipo": "hora", "descricao": "Horas por faixa", "faixas": [
            {"de": 0, "ate": 10, "forma": "fixo", "valor": "2000"}, {"de": 10, "ate": None, "forma": "hora", "valor": "300"}],
        "limite_faturamento": True, "limite_maximo": "2500", "limite_excedente": "desconto", "limite_desconto": "total"})
    assert r.status_code == 201, r.text
    regra = r.json()
    a, b = _hora(cliente, h, caso, 1, 8), _hora(cliente, h, caso, 2, 6)
    itens, _ = _pendentes(cliente, h, cli)
    fixo = f"faixa:{regra['id']}:{INICIO:%Y-%m}:1"
    assert [itens[k]["valor"] for k in (fixo, a, b)] == ["2000.00", "0.00", "1200.00"]
    desc = _lim(itens, regra, "desconto")
    assert desc["valor"] == "-700.00" and "trabalhado R$ 3.200,00" in desc["detalhe"]
    assert "faixa acima de 10 h: 4 h × R$ 300,00" in itens[b]["detalhe"]  # o detalhe das faixas continua
    rev = _revisao(cliente, h, cli, [a, b, fixo])
    assert rev["total"] == "2500.00"
    fat = _aprovar(cliente, h, rev)
    assert fat["valor"] == "2500.00"
    assert _pendentes(cliente, h, cli)[0] == {}
