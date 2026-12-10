"""Período de lançamento de timesheet: sem período é livre; com período, só a data aberta e só dentro da vigência;
exceção por profissional; edição e exclusão também travadas; sobreposição recusada; permissão.

Os testes dividem o banco com os outros: todo período criado aqui é apagado no fim (senão travaria as horas dos demais).
"""

from datetime import date, timedelta

import pytest

from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)

F = "/api/faturamento"
T = f"{F}/timesheet"
HOJE = date.today()


def d(dias: int) -> str:
    return (HOJE + timedelta(days=dias)).isoformat()


@pytest.fixture
def ctx(cliente):  # noqa: F811
    h = _login(cliente)
    tom = cliente.post("/api/nfse/tomadores", headers=h, json={
        "tipo": "PJ", "nome": "Cliente Período TS", "cidade": "São Paulo", "uf": "SP", "tipo_logradouro": "R",
        "logradouro": "RUA X", "numero": "1", "bairro": "CENTRO", "cep": "01001000"}).json()
    contrato = cliente.post(f"{F}/contratos", headers=h, json={"tomador_id": tom["id"], "nome": "Contrato Período TS"}).json()
    caso = cliente.post(f"{F}/contratos/{contrato['id']}/casos", headers=h, json={"titulo": "Caso Período TS"}).json()
    eu = cliente.get("/api/auth/me", headers=h).json()["id"]
    outro = next(p["id"] for p in cliente.get(f"{F}/profissionais", headers=h, params={"todos": True}).json() if p["id"] != eu)
    yield {"h": h, "caso": caso["id"], "eu": eu, "outro": outro}
    for p in cliente.get(f"{T}/periodos", headers=h).json():  # nada de período sobrando para os outros testes
        cliente.delete(f"{T}/periodos/{p['id']}", headers=h)
    for e in cliente.get(f"{T}/excecoes", headers=h, params={"situacao": "ativas"}).json():
        cliente.post(f"{T}/excecoes/{e['id']}/cancelar", headers=h)


def _lancar(c, x, data: str, profissional_id: int | None = None):
    return c.post(f"{F}/casos/{x['caso']}/timesheet", headers=x["h"], json={
        "data": data, "minutos": 30, "descricao": "Teste de período", "profissional_id": profissional_id})


def _periodo(c, x, de: int, ate: int, prazo: int | None = None):
    r = c.post(f"{T}/periodos", headers=x["h"], json={"data_inicial": d(de), "data_final": d(ate),
                                                    "prazo_lancamento": d(prazo) if prazo is not None else None})
    assert r.status_code == 201, r.text
    return r.json()


def test_sem_periodo_lancamento_livre(cliente, ctx):  # noqa: F811
    assert cliente.get(f"{T}/periodos", headers=ctx["h"]).json() == []
    assert _lancar(cliente, ctx, d(-400)).status_code == 201
    aberto = cliente.get(f"{T}/periodo-aberto", headers=ctx["h"]).json()
    assert aberto["ligado"] is False and aberto["janelas"] == []


def test_periodo_trava_data_e_vigencia(cliente, ctx):  # noqa: F811
    x = ctx
    vig = _periodo(cliente, x, -15, 15)
    assert vig["vigente"] and vig["criado_por"]
    assert _lancar(cliente, x, d(-5)).status_code == 201  # dentro
    r = _lancar(cliente, x, d(-20))  # data fora do período
    assert r.status_code == 400
    assert "Lançamento de horas fechado" in r.json()["detail"] and "período vigente" in r.json()["detail"]

    # período anterior cuja vigência acabou: a data está nele, mas hoje já passou do fim
    antigo = _periodo(cliente, x, -40, -16)
    assert not antigo["vigente"]
    assert _lancar(cliente, x, d(-20)).status_code == 400
    # o prazo para lançar estende a janela até depois de hoje
    r = cliente.put(f"{T}/periodos/{antigo['id']}", headers=x["h"], json={
        "data_inicial": d(-40), "data_final": d(-16), "prazo_lancamento": d(2)})
    assert r.status_code == 200 and r.json()["vigente"]
    assert _lancar(cliente, x, d(-20)).status_code == 201

    aberto = cliente.get(f"{T}/periodo-aberto", headers=x["h"]).json()
    assert aberto["ligado"] and len(aberto["vigentes"]) == 2
    assert {(j["de"], j["ate"]) for j in aberto["janelas"]} == {(d(-40), d(-16)), (d(-15), d(15))}

    # sobreposição recusada (criar e alterar)
    r = cliente.post(f"{T}/periodos", headers=x["h"], json={"data_inicial": d(10), "data_final": d(30)})
    assert r.status_code == 400 and "sobrep" in r.json()["detail"]
    r = cliente.put(f"{T}/periodos/{antigo['id']}", headers=x["h"], json={"data_inicial": d(-40), "data_final": d(-10)})
    assert r.status_code == 400
    # datas invertidas
    assert cliente.post(f"{T}/periodos", headers=x["h"], json={"data_inicial": d(50), "data_final": d(40)}).status_code == 422


def test_hoje_depois_do_fim_bloqueia_tudo(cliente, ctx):  # noqa: F811
    _periodo(cliente, ctx, -40, -10)  # vigência acabou há 10 dias e ninguém abriu o próximo
    r = _lancar(cliente, ctx, d(-20))
    assert r.status_code == 400 and "nenhum período está aberto hoje" in r.json()["detail"]
    assert _lancar(cliente, ctx, d(0)).status_code == 400
    aberto = cliente.get(f"{T}/periodo-aberto", headers=ctx["h"]).json()
    assert aberto["ligado"] and aberto["vigentes"] == [] and aberto["janelas"] == []


def test_excecao_libera_so_o_profissional_e_o_intervalo(cliente, ctx):  # noqa: F811
    x = ctx
    _periodo(cliente, x, -5, 20)
    r = cliente.post(f"{T}/excecoes", headers=x["h"], json={
        "profissional_id": x["outro"], "data_ts_de": d(-30), "data_ts_ate": d(-20), "disponivel_de": d(-1), "disponivel_ate": d(3),
        "motivo": "Esqueceu de lançar"})
    assert r.status_code == 201, r.text
    exc = r.json()
    assert exc["ativa"] and exc["aberta_hoje"] and exc["criado_por"]

    assert _lancar(cliente, x, d(-25), x["outro"]).status_code == 201  # o profissional da exceção, dentro do intervalo
    assert _lancar(cliente, x, d(-31), x["outro"]).status_code == 400  # fora do intervalo liberado
    assert _lancar(cliente, x, d(-25), x["eu"]).status_code == 400  # outro profissional
    aberto = cliente.get(f"{T}/periodo-aberto", headers=x["h"], params={"profissional_id": x["outro"]}).json()
    assert any(j["origem"] == "excecao" for j in aberto["janelas"]) and len(aberto["excecoes"]) == 1

    # exceção que só fica disponível no futuro ainda não libera
    futura = cliente.post(f"{T}/excecoes", headers=x["h"], json={
        "profissional_id": x["eu"], "data_ts_de": d(-30), "data_ts_ate": d(-20), "disponivel_de": d(5), "disponivel_ate": d(9)}).json()
    assert not futura["aberta_hoje"]
    assert _lancar(cliente, x, d(-25), x["eu"]).status_code == 400

    # cancelada não libera mais, e fica no histórico com quem cancelou
    r = cliente.post(f"{T}/excecoes/{exc['id']}/cancelar", headers=x["h"])
    assert r.status_code == 200 and not r.json()["ativa"] and r.json()["cancelado_por"] and r.json()["cancelado_em"]
    assert _lancar(cliente, x, d(-25), x["outro"]).status_code == 400
    assert cliente.post(f"{T}/excecoes/{exc['id']}/cancelar", headers=x["h"]).status_code == 400
    assert cliente.put(f"{T}/excecoes/{exc['id']}", headers=x["h"], json={
        "profissional_id": x["outro"], "data_ts_de": d(-30), "data_ts_ate": d(-20), "disponivel_de": d(-1),
        "disponivel_ate": d(3)}).status_code == 400
    assert any(e["id"] == exc["id"] and not e["ativa"] for e in cliente.get(f"{T}/excecoes", headers=x["h"]).json())


def test_editar_e_excluir_hora_travados(cliente, ctx):  # noqa: F811
    x = ctx
    velha = _lancar(cliente, x, d(-30)).json()  # lançada antes de existir período
    p = _periodo(cliente, x, -5, 20)
    nova = _lancar(cliente, x, d(-1)).json()
    corpo = {"data": d(-30), "minutos": 45, "descricao": "Alterada"}
    assert cliente.put(f"{T}/{velha['id']}", headers=x["h"], json=corpo).status_code == 400  # data antiga fechada
    assert cliente.delete(f"{T}/{velha['id']}", headers=x["h"]).status_code == 400
    # mover a hora aberta para uma data fechada também não pode
    assert cliente.put(f"{T}/{nova['id']}", headers=x["h"], json={**corpo, "data": d(-30)}).status_code == 400
    assert cliente.put(f"{T}/{nova['id']}", headers=x["h"], json={**corpo, "data": d(-2)}).status_code == 200
    assert cliente.delete(f"{T}/{nova['id']}", headers=x["h"]).status_code == 200
    # excluir o período desliga a trava (era o único)
    assert cliente.delete(f"{T}/periodos/{p['id']}", headers=x["h"]).status_code == 200
    assert cliente.delete(f"{T}/{velha['id']}", headers=x["h"]).status_code == 200


def test_permissoes(cliente, ctx):  # noqa: F811
    hv = _login(cliente, "visualizador@cfme.com.br")
    corpo = {"data_inicial": d(100), "data_final": d(110)}
    assert cliente.post(f"{T}/periodos", headers=hv, json=corpo).status_code == 403
    assert cliente.post(f"{T}/excecoes", headers=hv, json={
        "profissional_id": ctx["eu"], "data_ts_de": d(0), "data_ts_ate": d(1), "disponivel_de": d(0),
        "disponivel_ate": d(1)}).status_code == 403
    assert cliente.get(f"{T}/periodo-aberto", headers=hv).status_code == 200  # livre para quem está logado
    p = _periodo(cliente, ctx, 100, 110)
    assert cliente.delete(f"{T}/periodos/{p['id']}", headers=hv).status_code == 403
    assert cliente.put(f"{T}/periodos/{p['id']}", headers=hv, json=corpo).status_code == 403
