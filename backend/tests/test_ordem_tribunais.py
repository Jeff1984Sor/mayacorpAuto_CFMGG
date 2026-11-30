"""Ordenação das listas paginadas de Tribunais (processos e resultado da busca pela OAB) pelo parâmetro `ordem`."""

from app.modules.tribunais import cnj
from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)
from tests.test_tribunais import _djen, _preparar_advogado, trib  # noqa: F401  (fixture)


def test_processos_e_encontrados_ordenam_por_coluna(cliente, trib):  # noqa: F811
    h = _login(cliente)
    eu = _preparar_advogado(cliente, h)
    n1 = cnj.formatar(cnj.montar(1111, 2025, 8, "26", "0100"))
    n2 = cnj.formatar(cnj.montar(2222, 2025, 8, "26", "0100"))
    v = cliente.post("/api/tribunais/varreduras", headers=h, json={"advogado_id": eu["usuario_id"]}).json()
    itens = [_djen(n1, "Zuleica Autora", "Banco Réu", data="2026-10-01"), _djen(n2, "Abel Autor", "Loja Ré", data="2026-10-20")]
    r = cliente.post(f"/api/tribunais/varreduras/{v['id']}/comunicacoes", headers=h, json={"itens": itens})
    assert r.status_code == 200, r.text
    cliente.post(f"/api/tribunais/varreduras/{v['id']}/concluir", headers=h, json={})

    def encontrados(ordem):
        p = {"ordem": ordem} if ordem else {}
        r = cliente.get(f"/api/tribunais/varreduras/{v['id']}", headers=h, params=p)
        assert r.status_code == 200, r.text
        return [e["numero_formatado"] for e in r.json()["encontrados"]]

    assert encontrados(None) == [n2, n1]  # padrão: última comunicação mais recente primeiro
    assert encontrados("ultima_comunicacao") == [n1, n2]
    assert encontrados("-ultima_comunicacao") == [n2, n1]
    assert encontrados("partes") == [n2, n1]  # "Abel..." antes de "Zuleica..."
    assert encontrados("-partes") == [n1, n2]
    assert encontrados("processo") == [n1, n2]
    assert encontrados("xyz; drop table") == encontrados(None)  # campo fora da lista: ordem padrão
    for campo in ("classe", "cliente", "situacao", "-comunicacoes", "tribunal"):
        assert sorted(encontrados(campo)) == sorted([n1, n2])

    r = cliente.post(f"/api/tribunais/varreduras/{v['id']}/importar", headers=h, json={"todos": True})
    assert r.json()["na_fila"] == 2

    def processos(ordem):
        p = {"por_pagina": 200, **({"ordem": ordem} if ordem else {})}
        r = cliente.get("/api/tribunais/processos", headers=h, params=p)
        assert r.status_code == 200, r.text
        # outros testes também criam processos: compara a posição relativa dos dois deste teste
        return [x["numero_formatado"] for x in r.json()["itens"] if x["numero_formatado"] in (n1, n2)]

    padrao = processos(None)
    assert set(padrao) == {n1, n2}
    assert processos("processo") == [n1, n2] and processos("-processo") == [n2, n1]
    assert processos("partes") == [n2, n1] and processos("-partes") == [n1, n2]
    assert processos("ultima_movimentacao") == [n1, n2] and processos("-ultima_movimentacao") == [n2, n1]
    assert processos("senha") == padrao
    for campo in ("classe", "orgao", "cliente", "responsavel", "situacao"):
        assert sorted(processos(campo)) == sorted(padrao)
        assert sorted(processos("-" + campo)) == sorted(padrao)
