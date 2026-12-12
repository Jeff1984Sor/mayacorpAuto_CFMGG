"""Valor de referência da categoria do profissional e a importação com o código do sistema anterior."""

from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.models import Cargo, Tenant
from app.modules.migracao import cadastros
from app.modules.migracao.models import MigReferencia
from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)

ARQUIVO = "cdCategoria\tdsNome\tvlHoraTrabalhada\n910\tRef Sócio\t1400.00\n911\tRef Pleno 1\t700.00\n912\tRef Adm\t1.00\n"


def test_valor_de_referencia_na_tela(cliente):  # noqa: F811
    h = _login(cliente)
    c = cliente.post("/api/config/cargos", headers=h, json={"nome": "Ref tela", "valor_referencia": "850.50"}).json()
    assert Decimal(c["valor_referencia"]) == Decimal("850.50")
    # quem não manda o valor (mudar só a ordem) não apaga; mandar vazio apaga
    r = cliente.put(f"/api/config/cargos/{c['id']}", headers=h, json={"nome": "Ref tela", "ordem": 9, "ativo": True}).json()
    assert Decimal(r["valor_referencia"]) == Decimal("850.50")
    lista = {x["id"]: x for x in cliente.get("/api/config/cargos", headers=h).json()}
    assert Decimal(lista[c["id"]]["valor_referencia"]) == Decimal("850.50")
    r = cliente.put(f"/api/config/cargos/{c['id']}", headers=h, json={"nome": "Ref tela", "valor_referencia": None}).json()
    assert r["valor_referencia"] is None
    assert cliente.post("/api/config/cargos", headers=h, json={"nome": "Ref neg", "valor_referencia": "-1"}).status_code == 422


def test_valor_de_referencia_so_para_quem_pode(cliente):  # noqa: F811
    h = _login(cliente)
    cliente.post("/api/config/cargos", headers=h, json={"nome": "Ref sigilo", "valor_referencia": "999"})
    pid = cliente.post("/api/config/perfis", headers=h, json={"nome": "Só casos (ref)", "permissoes": ["casos.ver"]}).json()["id"]
    r = cliente.post("/api/config/usuarios", headers=h, json={"nome": "Sem Valor", "email": "semvalor@ref.com.br",
                                                             "perfil_acesso_id": pid, "senha": "Senha@2026x"})
    assert r.status_code == 200, r.text
    t = cliente.post("/api/auth/login", json={"email": "semvalor@ref.com.br", "senha": "Senha@2026x"}).json()
    lista = cliente.get("/api/config/cargos", headers={"Authorization": f"Bearer {t['access_token']}"}).json()
    assert any(x["nome"] == "Ref sigilo" for x in lista) and all(x["valor_referencia"] is None for x in lista)


def test_importa_categorias_com_o_codigo_da_origem(cliente):  # noqa: F811
    linhas = cadastros.ler_categorias(ARQUIVO)
    assert linhas[0] == ("910", "Ref Sócio", Decimal("1400.00"))
    with SessionLocal() as db:
        t = db.scalars(select(Tenant).order_by(Tenant.id)).first().id
        db.add(Cargo(tenant_id=t, nome="REF PLENO 1", valor_referencia=Decimal("720")))  # já existe: só ganha o código
        db.commit()
        r = cadastros.importar_categorias(db, t, linhas)
        assert (r.novas, r.ligadas, r.iguais) == (2, 1, 0)
        db.commit()
        r = cadastros.importar_categorias(db, t, linhas)
        assert (r.novas, r.ligadas, r.iguais) == (0, 0, 3)
        refs = {x.chave: db.get(Cargo, x.registro_id) for x in db.scalars(select(MigReferencia).where(MigReferencia.entidade == "cargo"))}
        assert refs["910"].valor_referencia == Decimal("1400") and refs["912"].valor_referencia == Decimal("1")
        assert refs["911"].nome == "REF PLENO 1" and refs["911"].valor_referencia == Decimal("720")


@pytest.mark.parametrize("ruim", ["cd\tnome\tvalor\n1\tA B\tabc\n", "cd\tnome\tvalor\n1\tAB\t1\n1\tCD\t2\n", "cd\tnome\tvalor\n"])
def test_arquivo_com_problema_nao_importa_nada(ruim):
    with pytest.raises(cadastros.CadastroInvalido):
        cadastros.ler_categorias(ruim)
