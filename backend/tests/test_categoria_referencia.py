"""Valor de referência da categoria do profissional e a importação com o código do sistema anterior."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.models import Cargo, Tenant, Usuario
from app.modules.faturamento.models import TabelaPreco
from app.modules.migracao import cadastros
from app.modules.migracao.models import MigReferencia
from app.modules.rh.models import FichaRH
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


CAB = "cdTabelaPreco\tdsNome\tdsNome\tvlHora\tnrMoeda\n"


def test_importa_tabelas_de_preco_com_o_codigo_da_origem(cliente):  # noqa: F811
    arq = CAB + ("90\tTab Ref 2026\tRef T1\t1750.00\t1\n91\tNão utilizar Ref\tRef T1\t1200.00\t1\n"
                 "92\tZerada Ref\tRef T1\t0.00\t1\n90\tTab Ref 2026\tRef T2\t350.00\t1\n")
    with SessionLocal() as db:
        t = db.scalars(select(Tenant).order_by(Tenant.id)).first().id
        with pytest.raises(cadastros.CadastroInvalido, match="Ref T1, Ref T2"):  # categoria vem antes
            cadastros.importar_tabelas(db, t, cadastros.ler_tabelas(arq))
        db.add_all([Cargo(tenant_id=t, nome="Ref T1"), Cargo(tenant_id=t, nome="Ref T2")])
        db.commit()
        r = cadastros.importar_tabelas(db, t, cadastros.ler_tabelas(arq))
        assert (r.novas, r.ligadas, r.iguais) == (3, 0, 0)
        db.commit()
        r = cadastros.importar_tabelas(db, t, cadastros.ler_tabelas(arq))
        assert (r.novas, r.ligadas, r.iguais) == (0, 0, 3)
        tabs = {x.chave: db.get(TabelaPreco, x.registro_id)
                for x in db.scalars(select(MigReferencia).where(MigReferencia.entidade == "tabela_preco"))}
        assert sorted(i.valor_hora for i in tabs["90"].itens) == [Decimal("350"), Decimal("1750")] and tabs["90"].ativo
        assert tabs["91"].ativo is False and tabs["92"].ativo and tabs["92"].itens[0].valor_hora == 0


@pytest.mark.parametrize("linha", ["1\tA\tB\t10\t2", "1\tA\tB\tx\t1", "1\tA\tB\t1\t1\n1\tA\tb\t2\t1", "1\tA\tB\t1\t1\n1\tC\tD\t2\t1",
                                   "1\tA\tB\t1\t1\n2\tA\tB\t2\t1"])
def test_tabela_com_problema_nao_importa(linha):
    with pytest.raises(cadastros.CadastroInvalido):
        cadastros.ler_tabelas(CAB + linha)


CAB_PROF = ("cdFuncionario\tCategoria do Profissional\tdsNome\tdsLogradouro\tdsNumeroLogradouro\tdsBairro\tdsCidade\tdsEstado\tdsCEP\tdsEmail\t"
            "dsCPF\tdsRG\tdtNascimento\tdsCargo\tdtAdmissao\tdtDemissao\tdsComplemento\tdsOAB\tisAtivo\n")


def _prof(cod, nome, email, cpf, oab="", ativo="1", cep="4159060", saida=""):
    return (f"{cod}\tRef P1\t{nome}\tRua A\t10\tCentro\tSâo Paulo \tSP\t{cep}\t{email}\t{cpf}\t43,994,731-5\t1990-01-12 00:00:00.000\tAdvogada\t"
            f"2024-06-10 11:10:19.000\t{saida}\t\t{oab}\t{ativo}\n")


def test_importa_profissionais_sem_acesso_e_com_o_codigo(cliente):  # noqa: F811
    arq = CAB_PROF + (_prof(801, "Jessica Antiga", "jessica@refp.com.br", "52998224725", "469318 SP", "0", saida="2025-03-17 00:00:00.000")
                      + _prof(802, "Jéssica Nova ", "jessica@refp.com.br", "1234567890", "361.076", cep="542200")
                      + _prof(803, "Carlos Augusto Ref", "carlos@refp.com.br", "11144477735"))
    with SessionLocal() as db:
        t = db.scalars(select(Tenant).order_by(Tenant.id)).first().id
        db.add(Cargo(tenant_id=t, nome="Ref P1"))
        db.add(Usuario(tenant_id=t, nome="Carlos Ref", email="carlos@refp.com.br", acesso_sistema=True, logradouro="Rua Dele"))
        db.commit()
        r = cadastros.importar_profissionais(db, t, cadastros.ler_profissionais(arq))
        assert (r.novas, r.ligadas, r.iguais) == (2, 1, 0)
        assert any("CEP 542200" in x for x in r.ressalvas) and any("801" in x and "já é de outra pessoa" in x for x in r.ressalvas)
        db.commit()
        r = cadastros.importar_profissionais(db, t, cadastros.ler_profissionais(arq))
        assert (r.novas, r.ligadas, r.iguais) == (0, 0, 3)
        us = {x.chave: db.get(Usuario, x.registro_id) for x in db.scalars(select(MigReferencia).where(MigReferencia.entidade == "usuario"))}
        nova, antiga, carlos = us["802"], us["801"], us["803"]
        assert nova.email == "jessica@refp.com.br" and nova.ativo and not nova.acesso_sistema and not nova.convite_pendente
        assert nova.cpf == "01234567890" and nova.oab == "SP 361.076" and nova.cep is None and nova.cidade == "São Paulo"
        assert antiga.email.endswith("@sem-email.mayajus.com.br") and not antiga.ativo and antiga.cep == "04159060"
        f = db.scalar(select(FichaRH).where(FichaRH.usuario_id == antiga.id))
        assert f.data_demissao == date(2025, 3, 17) and f.data_nascimento == date(1990, 1, 12) and f.rg == "43.994.731-5"
        # quem já usava o sistema continua igual; só o vazio foi preenchido, e o nome da origem leva até ele
        assert carlos.nome == "Carlos Ref" and carlos.acesso_sistema and carlos.logradouro == "Rua Dele" and carlos.cpf == "11144477735"
        assert us["carlos augusto ref"].id == carlos.id
        assert (nova.login, antiga.login, carlos.login) == ("jessica", None, "carlos")  # começo do e-mail, só de quem está ativo


def test_profissional_com_cpf_errado_entra_sem_cpf():
    p = cadastros.ler_profissionais(CAB_PROF + _prof(1, "Fulana", "f@x.com", "11144477736"))[0]
    assert p.cpf is None and "CPF" in p.ressalvas[0]
    with pytest.raises(cadastros.CadastroInvalido):
        cadastros.ler_profissionais(CAB_PROF + _prof(1, "Fulana", "", "") + _prof(1, "Beltrana", "", ""))
