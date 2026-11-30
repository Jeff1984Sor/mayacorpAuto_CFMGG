"""Ordenação das listas paginadas do NFS-e (lotes, notas, faturas e recebimentos) pelo parâmetro `ordem`."""

from datetime import date

from app.modules.rpa_nfse import parser_txt
from tests.conftest import detalhe
from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)


def _campo(c, h, path: str, ordem: str | None, campo: str, **params) -> list:
    p = {"por_pagina": 100, **params}
    if ordem:
        p["ordem"] = ordem
    r = c.get(path, headers=h, params=p)
    assert r.status_code == 200, r.text
    return [x[campo] for x in r.json()["itens"]]


def _preparar(c, h) -> None:
    """Dois lotes emitidos com valores diferentes e um extrato, para as listas terem o que ordenar."""
    emissora = c.get("/api/nfse/emissoras", headers=h).json()[0]
    for nome, numeros, valor in (("ordem_a.txt", [9701, 9702], "111.11"), ("ordem_b.txt", [9703], "999.99")):
        arq = parser_txt.gerar_arquivo("12345678", [detalhe(n, valor=valor) for n in numeros])
        lote = c.post("/api/nfse/importacoes", headers=h, files={"arquivo": (nome, arq)},
                      data={"emissora_id": emissora["id"]}).json()
        assert c.post(f"/api/nfse/importacoes/{lote['id']}/emitir", headers=h).status_code == 200
    for nome, valor in (("aaa_extrato.csv", "111,11"), ("zzz_extrato.csv", "5,00")):
        csv = f"Data;Histórico;Valor\n{date.today():%d/%m/%Y};PIX RECEBIDO;{valor}\n".encode()
        assert c.post("/api/nfse/extratos", headers=h, files={"arquivo": (nome, csv)}).status_code == 200


def _num(xs: list) -> list[float]:
    return [float(x) for x in xs if x is not None]


def test_listas_do_nfse_ordenam_por_coluna(cliente):  # noqa: F811
    h = _login(cliente)
    _preparar(cliente, h)

    # lotes
    p = "/api/nfse/lotes"
    cresc = _campo(cliente, h, p, "numero", "numero")
    assert cresc == sorted(cresc) and len(cresc) >= 2
    decr = _campo(cliente, h, p, "-numero", "numero")
    assert decr == sorted(decr, reverse=True) and decr[0] >= cresc[-1]
    arqs = _campo(cliente, h, p, "arquivo_origem", "arquivo_origem")
    assert arqs == sorted(arqs, key=str.lower)
    vt = _num(_campo(cliente, h, p, "-valor_total", "valor_total"))
    assert vt == sorted(vt, reverse=True)
    assert _campo(cliente, h, p, "emissora_nome", "id") and _campo(cliente, h, p, "-usuario_nome", "id")
    assert _campo(cliente, h, p, "nada; drop", "id") == _campo(cliente, h, p, None, "id")

    # notas
    p = "/api/nfse/notas"
    valores = _num(_campo(cliente, h, p, "valor", "valor"))
    assert valores == sorted(valores) and len(valores) >= 3
    decr = _num(_campo(cliente, h, p, "-valor", "valor"))
    assert decr == sorted(decr, reverse=True) and decr[0] >= valores[-1]
    nomes = [n for n in _campo(cliente, h, p, "-tomador_nome", "tomador_nome") if n]
    assert nomes == sorted(nomes, key=str.lower, reverse=True)
    assert _campo(cliente, h, p, "cod_verificacao", "id")
    assert _campo(cliente, h, p, "senha", "id") == _campo(cliente, h, p, None, "id")

    # faturas
    p = "/api/nfse/faturas"
    totais = _num(_campo(cliente, h, p, "total", "total"))
    assert totais == sorted(totais) and len(totais) >= 3
    decr = _num(_campo(cliente, h, p, "-total", "total"))
    assert decr == sorted(decr, reverse=True) and decr[0] >= totais[-1]
    venc = _campo(cliente, h, p, "-data_vencimento", "data_vencimento")
    assert venc == sorted(venc, reverse=True)
    sit = _campo(cliente, h, p, "situacao", "situacao")
    assert sit == sorted(sit)
    for campo in ("codigo", "nfse_numero", "tomador_nome", "data_emissao"):
        assert _campo(cliente, h, p, f"-{campo}", "id")
    assert _campo(cliente, h, p, "xyz", "id") == _campo(cliente, h, p, None, "id")

    # recebimentos (extratos)
    p = "/api/nfse/extratos"
    nomes = _campo(cliente, h, p, "arquivo_nome", "arquivo_nome")
    assert nomes == sorted(nomes, key=str.lower) and nomes[0].startswith("aaa")
    decr = _campo(cliente, h, p, "-arquivo_nome", "arquivo_nome")
    assert decr == sorted(decr, key=str.lower, reverse=True) and decr[0].startswith("zzz")
    cred = _num(_campo(cliente, h, p, "-valor_creditos", "valor_creditos"))
    assert cred == sorted(cred, reverse=True)
    for campo in ("periodo_de", "conciliacao", "valor_conciliado", "notas_baixadas"):
        assert _campo(cliente, h, p, campo, "id")
    assert _campo(cliente, h, p, "-id; x", "id") == _campo(cliente, h, p, None, "id")
