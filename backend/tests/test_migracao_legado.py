"""Importador do sistema anterior (app/modules/migracao): números mantidos, totais, situações, regras de cobrança,
idempotência, simulação, nota migrada sem PDF nas rotas, Itens a faturar depois da migração, financeiro e os dados de
demonstração.

As planilhas são SINTÉTICAS (nomes e CNPJ fictícios, raiz 7070xxxx), montadas aqui no formato das exportações:
cabeçalho na linha 9 (faturas, contratos, regras), na linha 1 (casos) e em duas linhas (despesas). Cada escritório
de teste é um tenant próprio, vazio, no banco da suíte.
"""

import io
from datetime import date, datetime
from decimal import Decimal

import pytest
from openpyxl import Workbook
from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.core.documentos import cnpj_valido
from app.core.models import Identidade, Perfil, Tenant, Usuario
from app.core.security import hash_senha
from app.modules.faturamento import service as fat_service
from app.modules.faturamento.models import (
    Caso,
    Contrato,
    Despesa,
    FaturaItem,
    FormaFaixa,
    RegraCobranca,
    StatusCaso,
    TabelaPreco,
    Timesheet,
    TipoRegra,
)
from app.modules.faturamento.tipos_caso import Envolvimento
from app.modules.financas.models import ConfigFinanceiro, ContaBancaria, Lancamento
from app.modules.migracao import importar, leitura
from app.modules.migracao.importar import Opcoes
from app.modules.migracao.models import MigReferencia
from app.modules.rpa_nfse import fatura as faturas
from app.modules.rpa_nfse.models import Emissora, Fatura, Nfse, Rps, StatusFatura, StatusNfse, TipoFatura, Tomador
from tests.test_api_fluxo import cliente  # noqa: F401  (fixture)
from tests.test_boletos_api import _cnpj

CLIENTE = "Construtora Fictícia Alfa S/A"
DOC = _cnpj(70700001)
OUTRA = "Outra Empresa Beta Ltda"
ESCRITORIO = "Escritório Exportador de Teste Advogados"
SENHA = "Migra@2026x"


def _xlsx(abas: dict[str, list[list]]) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for nome, linhas in abas.items():
        ws = wb.create_sheet(nome[:31])
        for linha in linhas:
            ws.append(linha)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _topo(titulo: str) -> list[list]:
    """As 8 linhas acima do cabeçalho das exportações (título, escritório, data)."""
    return [[], [titulo], [ESCRITORIO], [], ["Exportado em: 01/06/2026 10:00:00"], [], [], []]


def d(ano: int, mes: int, dia: int) -> datetime:
    return datetime(ano, mes, dia)


def faturas_xlsx(extra: list[list] | None = None) -> bytes:
    cab = ["", "Pagador", "CPF/CNPJ do pagador", "Cliente", "CPF/CNPJ do cliente", "Nº do contrato", "Contrato", "Nº do caso", "Caso",
           "Área do caso ", "Regra de cobrança", "Tipo da Nota", "Nº da nota", "NFS-e", "Situação", "Competência da emissão",
           "Data de faturamento", "Valor", "Moeda", "Valor em real", "Data último recebimento", "Valor total recebido"]

    def ln(pagador, contrato, nome, caso, titulo, regra, nota, nfse, sit, comp, data, valor, receb=None, recebido="0,00", tipo="NH"):
        return ["", pagador, DOC, CLIENTE, DOC, contrato, nome, caso or "", titulo or "", "Imobiliario" if caso else "", regra, tipo,
                nota or "", nfse or "", sit, comp, data, valor, "R$", valor, receb or "", recebido]

    linhas = [
        # NH 9001: três contratos, quitada com retenção (4.500,00 faturado, 4.223,25 recebido)
        ln(CLIENTE, 501, "Projeto Um", 701, "Caso Um", "Por Hora Trabalhada", 9001, 8001, "Quitada", "03/2024", d(2024, 3, 10), "3000,00", d(2024, 3, 25), "4223,25"),
        ln(CLIENTE, 502, "Projeto Dois", None, None, "Valor Fixo", 9001, 8001, "Quitada", "03/2024", d(2024, 3, 10), "1000,00", d(2024, 3, 25), "4223,25"),
        ln(CLIENTE, 599, "Projeto Ausente", 706, "Caso do Ausente", "Por Hora Trabalhada", 9001, 8001, "Quitada", "03/2024", d(2024, 3, 10), "500,00", d(2024, 3, 25), "4223,25"),
        # NH 9002: pagador diferente do cliente (a coluna de CNPJ repete o do cliente)
        ln(OUTRA, 502, "Projeto Dois", None, None, "Valor Fixo", 9002, 8002, "Quitada", "04/2024", d(2024, 4, 8), "1000,00", d(2024, 4, 20), "1000,00"),
        ln(CLIENTE, 502, "Projeto Dois", None, None, "Valor Fixo", 9003, 8003, "Cancelada", "05/2024", d(2024, 5, 9), "700,00"),
        ln(CLIENTE, 501, "Projeto Um", 701, "Caso Um", "Por Hora Trabalhada", 9004, None, "Cancelada", "05/2024", d(2024, 5, 9), "200,00"),
        ln(CLIENTE, 501, "Projeto Um", 701, "Caso Um", "Por Hora Trabalhada", 9005, 8005, "Emitida", "05/2026", d(2026, 5, 11), "800,00"),
        ln(CLIENTE, 501, "Projeto Um", 701, "Caso Um", "Por Hora Trabalhada", None, None, "Cancelada", "06/2022", d(2022, 6, 8), "150,00"),
    ]
    return _xlsx({"Faturamento por Contrato e Regr": [*_topo("Faturamento por Contrato e Regra"), cab, *linhas, *(extra or [])]})


def contratos_xlsx() -> bytes:
    cab = ["", "Número do cliente", "Nome do Cliente", "Número do Contrato", "Nome do Contrato", "Situação", "Data de Entrada",
           "Data Prevista de Encerramento", "Data de Inativação", "Revisores", "Regras Ativas"]
    linhas = [["", 1, CLIENTE, 501, "Projeto Um", "Ativo", d(2022, 1, 1), "", "", "Ana Teste", "Por Hora Trabalhada"],
              ["", 1, CLIENTE, 502, "Projeto Dois", "Ativo", d(2023, 2, 1), "", "", "Ana Teste", "Valor Fixo,Valor Fixo"],
              ["", 1, CLIENTE, 503, "Projeto Três", "Ativo", d(2026, 1, 5), "", "", "Ana Teste", "Por Hora Trabalhada"]]
    return _xlsx({"Contratos": [*_topo("Contratos"), cab, *linhas]})


def casos_xlsx() -> bytes:
    cab = ["Cidade", "Nome Cliente", "E-Mail do Cliente", "CPF/CNPJ", "Estado", "Código do Cliente", "Ramo de Atividade", "Título",
           "Área", "Responsável", "Situação", "Data de Encerramento", "Motivo de Encerramento", "Observações", "Tipo de Caso",
           "Telefone do Cliente", "Título do Contrato", "Número do Contrato", "Corresponsáveis", "Data de Criação", "Número do Caso"]

    def caso(numero, titulo, contrato, nome, sit, corr="", enc="", motivo="", area="Imobiliario"):
        return ["São Paulo", CLIENTE, "financeiro@alfa-ficticia.test", DOC, "SP", 1, "Incorporadoras", titulo, area, "Ana Teste", sit,
                enc, motivo, "", "Consultivo", "(11) 5555-0100", nome, contrato, corr, d(2022, 2, 1), numero]

    linhas = [
        caso(701, "Caso Um", 501, "Projeto Um", "EmTramitacao", "Bruno Teste"),
        caso(701, "Caso Um", 501, "Projeto Um", "EmTramitacao", "Carla Teste"),  # linha repetida por corresponsável
        caso(702, "Caso Dois", 502, "Projeto Dois", "Encerrado", "", d(2025, 4, 23), "TransitoEmJulgado", "Área Nova de Teste"),
        caso(703, "Caso Excluído Solto", 501, "Projeto Um", "Excluído"),
        caso(704, "Caso Excluído com Despesa", 501, "Projeto Um", "Excluído"),
        caso(705, "Caso Vivo", 503, "Projeto Três", "EmTramitacao"),
        caso(705, "Caso Morto", 501, "Projeto Um", "Excluído"),  # mesmo número de outro caso
        caso(706, "Caso do Ausente", 599, "Projeto Ausente", "EmTramitacao"),
    ]
    return _xlsx({"Dados agrupados": [cab, *linhas]})


def despesas_xlsx() -> bytes:
    grupos = [None, None, None, None, "DADOS DA DESPESA", None, None, None, None, None, None, None, None, "ALOCAÇÃO DE DÉBITO"]
    cab = ["Número", "Data da despesa", "Lancador", "Favorecido", "Categoria", "Data Lancamento", "Descrição", "Valor", "Situação",
           "Tipo do Lançamento", "Documento", "Fornecedor", "Cliente", "Contrato", "Caso", "Percentual", "Valor", "Nota"]

    def desp(numero, data, categoria, valor, contrato, caso, alocado, nota, pct=100):
        return [numero, data, "Davi Lançador", "Davi Lançador", categoria, data, f"Despesa de teste {numero}", valor, "Aprovado",
                "Reembolso", None, "Fornecedor Teste", f"1 - {CLIENTE}", contrato, caso, pct, alocado, nota]

    linhas = [
        desp(11, "05/02/2024", "Cartório", "R$ 50,00", "501 - Projeto Um", "701 - Caso Um", "R$ 50,00", 301),
        desp(12, "20/02/2024", "Motoboy", "R$ 30,00", "501 - Projeto Um", "701 - Caso Um", "R$ 30,00", 301),
        desp(13, "01/10/2026", "Certidões", "R$ 20,00", "501 - Projeto Um", "701 - Caso Um", "R$ 20,00", None),
        desp(14, "02/10/2026", "Táxi-Uber", "R$ 40,00", "501 - Projeto Um", "704 - Caso Excluído com Despesa", "R$ 40,00", None),
        desp(15, "10/03/2024", "Correios", "R$ 60,00", "501 - Projeto Um", "705 - Caso Morto", "R$ 60,00", 302),
        desp(16, "25/02/2024", "Cópias", "R$ 15,00", "501 - Projeto Um", "701 - Caso Um", "R$ 10,00", 301, 66.67),
        # 2ª alocação da despesa 16: linha sem número
        [None, None, None, None, None, None, None, None, None, None, None, None, f"1 - {CLIENTE}", "502 - Projeto Dois", "702 - Caso Dois",
         33.33, "R$ 5,00", 301],
    ]
    return _xlsx({"Lançamentos": [grupos, cab, *linhas]})


def regras_xlsx() -> bytes:
    comum = ["", "Nº Cliente", "Nome Cliente", "Nº Contrato", "Situação Contrato", "Nº Caso", "Título Caso", "Regra", "Status da Regra"]
    limites = ["Limite Mínimo", "Limite Máximo", "Moeda Limites", "Data Início da Regra", "Data Fim da Regra", "Limite da regra",
               "Moeda Limite da Regra", "Limite Banco de Horas", "Moeda Limite Banco de Horas"]
    faixa = ["Intervalo Inicial", "Intervalo Final", "Percentual", "Valor Fixo", "Tabela de Preço", "Moeda"]

    def base(contrato, regra, status, caso="", titulo=""):
        return ["", 1, CLIENTE, contrato, "Ativo", caso, titulo, regra, status]

    hora = [[*comum, "Nome Tabela de Preço", *limites],
            [*base(501, "Por Hora Trabalhada", "Ativa"), "Tabela Teste 2026", 0, 0, "Não Definido", d(2022, 1, 1), "", 20000, "Real", 0, "Não Definido"]]
    prog = [[*comum, *limites, *faixa, *faixa],
            [*base(503, "Por Hora Trabalhada", "Ativa"), 0, 0, "Não Definido", d(2026, 1, 5), "", 0, "Não Definido", 0, "Não Definido",
             0, 5, 0, 0, "Zerada", "Real", 6, "      ", 0, 0, "Tabela Teste 2026", "Real"]]
    cab_fixo = [*comum, "Valor", "Moeda", "Data de Pagamento", "Observação"]
    fixo = [cab_fixo,
            [*base(502, "Valor Fixo", "Ativa"), 1000, "Real", d(2024, 3, 1), "Parcela de teste A"],  # faturada na NH 9001
            [*base(502, "Valor Fixo", "Ativa"), 1000, "Real", d(2024, 4, 1), "Parcela de teste B"],  # mesmo valor: NH 9002
            [*base(502, "Valor Fixo", "Ativa"), 2500, "Real", d(2030, 1, 1), "Parcela de teste C"],  # ainda a cobrar
            [*base(502, "Valor Fixo", "Inativa"), 300, "Real", d(2023, 6, 1), "Parcela de teste D"],
            [*base(502, "Valor Fixo", "Ativa"), 0, "Real", d(2026, 10, 1), ""],
            [*base(502, "Valor Fixo", "Ativa"), 700, "Real", d(2024, 5, 1), "Parcela de teste F"]]  # só em fatura cancelada
    evento = [[*comum, "Data Início da Regra", "Data Fim da Regra", "Evento", "Valor"],
              [*base(501, "Cobrança por Evento", "Inativa", 701, "Caso Um"), d(2021, 3, 15), "", "Sentença", 3447.36]]
    return _xlsx({"Por Hora Trabalhada": [*_topo("Regras de Cobrança"), *hora],
                  "Tabela Progressiva-Regressiva": [*_topo("Regras de Cobrança"), *prog],
                  "Valor Fixo": [*_topo("Regras de Cobrança"), *fixo], "Por Evento": [*_topo("Regras de Cobrança"), *evento]})


TABELA = [("Sócio", Decimal("1000.00")), ("Senior 1", Decimal("500.00"))]


def pacote() -> list[tuple[str, bytes]]:
    """Nomes de arquivo sem sentido de propósito: o reconhecimento é pelo conteúdo."""
    return [("a.xlsx", faturas_xlsx()), ("b.xlsx", contratos_xlsx()), ("c.xlsx", casos_xlsx()), ("d.xlsx", despesas_xlsx()),
            ("e.xlsx", regras_xlsx()), ("leia-me.xlsx", _xlsx({"Notas": [["qualquer coisa"], ["sem cabeçalho conhecido"]]}))]


def novo_escritorio(slug: str) -> int:
    with SessionLocal() as db:
        t = db.scalar(select(Tenant).where(Tenant.slug == slug))
        if t is None:
            t = Tenant(slug=slug, nome=f"Escritório {slug}")
            db.add(t)
            db.flush()
            db.add(Identidade(tenant_id=t.id, nome_exibicao=f"Escritório {slug}"))
            db.add(Usuario(tenant_id=t.id, nome=f"Admin {slug}", email=f"admin@{slug}.test", perfil=Perfil.admin,
                           senha_hash=hash_senha(SENHA), acesso_sistema=True, preferencias={}))
            db.commit()
        return t.id


def rodar(tenant_id: int, arquivos=None, **op):
    with SessionLocal() as db:
        return importar.migrar(db, tenant_id, leitura.ler_arquivos(arquivos or pacote()), Opcoes(tabela_preco=TABELA, **op))


def contagens(tenant_id: int) -> dict:
    with SessionLocal() as db:
        return {m.__tablename__: db.scalar(select(func.count()).select_from(m).where(m.tenant_id == tenant_id))
                for m in (Tomador, Contrato, Caso, RegraCobranca, Fatura, Nfse, Despesa, MigReferencia, Usuario, Emissora, Timesheet,
                          Lancamento, TabelaPreco, Envolvimento)}


@pytest.fixture(scope="module", autouse=True)
def sem_internet():
    """A consulta do CNPJ na Receita não sai da máquina nos testes: devolve "nada encontrado"."""
    mp = pytest.MonkeyPatch()
    mp.setattr(importar, "consultar_receita", lambda _cnpj: None)
    yield
    mp.undo()


@pytest.fixture(scope="module")
def base(cliente):  # noqa: F811
    """Escritório vazio com uma conta de recebimento configurada, migrado uma vez (sem as opções)."""
    t = novo_escritorio("legado-a")
    with SessionLocal() as db:
        conta = ContaBancaria(tenant_id=t, nome="Conta de teste do legado")
        db.add(conta)
        db.flush()
        db.add(ConfigFinanceiro(tenant_id=t, conta_recebimento_id=conta.id, agendamento_destinatarios=[]))
        db.commit()
    antes = contagens(t)
    simulacao = rodar(t, dry_run=True)
    depois_da_simulacao = contagens(t)
    r = rodar(t)
    return {"t": t, "antes": antes, "simulacao": simulacao, "depois_da_simulacao": depois_da_simulacao, "r": r}


def _login(c, slug: str) -> dict:
    r = c.post("/api/auth/login", json={"email": f"admin@{slug}.test", "senha": SENHA})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


# ------------------------------------------------------------------------------------------------ leitura
def test_planilhas_sao_reconhecidas_pelo_conteudo():
    o = leitura.ler_arquivos(pacote())
    assert o.escritorio == ESCRITORIO
    assert {tipo for _, tipo, _ in o.arquivos} == {
        "faturas", "contratos", "casos", "despesas", "regras de cobrança: por hora", "regras de cobrança: valor fixo",
        "regras de cobrança: tabela progressiva / regressiva", "regras de cobrança: por evento"}
    assert [n for n, _ in o.nao_reconhecidos] == ["leia-me.xlsx › Notas"]
    assert len(o.faturas) == 8 and o.faturas[0]["valor"] == Decimal("3000.00") and o.faturas[0]["competencia"] == date(2024, 3, 1)
    assert o.faturas[0]["recebido"] == Decimal("4223.25") and o.faturas[-1]["nota"] is None
    assert len(o.despesas) == 7 and o.despesas[-1]["numero"] == 16 and o.despesas[-1]["parte"] == 2 and o.despesas[-1]["caso"] == 702
    assert o.despesas[0]["valor"] == Decimal("50.00") and o.despesas[0]["data"] == date(2024, 2, 5)
    prog = next(r for r in o.regras_hora if r["faixas"])
    assert [(f["de"], f["ate"], f["tabela"]) for f in prog["faixas"]] == [(0, 5, "Zerada"), (6, None, "Tabela Teste 2026")]
    assert len(o.regras_fixo) == 6 and len(o.regras_evento) == 1


def test_arquivos_do_mesmo_tipo_viram_um_so_sem_repetir_linha():
    cab_extra = ["", CLIENTE, DOC, CLIENTE, DOC, 501, "Projeto Um", 701, "Caso Um", "Imobiliario", "Por Hora Trabalhada", "NH", 9050, 8050,
                 "Emitida", "06/2026", d(2026, 6, 10), "123,00", "R$", "123,00", "", "0,00"]
    o = leitura.ler_arquivos([("um.xlsx", faturas_xlsx()), ("dois.xlsx", faturas_xlsx(extra=[cab_extra])), ("b.xlsx", contratos_xlsx()),
                              ("b2.xlsx", contratos_xlsx())])
    assert len(o.faturas) == 9 and len(o.contratos) == 3  # as 8 linhas repetidas entram uma vez; a nova entra
    assert any("idêntica" in a for a in o.avisos)


# ------------------------------------------------------------------------------------------------ simulação
def test_simulacao_nao_grava_nada(base):
    assert base["depois_da_simulacao"] == base["antes"]
    assert base["simulacao"].alteracoes > 0 and all(a.stem.endswith("_simulacao") for a in base["simulacao"].arquivos)
    assert all(a.exists() for a in base["simulacao"].arquivos)


# ------------------------------------------------------------------------------------------------ cadastros
def test_cliente_contratos_e_casos(base):
    t = base["t"]
    with SessionLocal() as db:
        cli = db.scalar(select(Tomador).where(Tomador.tenant_id == t, Tomador.cpf_cnpj == DOC))
        assert cli.nome == CLIENTE and cli.tipo == "PJ" and cli.cidade == "São Paulo" and cli.uf == "SP" and cli.pessoa_id
        assert cli.emails == ["financeiro@alfa-ficticia.test"] and "Incorporadoras" in cli.observacoes
        contratos = {c.numero: c for c in db.scalars(select(Contrato).where(Contrato.tenant_id == t))}
        assert set(contratos) == {501, 502, 503, 599}
        assert contratos[501].nome == "Projeto Um" and contratos[501].data_inicio == date(2022, 1, 1) and contratos[501].ativo
        assert contratos[599].nome == "Projeto Ausente" and "não constava" in contratos[599].observacao.lower()
        casos = {c.numero: c for c in db.scalars(select(Caso).where(Caso.tenant_id == t))}
        assert {701, 702, 704, 705, 706} <= set(casos) and 703 not in casos  # excluído sem fatura nem despesa fica de fora
        um = casos[701]
        assert um.titulo == "Caso Um" and um.status == StatusCaso.aberto and um.tipo_caso == "consultivo" and um.data_abertura == date(2022, 2, 1)
        nomes = {u.id: u.nome for u in db.scalars(select(Usuario).where(Usuario.tenant_id == t))}
        assert nomes[um.responsavel_id] == "Ana Teste" and {nomes[e.usuario_id] for e in um.equipe} == {"Bruno Teste", "Carla Teste"}
        assert db.scalar(select(func.count()).select_from(Envolvimento).where(Envolvimento.caso_id == um.id, Envolvimento.eh_cliente)) == 1
        dois = casos[702]
        assert dois.status == StatusCaso.encerrado and dois.data_encerramento == date(2025, 4, 23) and dois.motivo_encerramento_id
        assert dois.area.nome == "Área Nova de Teste"
        assert casos[704].status == StatusCaso.arquivado and "Excluído no sistema anterior" in casos[704].observacoes
        assert casos[705].titulo == "Caso Vivo" and casos[705].contrato_id == contratos[503].id
        morto = db.scalar(select(Caso).where(Caso.tenant_id == t, Caso.titulo == "Caso Morto"))
        assert morto.numero > 706 and morto.status == StatusCaso.arquivado and "nº 705" in morto.observacoes
        # pessoas internas: sem login, sem convite e sem cargo
        internos = [u for u in db.scalars(select(Usuario).where(Usuario.tenant_id == t)) if not u.acesso_sistema]
        assert {u.nome for u in internos} == {"Ana Teste", "Bruno Teste", "Carla Teste", "Davi Lançador"}
        assert all(not u.senha_hash and not u.convite_pendente and not u.cargo_id for u in internos)


def test_regras_de_cobranca_e_tabela_de_preco(base):
    t = base["t"]
    with SessionLocal() as db:
        tabela = db.scalar(select(TabelaPreco).where(TabelaPreco.tenant_id == t))
        assert tabela.nome == "Tabela Teste 2026" and sorted(i.valor_hora for i in tabela.itens) == [Decimal("500.00"), Decimal("1000.00")]
        contratos = {c.numero: c.id for c in db.scalars(select(Contrato).where(Contrato.tenant_id == t))}
        regras = list(db.scalars(select(RegraCobranca).where(RegraCobranca.tenant_id == t)))
        hora = next(r for r in regras if r.tipo == TipoRegra.hora and r.contrato_id == contratos[501])
        assert hora.ativo and hora.tabela_preco_id == tabela.id and hora.data_inicio == date(2022, 1, 1) and not hora.faixas
        assert "Teto de R$ 20.000,00" in hora.observacao
        prog = next(r for r in regras if r.tipo == TipoRegra.hora and r.contrato_id == contratos[503])
        assert prog.faixas_modo == "escalonada"
        assert [(f.de, f.ate, f.forma, f.valor, f.tabela_preco_id) for f in prog.faixas] == [
            (0, 5, FormaFaixa.hora, 0, None), (5, None, FormaFaixa.tabela, None, tabela.id)]
        fixas = {r.descricao: r for r in regras if r.tipo == TipoRegra.fixo}
        assert len([r for r in regras if r.tipo == TipoRegra.fixo]) == 6
        assert fixas["Parcela de teste A"].ativo and fixas["Parcela de teste A"].valor == 1000 and fixas["Parcela de teste A"].data_pagamento == date(2024, 3, 1)
        assert fixas["Parcela de teste C"].ativo and not fixas["Parcela de teste D"].ativo
        zero = next(r for r in regras if r.tipo == TipoRegra.fixo and r.valor == 0)
        assert not zero.ativo and "Valor zero" in zero.observacao
        # cada parcela faturada ficou ligada a UMA linha de fatura (as duas de 1.000,00 não casam com a mesma linha)
        for nome, nh in (("Parcela de teste A", 9001), ("Parcela de teste B", 9002)):
            item = db.scalar(select(FaturaItem).where(FaturaItem.regra_id == fixas[nome].id))
            assert item.chave_cobranca == fat_service.chave_parcela(fixas[nome].id, fixas[nome].data_pagamento)
            assert db.get(Fatura, item.fatura_id).numero == nh
        assert db.scalar(select(func.count()).select_from(FaturaItem).where(FaturaItem.regra_id == fixas["Parcela de teste F"].id)) == 0
    quadro = base["r"].numeros["quadro_fixas"]
    assert quadro == {("ativa", "faturada (quitada)"): 2, ("ativa", "sem fatura"): 1, ("ativa", "só em fatura cancelada"): 1,
                      ("ativa", "valor zero"): 1, ("inativa", "sem fatura"): 1}
    assert base["r"].numeros["regras_evento"][0] == 1  # cobrança por evento não existe no MayaJus: só no relatório
    assert any(x["tipo"] == "regra_evento" for x in base["r"].ressalvas)


# ------------------------------------------------------------------------------------------------ faturas e notas
def test_faturas_mantem_numero_situacao_datas_e_pagador(base):
    t = base["t"]
    with SessionLocal() as db:
        nh = {f.numero: f for f in db.scalars(select(Fatura).where(Fatura.tenant_id == t, Fatura.tipo == TipoFatura.honorarios))}
        assert set(nh) == {9001, 9002, 9003, 9004, 9005}  # a linha cancelada sem número não vira fatura
        f = nh[9001]
        assert f.valor == Decimal("4500.00") and f.status == StatusFatura.paga and f.pago_em == date(2024, 3, 25)
        assert f.data_emissao == date(2024, 3, 10) and f.ano == 2024 and f.data_vencimento == date(2024, 3, 25)
        assert f.contrato_id is None and f.origem == "faturamento" and f.tomador.cpf_cnpj == DOC  # nota de três contratos
        assert [(i.tipo, i.valor) for i in f.itens] == [("hora", 3000), ("fixo", 1000), ("hora", 500)]
        assert f.itens[0].caso.numero == 701 and f.itens[0].competencia == date(2024, 3, 1) and f.itens[1].caso_id is None
        assert f.nfse.numero == 8001 and f.nfse.valor == Decimal("4500.00") and f.nfse.valor_pago == Decimal("4223.25")  # retenção na fonte
        assert f.nfse.pago_em == date(2024, 3, 25) and not f.nfse.simulada and f.nfse.status == StatusNfse.emitida
        assert not f.nfse.pdf_path and not f.nfse.xml_path and f.nfse.rps.serie == "MIG" and f.nfse.rps.dados_json["migrada"]
        outra = nh[9002]
        assert outra.tomador.nome == OUTRA and outra.tomador.cpf_cnpj is None  # o CNPJ da coluna era o do cliente: não é reaproveitado
        assert outra.contrato_id and outra.nfse.tomador_id == outra.tomador_id
        assert nh[9003].status == StatusFatura.cancelada and nh[9003].nfse.status == StatusNfse.cancelada and nh[9003].nfse.numero == 8003
        assert nh[9004].status == StatusFatura.cancelada and nh[9004].nfse_id is None
        assert nh[9005].status == StatusFatura.aberta and nh[9005].pago_em is None and nh[9005].nfse.pago_em is None
        emissora = db.get(Emissora, f.emissora_id)
        assert emissora.razao_social == ESCRITORIO and emissora.cnpj == "" and emissora.prox_rps == 1  # provisória; RPS real intocado
        # a próxima NH do sistema sai depois da maior migrada, e nota simulada nova não reaproveita número migrado
        assert faturas.proximo_numero(db, emissora.id) == 9006
        assert db.scalar(select(func.max(Nfse.numero)).where(Nfse.emissora_id == emissora.id)) == 8005
    r = base["r"]
    assert r.totais_origem == {"quitada": Decimal("5500.00"), "cancelada": Decimal("1050.00"), "emitida": Decimal("800.00")}
    assert r.totais_base == {"paga": Decimal("5500.00"), "cancelada": Decimal("900.00"), "aberta": Decimal("800.00")}
    assert r.numeros["linhas_sem_numero"] == (1, Decimal("150.00")) and r.numeros["confere"]
    assert any(x["tipo"] == "pagador" and OUTRA in x["referencia"] for x in r.ressalvas)


def test_fatura_nova_do_sistema_sai_com_numero_maior_que_o_migrado(base):
    """Fatura a parcela fixa que ficou pendente: o número continua a sequência migrada."""
    t = base["t"]
    with SessionLocal() as db:
        pend = fat_service.pendencias(db, t, aba="honorarios", de=date(2029, 12, 1), ate=date(2030, 1, 31))
        contrato_id, itens = next(iter(pend[0].contratos.items()))
        assert [p.valor for p in itens] == [2500]
        criadas = fat_service.criar_faturas(db, t, db.get(Contrato, contrato_id), itens, TipoFatura.honorarios)
        assert criadas[0].numero == 9006
        db.rollback()


def test_despesas_e_notas_de_despesa(base):
    t = base["t"]
    with SessionLocal() as db:
        desp = list(db.scalars(select(Despesa).where(Despesa.tenant_id == t).order_by(Despesa.id)))
        assert len(desp) == 7 and sum(x.valor for x in desp) == Decimal("215.00") and all(x.reembolsavel for x in desp)
        assert desp[0].descricao.startswith("Cartório — Despesa de teste 11") and desp[0].data == date(2024, 2, 5)
        nd = {f.numero: f for f in db.scalars(select(Fatura).where(Fatura.tenant_id == t, Fatura.tipo == TipoFatura.despesas))}
        assert set(nd) == {301, 302} and nd[301].valor == Decimal("95.00") and nd[302].valor == Decimal("60.00")
        assert nd[301].data_emissao == date(2024, 2, 25) and nd[301].nfse_id is None  # ND nunca vira NFS-e
        assert nd[301].status == StatusFatura.aberta and "A CONFIRMAR" in nd[301].observacao  # sem a opção, nada é inventado
        assert len(nd[301].itens) == 4 and all(i.tipo == "despesa" for i in nd[301].itens)
        soltas = [x for x in desp if x.fatura_item_id is None]
        assert sorted(x.valor for x in soltas) == [20, 40]
        assert faturas.proximo_numero(db, nd[301].emissora_id, TipoFatura.despesas) == 303


def test_itens_a_faturar_depois_da_migracao(base):
    """Só o que o escritório ainda tem a cobrar: parcelas fixas ativas sem fatura e despesas sem nota."""
    r = base["r"]
    hon = [(p["tipo"], p["_valor"], p["data"]) for p in r.pendentes if p["aba"] == "honorarios"]
    assert sorted(hon) == [("fixo", Decimal("700.00"), "2024-05-01"), ("fixo", Decimal("2500.00"), "2030-01-01")]
    assert sorted(p["_valor"] for p in r.pendentes if p["aba"] == "despesas") == [20, 40]
    assert sum(1 for x in r.ressalvas if x["tipo"] == "parcela_a_cobrar") == 2


def test_segunda_rodada_nao_altera_nada(base):
    antes = contagens(base["t"])
    r = rodar(base["t"])
    assert r.alteracoes == 0, dict(r.criados)
    assert contagens(base["t"]) == antes
    assert r.totais_base == base["r"].totais_base


def test_sem_credito_bancario_por_padrao_e_um_por_fatura_quitada_com_a_opcao(base):
    t = base["t"]
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Lancamento).where(Lancamento.tenant_id == t)) == 0  # há conta configurada
    r = rodar(t, creditar_conta=True)
    assert r.criados["credito_bancario"] == 2 and r.alteracoes == 2
    with SessionLocal() as db:
        lancs = list(db.scalars(select(Lancamento).where(Lancamento.tenant_id == t).order_by(Lancamento.data)))
        assert [(x.data, x.valor, x.origem) for x in lancs] == [
            (date(2024, 3, 25), Decimal("4223.25"), "fatura"), (date(2024, 4, 20), Decimal("1000.00"), "fatura")]  # o recebido, não o faturado
        assert all(x.categoria_id for x in lancs)
    assert rodar(t, creditar_conta=True).alteracoes == 0


# ------------------------------------------------------------------------------------------------ rotas com nota migrada
def test_nota_migrada_sem_pdf_nao_quebra_as_rotas(base, cliente):  # noqa: F811
    h = _login(cliente, "legado-a")
    notas = cliente.get("/api/nfse/notas?por_pagina=50", headers=h)
    assert notas.status_code == 200, notas.text
    por_numero = {n["numero"]: n for n in notas.json()["itens"]}
    assert set(por_numero) == {8001, 8002, 8003, 8005} and por_numero[8001]["valor_pago"] == "4223.25"
    assert por_numero[8001]["link_prefeitura"] == ""
    nid = por_numero[8001]["id"]
    assert cliente.get(f"/api/nfse/notas/{nid}", headers=h).status_code == 200
    r = cliente.get(f"/api/nfse/notas/{nid}/pdf", headers=h)
    assert r.status_code == 404 and "sistema anterior" in r.json()["detail"]
    r = cliente.get(f"/api/nfse/notas/{nid}/xml", headers=h)
    assert r.status_code == 404 and "sistema anterior" in r.json()["detail"]
    r = cliente.post(f"/api/nfse/notas/{por_numero[8005]['id']}/cancelar", headers=h, json={"motivo": "teste de cancelamento"})
    assert r.status_code == 400 and "não foi emitida por aqui" in r.json()["detail"]
    assert cliente.get(f"/api/nfse/notas/{nid}/email/previa", headers=h).status_code == 200
    r = cliente.post(f"/api/nfse/notas/{por_numero[8005]['id']}/enviar-email", headers=h, json={"destinatarios": ["alguem@alfaficticia.com.br"]})
    assert r.status_code == 400 and "sistema anterior" in r.text
    assert cliente.post("/api/nfse/notas/zip", headers=h, json={"ids": [nid]}).status_code == 200
    assert cliente.post("/api/nfse/notas/exportar", headers=h, json={"ids": [nid]}).status_code == 200
    lista = cliente.get("/api/nfse/faturas?por_pagina=50", headers=h)
    assert lista.status_code == 200, lista.text
    fats = {(f["tipo"], f["numero"]): f for f in lista.json()["itens"]}
    assert fats[("honorarios", 9001)]["nfse_numero"] == 8001 and fats[("honorarios", 9001)]["nfse_link"] is None
    assert not fats[("honorarios", 9001)]["pode_emitir_nfse"] and not fats[("honorarios", 9004)]["pode_emitir_nfse"]
    for chave in (("honorarios", 9001), ("honorarios", 9003), ("despesas", 301)):
        pdf = cliente.get(f"/api/nfse/faturas/{fats[chave]['id']}/pdf", headers=h)  # a NH/ND é desenhada na hora
        assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    assert cliente.post("/api/nfse/faturas/zip", headers=h, json={"ids": [fats[("honorarios", 9001)]["id"]]}).status_code == 200
    assert cliente.get("/api/nfse/faturas/resumo", headers=h).status_code == 200
    lote_id = por_numero[8001]["lote_id"]
    assert cliente.get(f"/api/nfse/lotes/{lote_id}", headers=h).status_code == 200
    for aba in ("honorarios", "despesas"):
        r = cliente.get(f"/api/faturamento/itens-a-faturar?aba={aba}&de=2020-01-01&ate=2031-12-31", headers=h)
        assert r.status_code == 200, r.text
    assert cliente.get("/api/faturamento/casos", headers=h).status_code == 200
    assert cliente.get("/api/faturamento/contratos", headers=h).status_code == 200


# ------------------------------------------------------------------------------------------------ o que chega depois
def test_cnpj_do_pagador_e_planilha_de_nd_chegam_depois(base):
    t = base["t"]
    doc = _cnpj(70700002)
    nd = ["", CLIENTE, DOC, CLIENTE, DOC, 501, "Projeto Um", 701, "Caso Um", "Imobiliario", "", "ND", 301, "", "Quitada", "03/2024",
          d(2024, 3, 1), "95,00", "R$", "95,00", d(2024, 3, 15), "95,00"]
    arquivos = [("a.xlsx", faturas_xlsx(extra=[nd])), *pacote()[1:]]
    with SessionLocal() as db:
        r = importar.migrar(db, t, leitura.ler_arquivos(arquivos), Opcoes(tabela_preco=TABELA, pagadores={leitura.chave_nome(OUTRA): doc}))
    assert r.criados["pagador_cnpj_completado"] == 1 and r.criados["nd_atualizada_com_dados_reais"] == 1 and r.alteracoes == 2
    with SessionLocal() as db:
        assert db.scalar(select(Tomador).where(Tomador.tenant_id == t, Tomador.nome == OUTRA)).cpf_cnpj == doc
        f = db.scalar(select(Fatura).where(Fatura.tenant_id == t, Fatura.tipo == TipoFatura.despesas, Fatura.numero == 301))
        assert f.status == StatusFatura.paga and f.data_emissao == date(2024, 3, 1) and f.pago_em == date(2024, 3, 15)
        assert db.scalar(select(func.count()).select_from(Fatura).where(Fatura.tenant_id == t, Fatura.tipo == TipoFatura.honorarios)) == 5


def test_numero_em_uso_por_outro_registro_nao_e_sobrescrito(cliente):  # noqa: F811
    t = novo_escritorio("legado-b")
    with SessionLocal() as db:
        dono = Tomador(tenant_id=t, tipo="PJ", nome="Cliente Antigo da Base 7070", cpf_cnpj=_cnpj(70700009), emails=[])
        db.add(dono)
        db.flush()
        db.add(Contrato(tenant_id=t, numero=502, tomador_id=dono.id, nome="Contrato que já existia"))
        db.commit()
    r = rodar(t)
    with SessionLocal() as db:
        k = db.scalar(select(Contrato).where(Contrato.tenant_id == t, Contrato.numero == 502))
        assert k.nome == "Contrato que já existia" and k.tomador.nome == "Cliente Antigo da Base 7070"
        assert db.scalar(select(func.count()).select_from(RegraCobranca).where(RegraCobranca.contrato_id == k.id)) == 0
        assert db.scalar(select(Caso.id).where(Caso.tenant_id == t, Caso.numero == 702)) is None  # o caso do contrato recusado
    assert any(x["tipo"] == "contrato" and "já está em uso" in x["motivo"] for x in r.ressalvas)
    assert rodar(t).alteracoes == 0


# ------------------------------------------------------------------------------------------------ demonstração
def test_dados_ficticios_so_com_a_opcao_de_demonstracao(cliente):  # noqa: F811
    t = novo_escritorio("legado-demo")
    r = rodar(t, demonstracao=True, creditar_conta=True)
    with SessionLocal() as db:
        emissora = db.scalar(select(Emissora).where(Emissora.tenant_id == t))
        outra = db.scalar(select(Tomador).where(Tomador.tenant_id == t, Tomador.nome == OUTRA))
        assert cnpj_valido(emissora.cnpj) and emissora.cnpj.startswith("00000") and emissora.certificado_id is None
        assert outra.cpf_cnpj is None  # pagador sem CNPJ fica sem documento (inventado poderia ser de empresa real)
        nd = db.scalar(select(Fatura).where(Fatura.tenant_id == t, Fatura.tipo == TipoFatura.despesas, Fatura.numero == 301))
        assert nd.status == StatusFatura.paga and nd.pago_em == date(2024, 3, 26) and "demonstração" in nd.observacao
        # horas: só nas linhas por hora de fatura em vigor, ligadas ao item, que mantém o valor de origem
        horas = list(db.scalars(select(Timesheet).where(Timesheet.tenant_id == t)))
        assert horas and all(h.fatura_item_id and h.descricao.endswith("(demonstração)") for h in horas)
        itens = {i.id: i for i in db.scalars(select(FaturaItem).where(FaturaItem.id.in_({h.fatura_item_id for h in horas})))}
        assert {db.get(Fatura, i.fatura_id).numero for i in itens.values()} == {9001, 9005}  # nada para a cancelada 9004
        assert sorted(i.valor for i in itens.values()) == [500, 800, 3000]
        tres_mil = next(i for i in itens.values() if i.valor == 3000)
        do_item = [h for h in horas if h.fatura_item_id == tres_mil.id]
        taxa = {u.id: {"Ana Teste": 1000}.get(u.nome, 500) for u in db.scalars(select(Usuario).where(Usuario.tenant_id == t))}
        assert sum(Decimal(h.minutos) / 60 * taxa[h.profissional_id] for h in do_item) == 3000
        assert all(h.minutos % 15 == 0 and date(2024, 2, 1) <= h.data <= date(2024, 2, 29) and h.data.weekday() < 5 for h in do_item)
        conta = db.scalar(select(ContaBancaria).where(ContaBancaria.tenant_id == t))
        assert conta.nome == "Conta principal (demonstração)"
        assert db.scalar(select(func.sum(Lancamento.valor)).where(Lancamento.conta_id == conta.id)) == Decimal("5223.25")
    assert r.ficticios["cnpj"] == 1 and r.ficticios["nd_com_datas_estimadas"] == 2 and r.ficticios["horas_lancamentos"] == len(horas)
    assert not [p for p in r.pendentes if p["tipo"] == "hora"]  # hora fictícia nunca fica "a faturar"
    antes = contagens(t)
    segunda = rodar(t, demonstracao=True, creditar_conta=True)
    assert segunda.alteracoes == 0, dict(segunda.criados)
    assert contagens(t) == antes


def test_sem_a_opcao_nada_ficticio(base):
    t = base["t"]
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Timesheet).where(Timesheet.tenant_id == t)) == 0
        assert db.scalar(select(func.count()).select_from(Rps).join(Nfse, Nfse.rps_id == Rps.id).where(Nfse.tenant_id == t)) == 4
    assert not base["r"].ficticios


# ------------------------------------------------------------------------------------------------ Receita (CNPJ)
def test_dados_da_receita_completam_so_o_vazio_e_conferem_o_nome(cliente, monkeypatch):  # noqa: F811
    t = novo_escritorio("legado-receita")
    consultas = []

    def falsa(cnpj):
        consultas.append(cnpj)
        return {"razao_social": "CONSTRUTORA FICTICIA ALFA S.A.", "situacao": "ATIVA", "cep": "04552000",
                "logradouro": "Rua do Teste", "numero": "109", "complemento": "Andar 2", "bairro": "Vila Teste",
                "cidade": "Outra Cidade", "uf": "RJ", "telefone": "(11) 3000-0000", "email": "fiscal@alfa.test"}

    monkeypatch.setattr(importar, "consultar_receita", falsa)
    r = rodar(t)
    assert consultas == [DOC] and r.criados["cadastro_completado_pela_receita"] == 1
    with SessionLocal() as db:
        cli = db.scalar(select(Tomador).where(Tomador.tenant_id == t, Tomador.cpf_cnpj == DOC))
        assert (cli.cep, cli.logradouro, cli.numero, cli.bairro) == ("04552000", "Rua do Teste", "109", "Vila Teste")
        assert cli.cidade != "Outra Cidade" or not cli.cidade  # o que a origem trouxe fica
    # 2ª rodada: nada muda
    assert rodar(t).alteracoes == 0

    # razão social diferente: não completa e avisa
    t2 = novo_escritorio("legado-receita-b")
    monkeypatch.setattr(importar, "consultar_receita", lambda c: {"razao_social": "OUTRA EMPRESA QUALQUER LTDA", "cep": "01000000"})
    r = rodar(t2)
    assert r.criados["cadastro_completado_pela_receita"] == 0
    assert any(x["tipo"] == "receita" and "nome diferente" in x["motivo"] for x in r.ressalvas)

    # consulta fora do ar: segue a migração com ressalva
    t3 = novo_escritorio("legado-receita-c")

    def fora(_c):
        raise RuntimeError("serviço fora")

    monkeypatch.setattr(importar, "consultar_receita", fora)
    r = rodar(t3)
    assert r.criados["cliente"] >= 1 and any(x["tipo"] == "receita" for x in r.ressalvas)


def test_razao_social_ignora_acento_e_forma_da_sociedade():
    assert importar.razao_bate("Lavvi Empreendimentos Imobiliários S/A.", "LAVVI EMPREENDIMENTOS IMOBILIARIOS S.A.")
    assert importar.razao_bate("Cyrela Brazil Realty S/A. Empreendimentos e Participações",
                               "CYRELA BRAZIL REALTY S.A. EMPREENDIMENTOS E PARTICIPACOES")
    assert not importar.razao_bate("Cyrela Cravina Empreendimentos Imobiliarios Ltda",
                                   "CYRELA BRAZIL REALTY S.A. EMPREENDIMENTOS E PARTICIPACOES")
