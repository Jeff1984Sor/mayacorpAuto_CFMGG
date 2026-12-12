"""Valor de referência da categoria do profissional e a importação com o código do sistema anterior."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.core.models import Cargo, Tenant, Usuario
from app.modules.faturamento import listas
from app.modules.faturamento.models import AreaAtuacao, Contrato, Revisao, TabelaPreco
from app.modules.faturamento.tipos_caso import ListaItem
from app.modules.migracao import cadastros
from app.modules.migracao.models import MigReferencia
from app.modules.rh.models import FichaRH
from app.modules.rpa_nfse.models import Emissora, Tomador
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
    arq = CAB_PROF + (_prof(801, "Jessica Antiga", "jessica@refp.com.br", "73184620590", "469318 SP", "0", saida="2025-03-17 00:00:00.000")
                      + _prof(802, "Jéssica Nova ", "jessica@refp.com.br", "1234567890", "361.076", cep="542200")
                      + _prof(803, "Carlos Augusto Ref", "carlos@refp.com.br", "64092731850"))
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
        assert carlos.nome == "Carlos Ref" and carlos.acesso_sistema and carlos.logradouro == "Rua Dele" and carlos.cpf == "64092731850"
        assert us["carlos augusto ref"].id == carlos.id
        assert (nova.login, antiga.login, carlos.login) == ("jessica", None, "carlos")  # começo do e-mail, só de quem está ativo


def test_profissional_com_cpf_errado_entra_sem_cpf():
    p = cadastros.ler_profissionais(CAB_PROF + _prof(1, "Fulana", "f@x.com", "11144477736"))[0]
    assert p.cpf is None and "CPF" in p.ressalvas[0]
    with pytest.raises(cadastros.CadastroInvalido):
        cadastros.ler_profissionais(CAB_PROF + _prof(1, "Fulana", "", "") + _prof(1, "Beltrana", "", ""))


CAB_CLI = "Situação\tTipo\tGrupo\tcdCliente\tNome\tCPF\tCNPJ\tEndereço\tBairro\tCidade\tEstado\tCEP\tPaís\tTelefone\tContato\tE-mail\n"


def _cli(cod, nome, cpf="", cnpj="", contato="Ana", email="ana@refc.com.br", fone="32025077", sit="Ativo", end="Av. Teste, 900, Conj 31", cidade="São Paulo9",
         uf="São Paulo", cep="04548003  ", grupo="[Sem Grupo]"):
    tipo = "PF" if cpf else "PJ"
    return f"{sit}\t{tipo}\t{grupo}\t{cod}\t{nome}\t{cpf}\t{cnpj}\t{end}\t[SEM BAIRRO]\t{cidade}\t{uf}\t{cep}\tBrasil\t{fone}\t{contato}\t{email}\n"


def test_importa_clientes_um_por_codigo_com_todos_os_contatos(cliente):  # noqa: F811
    arq = CAB_CLI + (
        _cli(9001, "Refc Incorporadora Ltda", cnpj="90735142000190")
        + _cli(9001, "Refc Incorporadora Ltda", cnpj="90735142000190", contato="Beto", email="beto@refc.com.br,", fone="970282492")
        + _cli(9001, "Refc Incorporadora Ltda", cnpj="90735142000190")  # linha idêntica não repete o contato
        + _cli(9002, "Refc Sem Documento Ltda", cnpj="[Sem CNPJ]", email="x@y@z.com", fone="3344", cep="[SEM CEP]", sit="Inativo", grupo="Grupo X")
        + _cli("#N/D", "Refc Sem Código", cpf="38216455046", cidade="San Mateo", uf="CA", cep="00094403"))
    with SessionLocal() as db:
        t = db.scalars(select(Tenant).order_by(Tenant.id)).first().id
        r = cadastros.importar_clientes(db, t, cadastros.ler_clientes(arq))
        assert (r.novas, r.ligadas, r.iguais) == (3, 0, 0)
        db.commit()
        r = cadastros.importar_clientes(db, t, cadastros.ler_clientes(arq))
        assert (r.novas, r.ligadas, r.iguais) == (0, 0, 3)

        def por(chave):
            return db.get(Tomador, db.scalar(select(MigReferencia.registro_id).where(MigReferencia.entidade == "cliente", MigReferencia.chave == chave)))

        a, b, c = por("9001"), por("9002"), por("38216455046")
        assert por("90735142000190").id == a.id and por("nome:refc sem documento ltda").id == b.id  # como faturas e casos citam o cliente
        assert [(x["nome"], x["email"], x["telefone"], x["celular"], x["principal"]) for x in a.contatos] == [
            ("Ana", "ana@refc.com.br", "32025077", None, True), ("Beto", "beto@refc.com.br", None, "970282492", False)]
        assert a.emails == ["ana@refc.com.br"] and a.telefone == "32025077" and a.pessoa_id and a.ativo
        assert (a.logradouro, a.numero, a.complemento, a.bairro, a.cidade, a.uf, a.cep) == (
            "Av. Teste", "900", "Conj 31", None, "São Paulo", "SP", "04548003")
        assert not b.ativo and b.cpf_cnpj is None and b.cep is None and b.emails == [] and "Grupo X" in b.observacoes
        assert b.telefone is None and b.telefones == [] and b.contatos[0]["telefone"] == "3344"
        assert "x@y@z.com" in b.contatos[0]["observacao"]
        assert c.tipo == "PF" and c.uf is None and c.cep is None and "00094403" in c.observacoes
        # o código que faltava chega depois: liga no mesmo cliente
        r = cadastros.importar_clientes(db, t, cadastros.ler_clientes(CAB_CLI + _cli(9003, "Refc Sem Código", cpf="38216455046")))
        assert (r.novas, r.ligadas) == (0, 1) and por("9003").id == c.id and len(c.contatos) == 1


def test_cliente_com_problema_nao_importa():
    for linhas in (_cli(1, "Um Ltda", cnpj="90735142000191"), _cli(1, "Um Ltda", cnpj="90735142000190") + _cli(2, "Um Ltda", cnpj="90735142000190"),
                   _cli(1, "Um Ltda") + _cli(1, "Dois Ltda")):
        with pytest.raises(cadastros.CadastroInvalido):
            cadastros.ler_clientes(CAB_CLI + linhas)


def test_importa_areas_e_desativa_as_que_nao_estao_na_lista(cliente):  # noqa: F811
    arq = "cdArea\tdsNome\n9527\tRefa Consultivo\n9524\tImobiliario\n9528\tRefa Societário\n9529\tRefa Societário\n"
    with SessionLocal() as db:
        t = Tenant(nome="Escritório das áreas", slug="refa-areas")
        db.add(t)
        db.flush()
        linhas = cadastros.ler_areas(arq)
        r = cadastros.importar_areas(db, t.id, linhas, so_estas=True)
        assert (r.novas, r.ligadas) == (2, 2)

        def nomes():
            return sorted(db.scalars(select(AreaAtuacao.nome).where(AreaAtuacao.tenant_id == t.id, AreaAtuacao.ativo)))

        assert nomes() == ["Imobiliário", "Refa Consultivo", "Refa Societário"]
        refs = dict(db.execute(select(MigReferencia.chave, MigReferencia.registro_id).where(MigReferencia.tenant_id == t.id)).all())
        total = select(func.count()).select_from(AreaAtuacao).where(AreaAtuacao.tenant_id == t.id)
        assert db.scalar(total) == len(listas.AREAS) + 2  # as outras continuam lá, desativadas
        assert refs["9528"] == refs["9529"] and len(refs) == 4
        # área que o escritório excluir não volta quando uma versão futura trouxer um item padrão novo
        db.delete(db.scalar(select(AreaAtuacao).where(AreaAtuacao.tenant_id == t.id, AreaAtuacao.nome == "Cível")))
        db.delete(db.scalars(select(ListaItem).where(ListaItem.tenant_id == t.id)).first())
        db.flush()
        assert listas.garantir_seeds(db, t.id) == 1 and db.scalar(total) == len(listas.AREAS) + 1
        assert cadastros.importar_areas(db, t.id, linhas, so_estas=True).iguais == 4
        db.rollback()


CAB_CON = ("cdContrato\tcdCliente\tdsTitulo\tdsObservacao\tcdSituacaoContrato\tdtInicio\tdtPrevistaEncerramento\tcdModeloNotaConfiguracao\t"
           "dtEncerramento\tcdFuncionarioResponsavel\tcdEmpresaFaturamento\n")


def test_importa_contratos_com_o_numero_de_origem(cliente):  # noqa: F811
    arq = CAB_CON + ("7001\t8201\tRefk Honorários \t\t1\t2021-08-13 15:52:40.997\t\t14\t\t8551\t71\n"
                     "7002\t8201\tRefk Encerrado\tObs\t3\t2021-08-13 10:00:00.000\t\t5\t2022-04-08 00:00:00.000\t8554\t71\n"
                     "7003\t8299\tRefk Sem cliente\t\t1\t2023-02-01 16:10:25.000\t\t5\t\t8551\t71\n")
    with SessionLocal() as db:
        t = Tenant(nome="Escritório dos contratos", slug="refk-contratos")
        db.add(t)
        db.flush()
        cli = Tomador(tenant_id=t.id, tipo="PJ", nome="Refk Cliente", emails=[])
        em = Emissora(tenant_id=t.id, razao_social="Refk Emissora", cnpj="90735142000190", ccm="1")
        ana = Usuario(tenant_id=t.id, nome="Refk Ana", email="ana@refk.com.br", ativo=True)
        ex = Usuario(tenant_id=t.id, nome="Refk Ex", email="ex@refk.com.br", ativo=False)
        db.add_all([cli, em, ana, ex])
        db.flush()
        for e, c, x in (("cliente", "8201", cli), ("emissora", "71", em), ("usuario", "8551", ana), ("usuario", "8554", ex)):
            db.add(MigReferencia(tenant_id=t.id, entidade=e, chave=c, registro_id=x.id))
        db.flush()
        linhas = cadastros.ler_contratos(arq)
        r = cadastros.importar_contratos(db, t.id, linhas, com_emissora=False)
        assert r.novas == 2 and any("7003" in x and "NÃO importado" in x for x in r.ressalvas)
        a, b = db.scalars(select(Contrato).where(Contrato.tenant_id == t.id).order_by(Contrato.numero))
        assert (a.numero, a.nome, a.ativo, a.data_inicio, a.data_fim, a.revisor_id, a.emissora_id) == (
            7001, "Refk Honorários", True, date(2021, 8, 13), None, ana.id, None)
        assert (b.ativo, b.data_fim, b.revisor_id, b.observacao) == (False, date(2022, 4, 8), None, "Obs")
        # a emissora e o cliente que faltavam chegam depois
        db.add(MigReferencia(tenant_id=t.id, entidade="cliente", chave="8299", registro_id=cli.id))
        db.flush()
        r = cadastros.importar_contratos(db, t.id, linhas)
        assert (r.novas, r.ligadas, r.iguais) == (1, 2, 0) and a.emissora_id == b.emissora_id == em.id
        assert cadastros.importar_contratos(db, t.id, linhas).iguais == 3
        db.rollback()
    with pytest.raises(cadastros.CadastroInvalido):
        cadastros.ler_contratos(CAB_CON + "1\t1\tX\t\t2\t\t\t5\t\t51\t1\n")


def test_revisores_do_contrato_principal_e_demais(cliente):  # noqa: F811
    arq = "cdContratoRevisor\tcdContrato\tcdFuncionario\n" + "".join(f"{i}\t{c}\t{p}\n" for i, (c, p) in enumerate(
        [("8801", "1"), ("8801", "2"), ("8801", "1"), ("8802", "1"), ("8803", "9"), ("8803", "2"), ("8899", "1"), ("8804", "2"), ("8804", "1"), ("8804", "3")], 1))
    origem = cadastros.ler_revisores(arq)
    assert origem["8801"] == ["1", "2"] and origem["8804"] == ["2", "1", "3"]  # repetido entra uma vez só
    with SessionLocal() as db:
        t = Tenant(nome="Escritório dos revisores", slug="refr-revisores")
        db.add(t)
        db.flush()
        cli = Tomador(tenant_id=t.id, tipo="PJ", nome="Refr Cliente", emails=[])
        us = {k: Usuario(tenant_id=t.id, nome=f"Refr {k}", email=f"u{k}@refr.com.br", ativo=k != "9") for k in "1239"}
        db.add_all([cli, *us.values()])
        db.flush()
        cs = {n: Contrato(tenant_id=t.id, numero=int(n), tomador_id=cli.id, nome=f"Refr {n}", revisor_id=us[r].id)
              for n, r in (("8801", "2"), ("8802", "3"), ("8803", "2"), ("8804", "1"))}
        db.add_all(cs.values())
        db.flush()
        db.add_all([MigReferencia(tenant_id=t.id, entidade="usuario", chave=k, registro_id=u.id) for k, u in us.items()]
                   + [MigReferencia(tenant_id=t.id, entidade="contrato", chave=n, registro_id=c.id) for n, c in cs.items()])
        db.flush()
        r = cadastros.importar_revisores(db, t.id, origem)

        def quem(n):
            db.refresh(cs[n])
            return [cs[n].revisor_id, *(x.usuario_id for x in cs[n].outros_revisores)]

        u = {k: x.id for k, x in us.items()}
        assert quem("8801") == [u["2"], u["1"]]  # o responsável segue como principal
        assert quem("8802") == [u["1"]]  # o responsável não era revisor
        assert quem("8803") == [u["2"]]  # inativo não vira revisor
        assert quem("8804") == [u["1"], u["2"], u["3"]]
        assert any("8899" in x for x in r.ressalvas) and any("8803" in x and "9" in x for x in r.ressalvas)
        r = cadastros.importar_revisores(db, t.id, origem)
        assert r.novas == 0 and quem("8804") == [u["1"], u["2"], u["3"]]
        db.rollback()


def test_contrato_com_varios_revisores_na_api(cliente):  # noqa: F811
    h = _login(cliente)
    tid = cliente.post("/api/nfse/tomadores", headers=h, json={"tipo": "PJ", "nome": "Refv Cliente", "emails": []}).json()["id"]
    with SessionLocal() as db:
        t = db.scalars(select(Tenant).order_by(Tenant.id)).first().id
        us = [Usuario(tenant_id=t, nome=f"Refv {n}", email=f"{n}@refv.com.br", acesso_sistema=True) for n in "abc"]
        db.add_all(us)
        db.commit()
        a, b, c = (x.id for x in us)
    base = {"tomador_id": tid, "nome": "Refv contrato"}
    k = cliente.post("/api/faturamento/contratos", headers=h, json={**base, "revisor_id": a, "outros_revisores_ids": [b, a, b]}).json()
    assert k["revisor_id"] == a and [x["id"] for x in k["revisores"]] == [b]
    url = f"/api/faturamento/contratos/{k['id']}"
    k = cliente.put(url, headers=h, json=base).json()  # quem não manda os revisores não apaga
    assert k["revisor_id"] == a and [x["nome"] for x in k["revisores"]] == ["Refv b"]
    k = cliente.put(url, headers=h, json={**base, "revisor_id": None, "outros_revisores_ids": [c, b]}).json()
    assert k["revisor_id"] == c and [x["id"] for x in k["revisores"]] == [b]  # sem principal, o primeiro assume
    r = cliente.post("/api/faturamento/contratos/alterar-lote", headers=h, json={"ids": [k["id"]], "campos": {"revisor_id": b}})
    assert r.status_code == 200
    k = cliente.get(url, headers=h).json()
    assert k["revisor_id"] == b and k["revisores"] == []  # o principal nunca se repete entre os demais
    k = cliente.put(url, headers=h, json={**base, "revisor_id": a, "outros_revisores_ids": [c]}).json()
    hoje = date.today()
    with SessionLocal() as db:
        db.add(Revisao(tenant_id=t, numero=98765, contrato_id=k["id"], tomador_id=tid, aba="honorarios", de=hoje, ate=hoje, responsavel_id=a))
        db.commit()

    def minhas(uid):
        return [x for x in cliente.get("/api/faturamento/revisoes", headers=h, params={"responsavel_id": uid}).json() if x["numero"] == 98765]

    assert minhas(a)[0]["outros_revisores"] == ["Refv c"] and minhas(c) and not minhas(b)
    assert cliente.put(url, headers=h, json={**base, "outros_revisores_ids": [999999]}).status_code == 400
    cliente.delete(url, headers=h)


def test_pagadores_do_contrato(cliente):  # noqa: F811
    arq = ("cdContrato\tcdPagador(cdclientE)\tvlPctParticipacao\n6601\t61\t100.00\n6602\t62\t100.00\n6602\t62\t100.00\n6603\t62\t70.00\n"
           "6603\t63\t30.00\n6604\t61\t100.00\n6604\t62\t100.00\n6605\t69\t100.00\n6699\t61\t100.00\n")
    origem = cadastros.ler_pagadores(arq)
    with SessionLocal() as db:
        t = Tenant(nome="Escritório dos pagadores", slug="refp-pagadores")
        db.add(t)
        db.flush()
        cl = {k: Tomador(tenant_id=t.id, tipo="PJ", nome=f"Refp {k}", emails=[]) for k in ("61", "62", "63")}
        db.add_all(cl.values())
        db.flush()
        cs = {str(n): Contrato(tenant_id=t.id, numero=n, tomador_id=cl["61"].id, nome=f"Refp {n}") for n in range(6601, 6606)}
        db.add_all(cs.values())
        db.flush()
        db.add_all([MigReferencia(tenant_id=t.id, entidade="cliente", chave=k, registro_id=x.id) for k, x in cl.items()]
                   + [MigReferencia(tenant_id=t.id, entidade="contrato", chave=k, registro_id=x.id) for k, x in cs.items()])
        db.flush()
        r = cadastros.importar_pagadores(db, t.id, origem)
        assert (r.novas, r.iguais, len(r.ressalvas)) == (2, 1, 3)
        ids = {k: x.id for k, x in cl.items()}
        assert cs["6601"].pagadores == [] and cs["6602"].cotas() == [(ids["62"], 100)]
        assert cs["6603"].cotas() == [(ids["62"], 70), (ids["63"], 30)]
        assert cs["6604"].pagadores == [] and any("6604" in x and "100%" in x for x in r.ressalvas)  # dois de 100%: não adivinha
        r = cadastros.importar_pagadores(db, t.id, origem)
        assert (r.novas, r.iguais) == (0, 3)
        db.rollback()


CAB_CASO = "cdProcesso\tdstitulo\tcdCliente\tcdContrato\t(Nenhum nome de coluna)\tdtCriacao\tcdArea\tcdResponsavel\tnrSituacao\n"


def test_importa_casos_e_o_excluido_so_aparece_no_cliente(cliente):  # noqa: F811
    from app.modules.faturamento import service as fat
    from app.modules.faturamento.models import Caso, StatusCaso

    h = _login(cliente)
    cli_id = cliente.post("/api/nfse/tomadores", headers=h, json={"tipo": "PJ", "nome": "Refc Cliente"}).json()["id"]
    k_id = cliente.post("/api/faturamento/contratos", headers=h, json={"tomador_id": cli_id, "nome": "Refc Contrato"}).json()["id"]
    linha = "{}\t{}\t9501\t{}\tConsultivo\t2021-08-13 16:01:48.397\t9524\t9555\t{}\n"
    arq = CAB_CASO + (linha.format(95001, "Refc Ativo", 9701, 1) + linha.format(95002, "Refc Encerrado 2", 9701, 2)
                      + linha.format(95003, "Refc Encerrado 3", 9701, 3) + linha.format(95004, "Refc Excluído", 9701, 99)
                      + linha.format(95005, "Refc Sem contrato", 9799, 1))
    with SessionLocal() as db:
        k = db.get(Contrato, k_id)
        t = k.tenant_id
        ana = Usuario(tenant_id=t, nome="Refc Ana", email="refc.ana@x.com.br", ativo=True)
        area = AreaAtuacao(tenant_id=t, nome="Refc Área")
        db.add_all([ana, area])
        db.flush()
        for e, c, rid in (("cliente", "9501", cli_id), ("contrato", "9701", k_id), ("usuario", "9555", ana.id), ("area", "9524", area.id)):
            db.add(MigReferencia(tenant_id=t, entidade=e, chave=c, registro_id=rid))
        db.flush()
        linhas = cadastros.ler_casos(arq)
        r = cadastros.importar_casos(db, t, linhas)
        assert r.novas == 4 and any("95005" in x and "NÃO importado" in x for x in r.ressalvas)
        assert cadastros.importar_casos(db, t, linhas).iguais == 4
        casos = {c.numero: c for c in db.scalars(select(Caso).where(Caso.contrato_id == k_id))}
        a = casos[95001]
        assert (a.titulo, a.area_id, a.responsavel_id, a.data_abertura, a.tipo_caso, a.status) == (
            "Refc Ativo", area.id, ana.id, date(2021, 8, 13), "consultivo", StatusCaso.aberto)
        assert [casos[n].status.value for n in (95002, 95003, 95004)] == ["encerrado", "encerrado", "excluido"]
        db.commit()
        cid, aberto = casos[95004].id, a.id
    with pytest.raises(cadastros.CadastroInvalido):
        cadastros.ler_casos(CAB_CASO + linha.format(1, "X", 1, 7))

    def numeros(**p):
        return {c["numero"] for c in cliente.get("/api/faturamento/casos", headers=h, params=p).json()}

    assert numeros(tomador_id=cli_id) == numeros(contrato_id=k_id) == {95001, 95002, 95003} and 95004 not in numeros()
    assert numeros(tomador_id=cli_id, status="excluido") == {95004}
    assert cliente.get("/api/faturamento/casos", headers=h, params={"status": "excluido"}).status_code == 400
    assert cliente.get(f"/api/faturamento/contratos/{k_id}", headers=h).json()["qtd_casos"] == 3
    # não recebe lançamento nem é cobrado
    horas = {"data": "2026-01-10", "minutos": 60, "descricao": "Refc"}
    assert cliente.post(f"/api/faturamento/casos/{cid}/timesheet", headers=h, json=horas).status_code == 409
    assert cliente.post("/api/faturamento/tarefas", headers=h, json={"titulo": "Refc", "caso_id": cid}).status_code == 409
    desp = {"data": "2026-01-10", "descricao": "Refc custas", "valor": "10.00", "tipo": "custas"}
    assert cliente.post(f"/api/faturamento/casos/{aberto}/despesas", headers=h, json=desp).status_code == 201

    def pendentes():
        with SessionLocal() as db:
            return len(fat.pendencias(db, t, aba="despesas", de=date(2026, 1, 1), ate=date(2026, 1, 31), contrato_ids=[k_id]))

    assert pendentes() == 1
    ficha = cliente.get(f"/api/faturamento/casos/{aberto}", headers=h).json()
    corpo = {"titulo": ficha["titulo"], "tipo_caso": "consultivo", "status": "excluido"}
    assert cliente.put(f"/api/faturamento/casos/{aberto}", headers=h, json=corpo).status_code == 200
    assert pendentes() == 0 and numeros(tomador_id=cli_id, status="excluido") == {95001, 95004}
    assert cliente.put(f"/api/faturamento/casos/{aberto}", headers=h, json={**corpo, "status": "aberto"}).status_code == 200
    assert pendentes() == 1


CAB_HORA = ("cdPlanilhaHoras\tcdCliente\tcdContrato\tcdProcesso\tcdFuncionarioBeneficiario\tdsTitulo\tdtLancamento\tdtExecucao\t"
            "nrQtdMinutos\tdsDescricao\n")


def test_importa_horas_no_caso_do_contrato(cliente):  # noqa: F811
    from app.modules.faturamento.models import Caso, Timesheet

    h = _login(cliente)
    cli_id = cliente.post("/api/nfse/tomadores", headers=h, json={"tipo": "PJ", "nome": "Refh Cliente"}).json()["id"]
    ks = [cliente.post("/api/faturamento/contratos", headers=h, json={"tomador_id": cli_id, "nome": f"Refh {n}"}).json()["id"] for n in (1, 2)]
    linha = "{}\t9601\t{}\t{}\t9655\tRefh título\t2022-04-09 13:49:47.157\t2022-04-06 00:00:00.000\t{}\tRefh reunião\n"
    with SessionLocal() as db:
        t = db.get(Contrato, ks[0]).tenant_id
        ana = Usuario(tenant_id=t, nome="Refh Ana", email="refh.ana@x.com.br", ativo=False)
        casos = [Caso(tenant_id=t, numero=96000 + n, contrato_id=k, titulo=f"Refh caso {n}") for n, k in enumerate((ks[0], ks[1], ks[1]), start=1)]
        db.add_all([ana, *casos])
        db.flush()
        for e, c, rid in (("cliente", "9601", cli_id), ("contrato", "9611", ks[0]), ("contrato", "9612", ks[1]), ("usuario", "9655", ana.id),
                          *(("caso", str(c.numero), c.id) for c in casos)):
            db.add(MigReferencia(tenant_id=t, entidade=e, chave=c, registro_id=rid))
        db.flush()
        arq = CAB_HORA + linha.format(1, 9611, "", 30) + linha.format(2, 9612, 96002, 85) + linha.format(3, 9612, "", 50)
        r = cadastros.importar_horas(db, t, cadastros.ler_horas(arq))
        assert r.novas == 2 and len(r.ressalvas) == 1 and "1 lançamentos (50 minutos) NÃO importados: contrato 9612 tem 2 casos" in r.ressalvas[0]
        a, b = db.scalars(select(Timesheet).where(Timesheet.profissional_id == ana.id).order_by(Timesheet.minutos))
        assert (a.caso_id, a.data, a.minutos, a.descricao, a.faturavel) == (casos[0].id, date(2022, 4, 6), 30, "Refh reunião", True)
        assert b.caso_id == casos[1].id and a.criado_em.isoformat().startswith("2022-04-09T13:49:47")
        # o código do caso chega depois: entra a que faltava e acerta a que estava em outro caso
        r = cadastros.importar_horas(db, t, cadastros.ler_horas(CAB_HORA + linha.format(1, 9611, "", 30) + linha.format(2, 9612, 96003, 85)
                                                                + linha.format(3, 9612, 96003, 50)))
        assert (r.novas, r.ligadas, r.iguais) == (1, 1, 1) and b.caso_id == casos[2].id
        # caso que mudou de contrato no mesmo cliente: a hora segue o caso
        r = cadastros.importar_horas(db, t, cadastros.ler_horas(CAB_HORA + linha.format(4, 9611, 96003, 20)))
        assert r.novas == 1 and r.ressalvas[0].startswith("1 lançamentos seguem o contrato atual do caso")
        assert cadastros.importar_horas(db, t, cadastros.ler_horas(CAB_HORA + linha.format(5, 9611, 99999, 20))).novas == 0
        db.rollback()
    for ruim in (linha.format(1, 9611, "", 0), linha.format(1, 9611, "", 30) * 2):
        with pytest.raises(cadastros.CadastroInvalido):
            cadastros.ler_horas(CAB_HORA + ruim)


def test_timesheet_soma_o_periodo_inteiro_mesmo_com_a_lista_cortada(cliente, monkeypatch):  # noqa: F811
    from app.modules.faturamento import timesheet as central

    h = _login(cliente)
    cli_id = cliente.post("/api/nfse/tomadores", headers=h, json={"tipo": "PJ", "nome": "Refl Cliente"}).json()["id"]
    k = cliente.post("/api/faturamento/contratos", headers=h, json={"tomador_id": cli_id, "nome": "Refl"}).json()["id"]
    c = cliente.post(f"/api/faturamento/contratos/{k}/casos", headers=h, json={"titulo": "Refl caso", "tipo_caso": "consultivo"}).json()["id"]
    for dia in ("2025-01-02", "2025-01-20", "2025-01-21", "2025-01-22"):
        assert cliente.post(f"/api/faturamento/casos/{c}/timesheet", headers=h,
                            json={"data": dia, "minutos": 60, "descricao": "Refl hora"}).status_code == 201
    monkeypatch.setattr(central, "MAX_ITENS", 2)
    r = cliente.get("/api/faturamento/timesheet", headers=h, params={"de": "2025-01-01", "ate": "2025-01-31", "caso_id": c}).json()
    assert (r["resumo"]["lancamentos"], r["resumo"]["minutos"]) == (4, 240)
    assert [x["data"] for x in r["itens"]] == ["2025-01-22", "2025-01-21", "2025-01-02"]  # as últimas e a 1ª semana
