"""Regra de retenção de impostos (Configurações › Faturamento e ficha do cliente): sem retenção, com retenção (padrão,
o comportamento de antes) e gross up (o lançado é o líquido; a fatura e a nota saem com o bruto).
RPS desta suíte: 9981–9999."""

import io
from contextlib import contextmanager
from datetime import date
from decimal import Decimal

from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)

# PIS 0,65% + COFINS 3% + CSLL 1% + IR 1,5% = 6,15%
RETEM = {"ret_ir": "0.015", "ret_pis": "0.0065", "ret_cofins": "0.03", "ret_csll": "0.01", "retencao_pis_cofins": "3"}


def _cnpj(base: str) -> str:
    """CNPJ válido a partir de 12 dígitos."""
    def dv(nums: str, pesos: list[int]) -> str:
        r = sum(int(n) * p for n, p in zip(nums, pesos, strict=True)) % 11
        return "0" if r < 2 else str(11 - r)

    d1 = dv(base, [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    return base + d1 + dv(base + d1, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])


def _cpf(base: str) -> str:
    def dv(nums: str) -> str:
        r = sum(int(n) * p for n, p in zip(nums, range(len(nums) + 1, 1, -1), strict=True)) % 11
        return "0" if r < 2 else str(11 - r)

    d1 = dv(base)
    return base + d1 + dv(base + d1)


@contextmanager
def _rps_livres(primeiro: int):
    from app.core.db import SessionLocal
    from app.modules.rpa_nfse.models import Emissora

    with SessionLocal() as db:
        e = db.query(Emissora).order_by(Emissora.id).first()
        antes, e.prox_rps = e.prox_rps, primeiro
        db.commit()
        eid = e.id
    try:
        yield
    finally:
        with SessionLocal() as db:
            db.get(Emissora, eid).prox_rps = antes
            db.commit()


def _cliente(c, h, sufixo: str, doc: str, *, retem: bool = True, valor: str = "10000.00"):
    """Cliente com uma parcela fixa de hoje (`valor`) e, se `retem`, a regra fiscal de retenção de 6,15%."""
    cli = c.post("/api/nfse/tomadores", headers=h, json={
        "tipo": "PJ" if len(doc) == 14 else "PF", "nome": f"Cliente Retenção {sufixo}", "cpf_cnpj": doc,
        "cidade": "São Paulo", "uf": "SP", "tipo_logradouro": "R", "logradouro": "RUA AUGUSTA", "numero": "100",
        "bairro": "CONSOLACAO", "cep": "01305000", "emails": [f"retencao{sufixo}@cliente.com.br"]})
    assert cli.status_code in (200, 201), cli.text
    cli = cli.json()
    contrato = c.post("/api/faturamento/contratos", headers=h, json={"tomador_id": cli["id"], "nome": f"Consultivo {sufixo}"})
    assert contrato.status_code == 201, contrato.text
    caso = c.post(f"/api/faturamento/contratos/{contrato.json()['id']}/casos", headers=h,
                  json={"titulo": f"Parecer tributário {sufixo}"}).json()
    hoje = date.today().isoformat()
    r = c.post(f"/api/faturamento/casos/{caso['id']}/regras", headers=h, json={
        "tipo": "fixo", "descricao": f"Honorários do parecer {sufixo}", "valor": valor, "data_pagamento": hoje})
    assert r.status_code == 201, r.text
    if retem:
        emissora = c.get("/api/nfse/emissoras", headers=h).json()[0]
        r = c.post("/api/config/parametros-fiscais", headers=h, json={
            "emissora_id": emissora["id"], "escopo": "tomador", "tomador_id": cli["id"],
            "descricao": f"Retém {sufixo}", **RETEM})
        assert r.status_code in (200, 201), r.text
    return cli, {"de": hoje, "ate": hoje, "cliente_ids": [cli["id"]]}


def _revisao(c, h, params) -> dict:
    itens = c.get("/api/faturamento/itens-a-faturar", headers=h, params=params).json()["clientes"][0]["contratos"][0]["itens"]
    r = c.post("/api/faturamento/revisoes", headers=h, json={"aba": "honorarios", **params,
                                                            "chaves": [i["chave"] for i in itens]})
    assert r.status_code == 201, r.text
    return c.get(f"/api/faturamento/revisoes/{r.json()[0]['id']}", headers=h).json()


def _aprovar(c, h, rev) -> dict:
    r = c.post(f"/api/faturamento/revisoes/{rev['id']}/aprovar", headers=h)
    assert r.status_code == 200, r.text
    return c.get(f"/api/nfse/faturas/{r.json()['fatura_id']}", headers=h).json()


def _regra_cliente(c, h, tid: int, regra: str | None):
    r = c.put(f"/api/faturamento/clientes/{tid}/regra-retencao", headers=h, json={"regra_retencao": regra})
    assert r.status_code == 200, r.text
    return r.json()


def _emitir(c, h, fid: int, rps: int):
    """Monta o lote da NFS-e da fatura e devolve o XML (layout 2 de SP) do RPS montado."""
    from lxml import etree

    from app.core.db import SessionLocal
    from app.modules.rpa_nfse import tasks
    from app.modules.rpa_nfse.models import Rps
    from app.modules.rpa_nfse.prefeitura_sp import xml_layout2
    from tests.conftest import gerar_pfx

    with _rps_livres(rps):
        r = c.post("/api/faturamento/emitir-nfse", headers=h, json={"fatura_ids": [fid]})
    assert r.status_code == 200, r.text
    from app.core.certificados import carregar_pfx

    with SessionLocal() as db:
        rp = db.query(Rps).filter(Rps.numero == rps).order_by(Rps.id.desc()).first()
        assert rp.dados_json["fatura_id"] == fid
        pedido = xml_layout2.pedido_envio_lote(cnpj_remetente="11222333000181", ccm="12345678",
                                               rps=[tasks._rps_xml(rp)], cert=carregar_pfx(gerar_pfx(), "1234"))
        el = etree.fromstring(xml_layout2.para_bytes(pedido)).find(".//RPS")
        valores = {x.tag: x.text for x in el}
        c.delete(f"/api/nfse/importacoes/{rp.lote_id}", headers=h)  # não deixa lote pendurado para as outras suítes
        return rp.valor, valores


def _texto_pdf(conteudo: bytes) -> str:
    from pypdf import PdfReader

    return " ".join(pg.extract_text() for pg in PdfReader(io.BytesIO(conteudo)).pages)


# ---------------------------------------------------------------- a conta do gross up
def test_bruto_para_liquido_fecha_no_centavo():
    from app.modules.faturamento.retencao import GROSS_UP, bruto_para_liquido, calcular
    from app.modules.rpa_nfse.validator import calcular_retencoes

    doc = _cnpj("123456780001")
    params = {k: v for k, v in RETEM.items() if k.startswith("ret_")}
    # 10.000 ÷ (1 − 6,15%) = 10.655,30 → PIS 69,26 + COFINS 319,66 + CSLL 106,55 + IR 159,83 = 655,30
    bruto = bruto_para_liquido(Decimal("10000.00"), params, doc)
    assert bruto == Decimal("10655.30")
    assert bruto - sum(calcular_retencoes(bruto, params, doc).values()) == Decimal("10000.00")
    c = calcular(GROSS_UP, Decimal("10000.00"), params, doc)
    assert (c["bruto"], c["gross_up"], c["retencoes_total"], c["liquido"]) == (
        Decimal("10655.30"), Decimal("655.30"), Decimal("655.30"), Decimal("10000.00"))
    # muitos valores: o líquido nunca fica abaixo do lançado e quase sempre fecha exato
    exatos = 0
    for centavos in range(100, 2_000_000, 7919):
        liq = Decimal(centavos) / 100
        b = bruto_para_liquido(liq, params, doc)
        sobra = b - sum(calcular_retencoes(b, params, doc).values()) - liq
        assert Decimal(0) <= sobra <= Decimal("0.01"), (liq, b, sobra)
        exatos += sobra == 0
    assert exatos >= 240
    # pessoa física e alíquotas zero: bruto = líquido
    assert bruto_para_liquido(Decimal("10000.00"), params, _cpf("123456789")) == Decimal("10000.00")
    assert bruto_para_liquido(Decimal("10000.00"), {}, doc) == Decimal("10000.00")


# ---------------------------------------------------------------- as três regras, de ponta a ponta
def test_com_retencao_e_o_padrao_e_nao_muda_nada(cliente):  # noqa: F811
    h = _login(cliente)
    assert cliente.get("/api/faturamento/config", headers=h).json()["regra_retencao"] == "com"
    cli, params = _cliente(cliente, h, "Com", _cnpj("710000010001"))
    assert cliente.get(f"/api/faturamento/clientes/{cli['id']}/regra-retencao", headers=h).json() == {
        "tomador_id": cli["id"], "regra_retencao": None, "regra_escritorio": "com", "regra_valendo": "com"}
    rev = _revisao(cliente, h, params)
    assert rev["retencao"]["regra"] == "com"
    assert Decimal(rev["retencao"]["bruto"]) == Decimal("10000.00")
    assert Decimal(rev["retencao"]["liquido"]) == Decimal("9385.00")  # 10.000 − 615,00
    fat = _aprovar(cliente, h, rev)
    assert Decimal(fat["total"]) == Decimal("10000.00") and Decimal(fat["retencoes"]) == Decimal("615.00")
    assert Decimal(fat["valor_liquido"]) == Decimal("9385.00") and fat["regra_retencao"] == "com" and not fat["gross_up"]
    valor, xml = _emitir(cliente, h, fat["id"], 9981)
    assert valor == Decimal("10000.00") and xml["ValorFinalCobrado"] == "10000.00"
    assert (xml["ValorPIS"], xml["ValorCOFINS"], xml["ValorCSLL"], xml["ValorIR"]) == ("65.00", "300.00", "100.00", "150.00")
    assert xml["RetencaoPisCofins"] == "3"


def test_gross_up_do_cliente(cliente):  # noqa: F811
    h = _login(cliente)
    cli, params = _cliente(cliente, h, "Gross", _cnpj("720000020001"))
    assert _regra_cliente(cliente, h, cli["id"], "gross_up")["regra_valendo"] == "gross_up"
    rev = _revisao(cliente, h, params)
    p = rev["retencao"]
    assert p["regra"] == "gross_up"
    assert {k: Decimal(p[k]) for k in ("lancado", "bruto", "gross_up", "retencoes_total", "liquido")} == {
        "lancado": Decimal("10000.00"), "bruto": Decimal("10655.30"), "gross_up": Decimal("655.30"),
        "retencoes_total": Decimal("655.30"), "liquido": Decimal("10000.00")}
    assert {k: Decimal(v) for k, v in p["retencoes"].items()} == {
        "IR": Decimal("159.83"), "CSLL": Decimal("106.55"), "PIS": Decimal("69.26"), "COFINS": Decimal("319.66")}
    fat = _aprovar(cliente, h, rev)
    assert fat["regra_retencao"] == "gross_up"
    assert Decimal(fat["total"]) == Decimal("10655.30") and Decimal(fat["gross_up"]) == Decimal("655.30")
    assert Decimal(fat["retencoes"]) == Decimal("655.30") and Decimal(fat["valor_liquido"]) == Decimal("10000.00")
    # os itens continuam com o líquido lançado; o PDF mostra o acréscimo, o bruto e o valor a pagar
    from app.core.db import SessionLocal
    from app.modules.rpa_nfse.models import Fatura

    with SessionLocal() as db:
        assert sum(i.valor for i in db.get(Fatura, fat["id"]).itens) == Decimal("10000.00")
    texto = _texto_pdf(cliente.get(f"/api/nfse/faturas/{fat['id']}/pdf", headers=h).content)
    for trecho in ("Tributos retidos (gross up)", "R$ 655,30", "R$ 10.655,30", "R$ 10.000,00"):
        assert trecho in texto, (trecho, texto)
    # a nota sai com o bruto e as retenções normais; o texto termina com o líquido exato
    valor, xml = _emitir(cliente, h, fat["id"], 9982)
    assert valor == Decimal("10655.30") and xml["ValorFinalCobrado"] == "10655.30"
    assert (xml["ValorPIS"], xml["ValorCOFINS"], xml["ValorCSLL"], xml["ValorIR"]) == ("69.26", "319.66", "106.55", "159.83")
    assert "R$ 10.000,00" in xml["Discriminacao"]


def test_sem_retencao_do_cliente(cliente):  # noqa: F811
    h = _login(cliente)
    cli, params = _cliente(cliente, h, "Sem", _cnpj("730000030001"))
    _regra_cliente(cliente, h, cli["id"], "sem")
    rev = _revisao(cliente, h, params)
    assert rev["retencao"]["regra"] == "sem" and rev["retencao"]["retencoes"] == {}
    assert Decimal(rev["retencao"]["liquido"]) == Decimal("10000.00")
    fat = _aprovar(cliente, h, rev)
    assert Decimal(fat["total"]) == Decimal("10000.00") and Decimal(fat["retencoes"]) == 0
    assert Decimal(fat["valor_liquido"]) == Decimal("10000.00") and fat["regra_retencao"] == "sem"
    # mesmo com alíquotas nos Parâmetros fiscais, a nota vai sem nada retido
    valor, xml = _emitir(cliente, h, fat["id"], 9983)
    assert valor == Decimal("10000.00")
    assert {xml[t] for t in ("ValorPIS", "ValorCOFINS", "ValorINSS", "ValorIR", "ValorCSLL")} == {"0.00"}
    assert xml.get("RetencaoPisCofins") in (None, "0")
    assert "liquido" not in xml["Discriminacao"].lower()


def test_regra_do_escritorio_cliente_volta_ao_padrao_e_pessoa_fisica(cliente):  # noqa: F811
    h = _login(cliente)
    try:
        r = cliente.put("/api/faturamento/config", headers=h, json={"usa_contrato": True, "regra_retencao": "gross_up"})
        assert r.status_code == 200 and r.json()["regra_retencao"] == "gross_up", r.text
        # PUT sem a regra (tela antiga) não mexe nela
        assert cliente.put("/api/faturamento/config", headers=h, json={"usa_contrato": True}).json()["regra_retencao"] == "gross_up"
        assert cliente.put("/api/faturamento/config", headers=h, json={"regra_retencao": "outra"}).status_code == 422

        # pessoa física no gross up: não há retenção, bruto = líquido
        pf, params = _cliente(cliente, h, "PF", _cpf("741852963"), retem=False, valor="3000.00")
        rev = _revisao(cliente, h, params)
        assert rev["retencao"]["regra"] == "gross_up" and Decimal(rev["retencao"]["bruto"]) == Decimal("3000.00")
        fat = _aprovar(cliente, h, rev)
        assert Decimal(fat["total"]) == Decimal("3000.00") and not fat["gross_up"]
        assert Decimal(fat["valor_liquido"]) == Decimal("3000.00")

        # cliente que pediu "com retenção" fica com ela mesmo com o escritório em gross up; vazio volta ao padrão
        cli, params = _cliente(cliente, h, "Exc", _cnpj("740000040001"), valor="2000.00")
        assert _regra_cliente(cliente, h, cli["id"], "com")["regra_valendo"] == "com"
        fat = _aprovar(cliente, h, _revisao(cliente, h, params))
        assert Decimal(fat["total"]) == Decimal("2000.00") and Decimal(fat["valor_liquido"]) == Decimal("1877.00")
        assert _regra_cliente(cliente, h, cli["id"], None)["regra_valendo"] == "gross_up"

        # a fatura guarda a regra com que nasceu: mudar a configuração depois não mexe nela
        cliente.put("/api/faturamento/config", headers=h, json={"usa_contrato": True, "regra_retencao": "sem"})
        assert Decimal(cliente.get(f"/api/nfse/faturas/{fat['id']}", headers=h).json()["valor_liquido"]) == Decimal("1877.00")
    finally:
        cliente.put("/api/faturamento/config", headers=h, json={"usa_contrato": True, "regra_retencao": "com"})
    assert cliente.get("/api/faturamento/config", headers=h).json()["regra_retencao"] == "com"


def test_fatura_do_arquivo_lello_nao_muda(cliente):  # noqa: F811
    """Fatura que nasce da nota do arquivo (origem "nota", sem regra gravada) segue a retenção de sempre, mesmo
    com o cliente em "sem retenção": a regra só vale para o que sai de Itens a faturar / Revisão."""
    from app.core.db import SessionLocal
    from app.modules.faturamento import retencao
    from app.modules.rpa_nfse import fatura as faturas
    from app.modules.rpa_nfse.models import Emissora, Fatura, Tomador

    h = _login(cliente)
    cli, _ = _cliente(cliente, h, "Lello", _cnpj("750000050001"))
    _regra_cliente(cliente, h, cli["id"], "sem")
    with SessionLocal() as db:
        t = db.get(Tomador, cli["id"])
        e = db.query(Emissora).filter(Emissora.tenant_id == t.tenant_id).order_by(Emissora.id).first()
        f = Fatura(tenant_id=t.tenant_id, emissora_id=e.id, tomador_id=t.id, valor=Decimal("1000.00"),
                   desconto=Decimal(0), juros=Decimal(0), origem="nota")
        f.tomador, f.emissora, f.nfse = t, e, None
        assert retencao.regra_do_cliente(db, t.tenant_id, t) == "sem" and f.regra_retencao is None
        assert faturas.retencoes(db, f) == Decimal("61.50")
        f.regra_retencao = "sem"
        assert faturas.retencoes(db, f) == 0
        db.rollback()


def test_permissao_da_regra(cliente):  # noqa: F811
    h = _login(cliente)
    cli, _ = _cliente(cliente, h, "Perm", _cnpj("760000060001"), retem=False)
    perfil = cliente.post("/api/config/perfis", headers=h, json={
        "nome": "Só ver (retenção)", "permissoes": ["clientes.ver", "faturas.ver"]}).json()
    r = cliente.post("/api/config/usuarios", headers=h, json={
        "nome": "Leitor retenção", "email": "leitor.retencao@cfme.com.br", "perfil": "operador",
        "senha": "Senha@Forte2026", "perfil_acesso_id": perfil["id"]})
    assert r.status_code == 200, r.text
    lg = cliente.post("/api/auth/login", json={"email": "leitor.retencao@cfme.com.br", "senha": "Senha@Forte2026"}).json()
    hl = {"Authorization": "Bearer " + lg["access_token"]}
    url = f"/api/faturamento/clientes/{cli['id']}/regra-retencao"
    assert cliente.get(url, headers=hl).status_code == 200
    assert cliente.put(url, headers=hl, json={"regra_retencao": "sem"}).status_code == 403
    assert cliente.put("/api/faturamento/config", headers=hl, json={"regra_retencao": "sem"}).status_code == 403
    assert cliente.get(url, headers=h).json()["regra_retencao"] is None
    # auditoria da mudança
    _regra_cliente(cliente, h, cli["id"], "gross_up")
    from app.core.db import SessionLocal
    from app.core.models import Auditoria

    with SessionLocal() as db:
        assert db.query(Auditoria).filter(Auditoria.acao == "faturamento.cliente.retencao",
                                          Auditoria.entidade_id == str(cli["id"])).count() >= 1
