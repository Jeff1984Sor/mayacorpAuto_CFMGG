"""Importação de categorias e subcategorias (Financeiro › Categorias) do sistema anterior."""

import io
import uuid

from openpyxl import Workbook, load_workbook

from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)
from tests.test_perfis import _usuario_com_perfil

URL = "/api/financeiro/categorias/importar"


def _xlsx(linhas: list[list]) -> bytes:
    wb = Workbook()
    for row in linhas:
        wb.active.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _enviar(c, h, conteudo: bytes, nome="categorias.xlsx", simular=False):
    return c.post(URL, headers=h, params={"simular": simular}, files={"arquivo": (nome, conteudo)})


def _cats(c, h, prefixo: str) -> dict[tuple[str, str], dict]:
    return {(x["nome"], x["tipo"]): x for x in c.get("/api/financeiro/categorias", headers=h).json() if prefixo in x["nome"]}


def test_modelo_simular_importar_e_reimportar(cliente):  # noqa: F811
    h = _login(cliente)
    r = cliente.get("/api/financeiro/categorias/modelo.xlsx", headers=h)
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content)).active
    assert [ws.cell(1, i).value for i in range(1, 5)] == ["Categoria", "Subcategoria", "Tipo (Despesa/Receita)", "Grupo DRE"]

    p = f"Imp{uuid.uuid4().hex[:6]} "
    planilha = _xlsx([
        ["CATEGORIA", "subcategoria", "Tipo", "Grupo da DRE"],
        [p + "Pessoal", "Salários", "Saída", "Despesas com pessoal"],
        [p + "Pessoal", "Vale-transporte", "", ""],
        [p + "pessoal", "salarios", "D", ""],  # repetida (caixa e acento diferentes)
        [p + "Honorários", "Mensais", "Entrada", "Receita bruta"],
        [p + "Escritório", None, None, "Grupo inventado"],
        [None, "Sem categoria", None, None],
        [p + "Outro", "x", "Talvez", None],
        [],
    ])
    s = _enviar(cliente, h, planilha, simular=True)
    assert s.status_code == 200, s.text
    j = s.json()
    assert j["simulacao"] and j["categorias_novas"] == 3 and j["subcategorias_novas"] == 3 and j["ja_existiam"] == 0
    motivos = {i["linha"]: i["motivo"] for i in j["ignoradas"]}
    assert "Repetida" in motivos[4] and "vazia" in motivos[7] and "Tipo" in motivos[8]
    assert any("Grupo inventado" in a for a in j["avisos"])
    assert not _cats(cliente, h, p)  # simulação não grava

    r = _enviar(cliente, h, planilha)
    assert r.status_code == 200, r.text
    assert r.json()["categorias_novas"] == 3 and r.json()["subcategorias_novas"] == 3
    cats = _cats(cliente, h, p)
    assert set(cats) == {(p + "Pessoal", "despesa"), (p + "Honorários", "receita"), (p + "Escritório", "despesa")}
    assert cats[(p + "Pessoal", "despesa")]["grupo_dre"] == "pessoal"
    assert {s["nome"] for s in cats[(p + "Pessoal", "despesa")]["subcategorias"]} == {"Salários", "Vale-transporte"}
    assert cats[(p + "Honorários", "receita")]["grupo_dre"] == "receita_bruta"
    assert cats[(p + "Escritório", "despesa")]["grupo_dre"] is None

    # de novo: nada novo; o grupo vazio de uma categoria existente é preenchido
    planilha2 = _xlsx([["Categoria", "Subcategoria", "Tipo", "Grupo DRE"],
                       [p + "Pessoal", "Salários", "Despesa", "Custos"],
                       [p + "Escritório", "", "", "Despesas administrativas"]])
    j = _enviar(cliente, h, planilha2).json()
    assert j["categorias_novas"] == 0 and j["subcategorias_novas"] == 0 and j["ja_existiam"] == 3 and j["grupos_preenchidos"] == 1
    cats = _cats(cliente, h, p)
    assert cats[(p + "Pessoal", "despesa")]["grupo_dre"] == "pessoal"  # não sobrescreve
    assert cats[(p + "Escritório", "despesa")]["grupo_dre"] == "administrativas"
    j = _enviar(cliente, h, planilha).json()
    assert j["categorias_novas"] == 0 and j["subcategorias_novas"] == 0
    assert len(_cats(cliente, h, p)) == 3


def test_csv_coluna_unica_e_plano_de_contas(cliente):  # noqa: F811
    h = _login(cliente)
    p = f"Csv{uuid.uuid4().hex[:6]} "
    csv = f"Categoria > Subcategoria;Tipo\n{p}Aluguel > Sala;despesa\n{p}Aluguel > Garagem;\n{p}Receitas extras;R\n"
    j = _enviar(cliente, h, csv.encode("cp1252"), "cats.csv").json()
    assert j["categorias_novas"] == 2 and j["subcategorias_novas"] == 2, j
    cats = _cats(cliente, h, p)
    assert (p + "Receitas extras", "receita") in cats
    assert {s["nome"] for s in cats[(p + "Aluguel", "despesa")]["subcategorias"]} == {"Sala", "Garagem"}

    q = f"Pl{uuid.uuid4().hex[:6]}"
    plano = _xlsx([["Conta"],
                   [f"1 Receitas {q}"], [f"1.1 Honorários {q}"], [f"1.1.01 Mensais {q}"],
                   [f"3 Despesas {q}"], [f"3.1 Administrativas {q}"], [f"3.1.01 Aluguel {q}"], [f"3.1.02 Energia {q}"],
                   [f"4 Avulsa {q}"]])
    j = _enviar(cliente, h, plano, "plano.xlsx").json()
    assert j["categorias_novas"] == 3 and j["subcategorias_novas"] == 3, j
    assert sum("só agrupa" in i["motivo"] for i in j["ignoradas"]) == 2
    cats = _cats(cliente, h, q)
    assert set(cats) == {(f"Honorários {q}", "receita"), (f"Administrativas {q}", "despesa"), (f"Avulsa {q}", "despesa")}
    assert {s["nome"] for s in cats[(f"Administrativas {q}", "despesa")]["subcategorias"]} == {f"Aluguel {q}", f"Energia {q}"}


def test_sem_coluna_categoria_e_permissao(cliente):  # noqa: F811
    h = _login(cliente)
    r = _enviar(cliente, h, _xlsx([["Nada", "Aqui"], ["a", "b"]]))
    assert r.status_code == 400 and "Categoria" in r.json()["detail"]

    perfis = {pf["nome"]: pf for pf in cliente.get("/api/config/perfis", headers=h).json()}
    _, hv, _ = _usuario_com_perfil(cliente, h, f"visual.cat.{uuid.uuid4().hex[:6]}@cfme.com.br", perfis["Visualizador"]["id"])
    r = _enviar(cliente, hv, _xlsx([["Categoria"], ["Proibida"]]))
    assert r.status_code == 403
