"""Mensalidade cobrada pelo Faturamento: preço negociado fora da tabela do plano.

Ligada, o plano nunca gera a mensalidade (nem a 1ª ao criar/dar acesso, nem a do dia 1, nem excedentes, nem cartão
recorrente) e o valor exibido é o das regras recorrentes do cliente no Faturamento do admin. Desligada, tudo como antes.
"""

import tempfile
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core import tenancy
from app.core.db import SessionLocal
from tests.test_api_fluxo import cliente  # noqa: F401  (fixture)

ADM = ("mf@mayacorp.com.br", "Maya@2026xx")
SENHA = "Acaadv@2026x"


@pytest.fixture(scope="module")
def painel(cliente):  # noqa: F811
    """Controle próprio deste arquivo: a CFME no banco principal e o admin MayaCorp num banco só dele."""
    from app.controle import models, service

    pasta = Path(tempfile.mkdtemp(prefix="mayajus-controle-mf-"))
    tenancy.forcar_controle(f"sqlite:///{(pasta / 'controle.db').as_posix()}")
    models._fabrica = None
    service.limpar_cache()
    service.migrar_controle()
    assert service.registrar_principal_se_faltar() == "cfme"
    service.provisionar("mcmf", "MayaCorp", admin_nome="Jefferson", admin_email=ADM[0], dominios=["admin.mf.test"],
                        tipo="mayacorp", admin_login="mfadm", admin_senha=ADM[1])
    yield cliente
    tenancy.forcar_controle(None)
    models._fabrica = None
    service.limpar_cache()


@pytest.fixture
def mp(monkeypatch):
    """Mercado Pago de mentira; e-mails guardados numa lista."""
    from app.controle import cobranca, mercadopago, service

    estado = {"assinaturas": [], "emails": []}

    class MPFalso(mercadopago.MercadoPago):
        def _chamar(self, metodo, caminho, json=None, chave=None):
            if caminho == "/users/me":
                return {"id": 1, "email": "contato@mayacorp.com.br"}
            if caminho == "/checkout/preferences":
                return {"id": f"pref-{json['external_reference']}", "init_point": f"https://mp.test/{json['external_reference']}"}
            if caminho.startswith("/preapproval/"):
                estado["assinaturas"].append((metodo, caminho, json))
                return {"id": caminho.rsplit("/", 1)[1], "status": "cancelled"}
            raise AssertionError(caminho)

    monkeypatch.setattr(mercadopago, "MercadoPago", MPFalso)
    monkeypatch.setattr("app.controle.cobranca.MercadoPago", MPFalso)
    monkeypatch.setattr("app.controle.routes_cobranca.MercadoPago", MPFalso)
    monkeypatch.setattr(cobranca, "enviar_email", lambda para, assunto, corpo, **kw: estado["emails"].append(assunto))
    monkeypatch.setattr(service, "enviar_email", lambda *a, **kw: None)  # boas-vindas
    return estado


def _entrar(c, email=ADM[0], senha=ADM[1]):
    r = c.post("/api/auth/login", json={"email": email, "senha": senha})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def _conectar_mp(c, adm):
    r = c.put("/api/admin/cobranca/config", headers=adm,
              json={"token": "APP_USR-mf", "dia_vencimento": 10, "gerar_automatico": True, "regua": [-3, 0, 3]})
    assert r.status_code == 200 and r.json()["conectado"], r.text


def _plano(c, adm, nome):
    return next(p for p in c.get("/api/admin/planos", headers=adm).json() if p["nome"] == nome)


def _cobrancas(c, adm, cid):
    return [(k["tipo"], k["valor"], k["status"]) for k in
            c.get("/api/admin/cobrancas", headers=adm, params={"cliente_id": cid}).json()]


def _regra(c, adm, tomador_id, valor, **extra):
    k = c.get(f"/api/faturamento/clientes/{tomador_id}/contrato", headers=adm).json()
    if not k:
        k = c.post(f"/api/faturamento/clientes/{tomador_id}/contrato", headers=adm, json={}).json()
    r = c.post(f"/api/faturamento/contratos/{k['id']}/regras", headers=adm, json={
        "tipo": "recorrente", "descricao": "Software MayaJus", "valor": valor, "frequencia": "mensal", "intervalo": 1,
        "data_inicio": "2026-12-10", **extra})
    assert r.status_code == 201, r.text
    return r.json()


def _novo(c, adm, nome, email, plano_id, **extra):
    r = c.post("/api/admin/clientes", headers=adm, json={
        "nome": nome, "plano_id": plano_id, "ciclo": "mensal", "admin_email": email, "dominios": [], **extra})
    assert r.status_code == 201, r.text
    return r.json()


def test_desligada_gera_a_mensalidade_como_hoje(painel, mp):
    from app.controle import cobranca
    from app.controle.models import Cliente, SessaoControle

    c = painel
    adm = _entrar(c)
    _conectar_mp(c, adm)
    solo = _plano(c, adm, "Solo")
    cli = _novo(c, adm, "Gomes Advogados", "fin@gomes.adv.br", solo["id"])
    assert cli["mensalidade_pelo_faturamento"] is False and cli["cobranca_faturamento"] is None
    assert cli["valor"] == "119.00"
    # sem teste: a 1ª mensalidade nasce na hora
    assert _cobrancas(c, adm, cli["id"]) == [("mensalidade", "119.00", "pendente")]
    c.post(f"/api/admin/clientes/{cli['id']}/status", headers=adm, json={"status": "ativo"})
    cobranca.rotina_diaria(date(2027, 2, 1))
    with SessaoControle() as db:
        assert cobranca.gerar_mensalidade(db, db.get(Cliente, cli["id"]), 2027, 2) is None  # já saiu na rotina
    assert [k[:2] for k in _cobrancas(c, adm, cli["id"])].count(("mensalidade", "119.00")) == 2


def test_ligada_ao_criar_nao_gera_e_mostra_a_regra(painel, mp):
    from app.controle import cobranca
    from app.controle.models import Cliente, SessaoControle

    c = painel
    adm = _entrar(c)
    _conectar_mp(c, adm)
    ilimitado = _plano(c, adm, "Ilimitado")
    cli = _novo(c, adm, "ACA Advogados", "fin@aca.adv.br", ilimitado["id"], mensalidade_pelo_faturamento=True)
    cid, tid = cli["id"], cli["tomador_id"]
    # nenhuma mensalidade do plano ao criar; o preço de tabela (R$ 990) não aparece em lugar nenhum
    assert _cobrancas(c, adm, cid) == []
    assert cli["mensalidade_pelo_faturamento"] is True and cli["plano"]["nome"] == "Ilimitado"
    assert cli["valor"] is None and cli["valor_com_desconto"] is None
    assert cli["cobranca_faturamento"] == {"texto": "Cobrado pelo Faturamento (sem regra recorrente)", "valor": None,
                                           "periodo": None, "regras": 0}

    # a regra recorrente do Faturamento passa a ser o preço exibido (ficha e lista)
    _regra(c, adm, tid, "1500.00")
    ficha = c.get(f"/api/admin/clientes/{cid}", headers=adm).json()
    assert ficha["cobranca_faturamento"] == {"texto": "R$ 1.500,00/mês · cobrado pelo Faturamento", "valor": "1500.00",
                                             "periodo": "/mês", "regras": 1}
    lista = {x["id"]: x for x in c.get("/api/admin/clientes", headers=adm).json()}
    assert lista[cid]["cobranca_faturamento"]["texto"] == "R$ 1.500,00/mês · cobrado pelo Faturamento"
    assert lista[cid]["valor"] is None
    # regra inativa não conta; periodicidades diferentes saem lado a lado
    regra2 = _regra(c, adm, tid, "600.00", intervalo=3)
    assert c.get(f"/api/admin/clientes/{cid}", headers=adm).json()["cobranca_faturamento"]["texto"] == (
        "R$ 1.500,00/mês + R$ 600,00/trimestre · cobrado pelo Faturamento")
    r = c.put(f"/api/faturamento/regras/{regra2['id']}", headers=adm, json={**regra2, "ativo": False})
    assert r.status_code == 200, r.text
    assert c.get(f"/api/admin/clientes/{cid}", headers=adm).json()["cobranca_faturamento"]["valor"] == "1500.00"
    # e some da receita dos planos (MRR)
    assert c.get("/api/admin/resumo", headers=adm).json()["mrr"] == "119.00"  # só o Gomes (Solo)

    # nem ativando, nem na rotina do dia 1, nem no "gerar mensalidades" do mês
    assert c.post(f"/api/admin/clientes/{cid}/status", headers=adm, json={"status": "ativo"}).status_code == 200
    cobranca.rotina_diaria(date(2027, 3, 1))
    r = c.post("/api/admin/cobrancas/gerar", headers=adm, json={"competencia": "2027-04", "enviar": False})
    assert "ACA Advogados" not in r.json()["criadas"]
    with SessaoControle() as db:
        reg = db.get(Cliente, cid)
        assert cobranca.gerar_mensalidade(db, reg, 2027, 5) is None and cobranca.primeira_cobranca(db, reg) is None
        assert cobranca.valor_do_plano(db, reg) is None
    assert _cobrancas(c, adm, cid) == []
    # cartão recorrente do plano não existe para ele
    r = c.post(f"/api/admin/clientes/{cid}/assinatura", headers=adm)
    assert r.status_code == 400 and "Faturamento" in r.json()["detail"], r.text
    assert c.put(f"/api/admin/clientes/{cid}/pagamento", headers=adm, json={"forma_pagamento": "cartao"}).status_code == 400

    # a avulsa continua valendo
    r = c.post("/api/admin/cobrancas/avulsa", headers=adm, json={"cliente_id": cid, "descricao": "Implantação",
                                                                 "valor": "800.00", "vencimento": "2027-01-20",
                                                                 "enviar": False})
    assert r.status_code == 201, r.text
    assert _cobrancas(c, adm, cid) == [("avulsa", "800.00", "pendente")]


def test_ligar_na_ficha_cancela_o_cartao_e_meu_plano(painel, mp):
    from app.controle import cobranca, service
    from app.controle.models import Cliente, SessaoControle
    from app.core.models import Auditoria

    c = painel
    adm = _entrar(c)
    _conectar_mp(c, adm)
    ilimitado = _plano(c, adm, "Ilimitado")
    cli, _ = service.provisionar("acaadv", "ACAADV", admin_nome="Ana", admin_email="ana@acaadv.com.br",
                                 admin_login="anaaca", admin_senha=SENHA, plano_id=ilimitado["id"])
    cid = cli.id
    with SessaoControle() as db:  # o escritório paga o plano no cartão e já tem a mensalidade de tabela em aberto
        reg = db.get(Cliente, cid)
        reg.forma_pagamento, reg.mp_assinatura_id, reg.mp_assinatura_status = "cartao", "pre-aca", "authorized"
        db.commit()
        reg.forma_pagamento = "link"
        assert cobranca.gerar_mensalidade(db, reg, 2027, 1) is not None
        reg.forma_pagamento = "cartao"
        db.commit()
    ficha = c.get(f"/api/admin/clientes/{cid}", headers=adm).json()
    assert ficha["valor"] == "990.00" and ficha["tomador_id"]

    # com o cartão ativo, ligar pede a confirmação; confirmado, a assinatura é cancelada no Mercado Pago
    url = f"/api/admin/clientes/{cid}/mensalidade-faturamento"
    r = c.put(url, headers=adm, json={"ligado": True})
    assert r.status_code == 409 and "cartão" in r.json()["detail"], r.text
    assert mp["assinaturas"] == []
    r = c.put(url, headers=adm, json={"ligado": True, "cancelar_cartao": True})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["mensalidade_pelo_faturamento"] is True and out["cartao_cancelado"] is True
    assert out["mensalidades_em_aberto"] == 1  # a que já existia não é mexida: a tela avisa
    assert out["valor"] is None and out["cobranca_faturamento"]["regras"] == 0
    assert mp["assinaturas"] == [("PUT", "/preapproval/pre-aca", {"status": "cancelled"})]
    assert c.get(f"/api/admin/clientes/{cid}/pagamento", headers=adm).json() == {
        "forma_pagamento": "link", "assinatura_id": "pre-aca", "assinatura_status": "cancelled"}
    with tenancy.usando(service.escritorio_mayacorp()), SessionLocal() as db:
        a = db.scalar(select(Auditoria).where(Auditoria.acao == "admin.cliente.mensalidade_faturamento")
                      .order_by(Auditoria.id.desc()))
        assert a is not None and "cartão pre-aca cancelada" in a.descricao
    _regra(c, adm, out["tomador_id"], "1500.00")

    # "Meu plano" do escritório: o valor combinado, nunca o da tabela; sem troca de plano nem cartão
    ana = _entrar(c, "ana@acaadv.com.br", SENHA)
    meu = c.get("/api/meu-plano", headers=ana).json()
    assert meu["plano"]["nome"] == "Ilimitado" and meu["valor"] is None and meu["mensalidade_pelo_faturamento"] is True
    assert meu["cobranca_faturamento"]["texto"] == "R$ 1.500,00/mês · cobrado por fatura da MayaCorp"
    assert meu["planos"] == [] and meu["pode_alterar"] is False
    assert meu["uso"]["valor_excedente"] == "0.00"
    solo = _plano(c, adm, "Solo")
    assert c.put("/api/meu-plano", headers=ana, json={"plano_id": solo["id"], "ciclo": "mensal"}).status_code == 400
    r = c.post("/api/meu-plano/cartao", headers=ana)
    assert r.status_code == 400 and "fatura" in r.json()["detail"], r.text

    # desligar: a mensalidade do plano volta a ser gerada
    r = c.put(url, headers=adm, json={"ligado": False})
    assert r.status_code == 200 and r.json()["valor"] == "990.00" and r.json()["cobranca_faturamento"] is None
    with SessaoControle() as db:
        assert cobranca.gerar_mensalidade(db, db.get(Cliente, cid), 2027, 2) is not None
        db.commit()


def test_dar_acesso_com_a_opcao_nao_gera_a_primeira(painel, mp):
    c = painel
    adm = _entrar(c)
    _conectar_mp(c, adm)
    ext = c.post("/api/admin/clientes/externo", headers=adm,
                 json={"nome": "Lopes Consultoria", "email_financeiro": "fin@lopes.com.br"}).json()
    solo = _plano(c, adm, "Solo")
    r = c.post(f"/api/admin/clientes/{ext['id']}/dar-acesso", headers=adm, json={
        "admin_email": "lia@lopes.com.br", "plano_id": solo["id"], "mensalidade_pelo_faturamento": True})
    assert r.status_code == 200, r.text
    assert r.json()["mensalidade_pelo_faturamento"] is True and r.json()["valor"] is None
    assert _cobrancas(c, adm, ext["id"]) == []
