"""Ordenação das listas paginadas pelo parâmetro `ordem` ("campo" crescente, "-campo" decrescente)."""

from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)


def _nomes(c, h, path: str, ordem: str | None, campo: str = "nome", **params) -> list:
    p = {"por_pagina": 200, **params}
    if ordem:
        p["ordem"] = ordem
    r = c.get(path, headers=h, params=p)
    assert r.status_code == 200, r.text
    return [x[campo] for x in r.json()["itens"]]


def test_clientes_ordenam_por_coluna(cliente):  # noqa: F811
    h = _login(cliente)
    for nome in ("aaa Ordem Primeiro", "ZZZ Ordem Último"):
        r = cliente.post("/api/nfse/tomadores", headers=h, json={"tipo": "PJ", "nome": nome, "cidade": "São Paulo", "uf": "SP"})
        assert r.status_code == 200, r.text
    cresc = _nomes(cliente, h, "/api/nfse/tomadores", "nome")
    assert cresc == sorted(cresc, key=str.lower) and cresc[0].startswith("aaa")
    assert _nomes(cliente, h, "/api/nfse/tomadores", "-nome") == cresc[::-1]
    docs = [d for d in _nomes(cliente, h, "/api/nfse/tomadores", "-cpf_cnpj", "cpf_cnpj") if d]
    assert docs == sorted(docs, reverse=True)
    # campo fora da lista é ignorado: vale a ordem padrão (nome)
    assert _nomes(cliente, h, "/api/nfse/tomadores", "senha; drop table") == _nomes(cliente, h, "/api/nfse/tomadores", None)
    assert _nomes(cliente, h, "/api/nfse/tomadores", "-acumulado")  # coluna calculada também ordena
