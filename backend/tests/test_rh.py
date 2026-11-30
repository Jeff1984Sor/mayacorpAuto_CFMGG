"""RH núcleo: ficha do colaborador, remuneração → contas a pagar, recibos, e-mails, rotina, painel, Meu RH e permissões."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.models import Usuario
from app.modules.financas.models import ContaPagar
from app.modules.rh import rotina, service, textos
from app.modules.rh.models import AvisoComemoracao, RhItemPagamento
from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)
from tests.test_perfis import _usuario_com_perfil


def _categoria(c, h) -> int:
    cats = c.get("/api/financeiro/categorias", headers=h, params={"tipo": "despesa"}).json()
    return next(x["id"] for x in cats if x["nome"] == "Folha e encargos")


def _novo(c, h, email, **kw):
    r = c.post("/api/rh/colaboradores", headers=h, json={"nome": email.split("@")[0].replace(".", " ").title(), "email": email, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def _contas(uid: int) -> list[ContaPagar]:
    with SessionLocal() as db:
        return list(db.scalars(select(ContaPagar).where(ContaPagar.funcionario_id == uid).order_by(ContaPagar.data_vencimento)))


def test_textos():
    assert textos.valor_por_extenso(Decimal("1500")) == "mil e quinhentos reais"
    assert textos.valor_por_extenso(Decimal("3621.05")) == "três mil seiscentos e vinte e um reais e cinco centavos"
    assert textos.valor_por_extenso(Decimal("1")) == "um real"
    assert textos.brl(Decimal("1234.5")) == "1.234,50"
    ctx = {"nome": "Ana <b>", "valor": "10,00"}
    assert textos.renderizar("Olá {nome}, {{ valor }} {desconhecido}", ctx) == "Olá Ana <b>, 10,00 {desconhecido}"
    html = textos.renderizar_html("Oi {nome}\n{tabela_pagamentos}", ctx, "<table></table>")
    assert "Ana &lt;b&gt;" in html and "<table></table>" in html and "<br>" in html
    assert rotina.faz_hoje(date(2000, 2, 29), date(2027, 2, 28)) and not rotina.faz_hoje(date(2000, 2, 29), date(2028, 2, 28))


def test_ficha_lista_gestor_e_desligamento(cliente):  # noqa: F811
    h = _login(cliente)
    ana = _novo(cliente, h, "ana.rh@cfme.com.br", cpf="529.982.247-25", data_admissao="2023-03-01", departamento="Contencioso",
                tipo_contrato="clt", sexo="F", data_nascimento="1990-06-15", contatos=[{"nome": "Mãe", "parentesco": "Mãe", "telefone": "11 9999"}])
    assert not ana["acesso_sistema"] and ana["departamento"] == "Contencioso" and ana["cpf"] == "52998224725"
    assert ana["contatos"][0]["nome"] == "Mãe" and ana["ve_remuneracao"]
    # e-mail repetido: as mesmas regras de Configurações › Usuários
    r = cliente.post("/api/rh/colaboradores", headers=h, json={"nome": "Outra", "email": "ana.rh@cfme.com.br"})
    assert r.status_code == 409
    r = cliente.post("/api/rh/colaboradores", headers=h, json={"nome": "Inválida", "email": "x@cfme.com.br", "tipo_contrato": "xpto"})
    assert r.status_code == 422

    beto = _novo(cliente, h, "beto.rh@cfme.com.br", gestor_id=ana["id"], departamento="Contencioso")
    assert beto["gestor_nome"] == ana["nome"]
    # volta no organograma é recusada
    r = cliente.patch(f"/api/rh/colaboradores/{ana['id']}", headers=h, json={"gestor_id": beto["id"]})
    assert r.status_code == 400 and "volta" in r.json()["detail"]
    lido = cliente.get(f"/api/rh/colaboradores/{ana['id']}", headers=h).json()
    assert [e["id"] for e in lido["equipe"]] == [beto["id"]]

    org = cliente.get("/api/rh/organograma", headers=h).json()
    raiz = next(n for n in org["raizes"] if n["id"] == ana["id"])
    assert [f["id"] for f in raiz["filhos"]] == [beto["id"]]

    lista = cliente.get("/api/rh/colaboradores", headers=h, params={"departamento": "Contencioso"}).json()
    assert {x["id"] for x in lista} == {ana["id"], beto["id"]}
    # outros testes usam o mesmo CPF de exemplo: basta a Ana estar no resultado da busca pelo CPF
    assert ana["id"] in [x["id"] for x in cliente.get("/api/rh/colaboradores", headers=h, params={"q": "52998"}).json()]
    assert "Contencioso" in cliente.get("/api/rh/opcoes", headers=h).json()["departamentos"]

    r = cliente.post(f"/api/rh/colaboradores/{beto['id']}/desligar", headers=h, json={"data_demissao": "2026-10-31"})
    assert r.status_code == 200 and not r.json()["ativo"] and r.json()["data_demissao"] == "2026-10-31"
    assert beto["id"] not in [x["id"] for x in cliente.get("/api/rh/colaboradores", headers=h).json()]
    assert beto["id"] in [x["id"] for x in cliente.get("/api/rh/colaboradores", headers=h, params={"situacao": "desligados"}).json()]
    r = cliente.post(f"/api/rh/colaboradores/{beto['id']}/reativar", headers=h)
    assert r.json()["ativo"] and r.json()["data_demissao"] is None


def test_remuneracao_gera_e_ajusta_contas(cliente):  # noqa: F811
    h = _login(cliente)
    cat = _categoria(cliente, h)
    caio = _novo(cliente, h, "caio.rh@cfme.com.br")
    r = cliente.post(f"/api/rh/colaboradores/{caio['id']}/pagamentos", headers=h, json={
        "descricao": "Salário", "data_vencimento": "2026-01-05", "recorrencia": "mensal", "indeterminada": False, "repeticoes": 6,
        "rateio": [{"categoria_id": cat, "valor": "3000.00"}, {"categoria_id": cat, "valor": "500.00"}]})
    assert r.status_code == 201, r.text
    item = r.json()
    assert Decimal(item["valor"]) == Decimal("3500.00") and item["contas_abertas"] == 6
    contas = _contas(caio["id"])
    assert len(contas) == 6 and all(c.valor == Decimal("3500.00") and c.funcionario_id == caio["id"] for c in contas)
    assert [c.data_vencimento.month for c in contas] == [1, 2, 3, 4, 5, 6]

    rem = cliente.get(f"/api/rh/colaboradores/{caio['id']}/pagamentos", headers=h).json()
    assert Decimal(rem["custo_mensal"]) == Decimal("3500.00") and Decimal(rem["salario_atual"]) == Decimal("3500.00")

    # paga janeiro e fevereiro; ao editar, só as em aberto mudam e a série continua em março (sem repetir mês)
    with SessionLocal() as db:
        for c in db.scalars(select(ContaPagar).where(ContaPagar.funcionario_id == caio["id"]).order_by(ContaPagar.data_vencimento).limit(2)):
            c.data_pagamento, c.valor_pago = c.data_vencimento, c.valor
        db.commit()
    r = cliente.put(f"/api/rh/pagamentos/{item['id']}", headers=h, json={
        "descricao": "Salário", "data_vencimento": "2026-01-05", "recorrencia": "mensal", "indeterminada": False, "repeticoes": 6,
        "rateio": [{"categoria_id": cat, "valor": "4000.00"}]})
    assert r.status_code == 200, r.text
    contas = _contas(caio["id"])
    assert len(contas) == 6
    assert [c.valor for c in contas] == [Decimal("3500.00")] * 2 + [Decimal("4000.00")] * 4
    assert [c.data_vencimento.month for c in contas] == [1, 2, 3, 4, 5, 6]
    assert [c.parcela for c in contas[2:]] == [3, 4, 5, 6]

    realizados = cliente.get(f"/api/rh/colaboradores/{caio['id']}/pagamentos/realizados", headers=h).json()
    assert realizados["ano"] == 2026 and Decimal(realizados["total"]) == Decimal("7000.00")

    # anual conta 1/12 no custo; único não entra
    cliente.post(f"/api/rh/colaboradores/{caio['id']}/pagamentos", headers=h, json={
        "descricao": "Bônus anual", "data_vencimento": "2026-12-20", "recorrencia": "anual", "indeterminada": True,
        "rateio": [{"categoria_id": cat, "valor": "1200.00"}]})
    cliente.post(f"/api/rh/colaboradores/{caio['id']}/pagamentos", headers=h, json={
        "descricao": "Ajuda de custo", "data_vencimento": "2026-03-10", "recorrencia": "unica",
        "rateio": [{"categoria_id": cat, "valor": "300.00"}]})
    rem = cliente.get(f"/api/rh/colaboradores/{caio['id']}/pagamentos", headers=h).json()
    assert Decimal(rem["custo_mensal"]) == Decimal("4100.00")

    # verbas de março: salário (em linhas do rateio? não: uma linha só) + ajuda de custo
    with SessionLocal() as db:
        verbas, total = service.verbas_do_mes(db, caio["id"], date(2026, 3, 1))
    assert total == Decimal("4300.00") and [n for n, _ in verbas] == ["Salário", "Ajuda de custo"]

    # excluir o item: as em aberto saem, as pagas ficam
    r = cliente.delete(f"/api/rh/pagamentos/{item['id']}", headers=h)
    assert r.status_code == 200
    salario = [c for c in _contas(caio["id"]) if c.descricao.startswith("Salário")]
    assert len(salario) == 2 and all(c.data_pagamento for c in salario)


def test_desligar_encerra_pagamentos(cliente):  # noqa: F811
    h = _login(cliente)
    cat = _categoria(cliente, h)
    dani = _novo(cliente, h, "dani.rh@cfme.com.br")
    cliente.post(f"/api/rh/colaboradores/{dani['id']}/pagamentos", headers=h, json={
        "descricao": "Salário", "data_vencimento": "2026-01-05", "recorrencia": "mensal", "indeterminada": False, "repeticoes": 12,
        "rateio": [{"categoria_id": cat, "valor": "2000.00"}]})
    cliente.post(f"/api/rh/colaboradores/{dani['id']}/desligar", headers=h, json={"data_demissao": "2026-04-30"})
    assert [c.data_vencimento.month for c in _contas(dani["id"])] == [1, 2, 3, 4]
    with SessionLocal() as db:
        assert not db.scalar(select(RhItemPagamento).where(RhItemPagamento.usuario_id == dani["id"])).ativo


def test_recibo_email_e_meu_rh(cliente):  # noqa: F811
    h = _login(cliente)
    cat = _categoria(cliente, h)
    eva = _novo(cliente, h, "eva.rh@cfme.com.br", sexo="F", cpf="11144477735")
    cliente.post(f"/api/rh/colaboradores/{eva['id']}/pagamentos", headers=h, json={
        "descricao": "Salário", "data_vencimento": "2026-05-05", "recorrencia": "mensal",
        "rateio": [{"categoria_id": cat, "valor": "2500.00"}]})

    r = cliente.post(f"/api/rh/colaboradores/{eva['id']}/recibos/gerar", headers=h, json={"competencia": "2026-05-01"})
    assert r.status_code == 201, r.text
    rec = r.json()
    assert rec["tem_pdf"] and Decimal(rec["valor"]) == Decimal("2500.00")
    pdf = cliente.get(f"/api/rh/recibos/{rec['id']}", headers=h)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    # gerar de novo não duplica (um recibo por competência)
    cliente.post(f"/api/rh/colaboradores/{eva['id']}/recibos/gerar", headers=h, json={"competencia": "2026-05-20"})
    assert len(cliente.get(f"/api/rh/colaboradores/{eva['id']}/recibos", headers=h).json()) == 1
    # sobe o assinado e marca como entregue
    r = cliente.post(f"/api/rh/colaboradores/{eva['id']}/recibos/arquivo", headers=h, data={"competencia": "2026-05-01"},
                     files={"arquivo": ("assinado.pdf", b"%PDF-1.4 assinado", "application/pdf")})
    assert r.status_code == 201 and r.json()["tem_assinado"] and r.json()["id"] == rec["id"]
    assert cliente.get(f"/api/rh/recibos/{rec['id']}", headers=h).content == b"%PDF-1.4 assinado"
    assert cliente.post(f"/api/rh/recibos/{rec['id']}/enviado", headers=h, json={"enviado": True}).json()["enviado"]

    # e-mail: prévia com os marcadores trocados e envio no histórico
    r = cliente.post(f"/api/rh/colaboradores/{eva['id']}/emails/previa", headers=h, json={"competencia": "2026-05-01"})
    assert r.status_code == 200, r.text
    prev = r.json()
    assert prev["assunto"] == "Pagamento de maio de 2026" and "Cara Eva" in prev["texto"] and "2.500,00" in prev["html"]
    cliente.put("/api/rh/agendamento-email", headers=h, json={"ativo": False, "dia": 5, "hora": 9, "copia": ["financeiro@cfme.com.br"]})
    r = cliente.post(f"/api/rh/colaboradores/{eva['id']}/emails", headers=h, json={
        "assunto": "Pagamento {mes_ano}", "corpo": "Olá {primeiro_nome}: R$ {valor}", "competencia": "2026-05-01", "anexar_recibo": True})
    assert r.status_code == 201, r.text
    env = r.json()
    assert env["sucesso"] and env["assunto"] == "Pagamento 05/2026" and env["corpo"] == "Olá Eva: R$ 2.500,00"
    assert env["copia"] == ["financeiro@cfme.com.br"]
    assert len(cliente.get(f"/api/rh/colaboradores/{eva['id']}/emails", headers=h).json()) == 1

    # documentos com pasta
    pasta = cliente.post(f"/api/rh/colaboradores/{eva['id']}/pastas", headers=h, json={"nome": "Admissão"}).json()
    r = cliente.post(f"/api/rh/colaboradores/{eva['id']}/documentos", headers=h, data={"pasta_id": str(pasta["id"]), "tipo": "RG"},
                     files=[("arquivos", ("rg.pdf", b"%PDF-1.4 rg", "application/pdf"))])
    assert r.status_code == 201, r.text
    doc = r.json()[0]
    assert cliente.post(f"/api/rh/colaboradores/{eva['id']}/documentos", headers=h,
                        files=[("arquivos", ("x.exe", b"MZ", "application/octet-stream"))]).status_code == 400
    docs = cliente.get(f"/api/rh/colaboradores/{eva['id']}/documentos", headers=h).json()
    assert docs["pastas"][0]["qtd"] == 1 and docs["documentos"][0]["tipo"] == "RG"

    # Meu RH: a Eva ganha acesso e vê só o que é dela
    perfil = cliente.post("/api/config/perfis", headers=h, json={"nome": "Sem RH", "permissoes": ["tarefas.ver"]}).json()
    r = cliente.patch(f"/api/config/usuarios/{eva['id']}", headers=h, json={"acesso_sistema": True, "perfil_acesso_id": perfil["id"]})
    assert r.status_code == 200, r.text
    cliente.post(f"/api/config/usuarios/{eva['id']}/definir-senha", headers=h, json={"senha": "Senha@Forte2026"})
    he = {"Authorization": "Bearer " + cliente.post("/api/auth/login", json={"email": "eva.rh@cfme.com.br", "senha": "Senha@Forte2026"}).json()["access_token"]}
    eu = cliente.get("/api/rh/eu", headers=he).json()
    assert eu["id"] == eva["id"] and eu["salario_atual"] is None and not eu["ve_remuneracao"]
    r = cliente.put("/api/rh/eu/emergencia", headers=he, json={"contatos": [{"nome": "Irmão", "telefone": "11 1234"}], "alergias": "Dipirona",
                                                                 "reside_sozinho": "sim"})
    assert r.status_code == 200 and r.json()["alergias"] == "Dipirona" and r.json()["contatos"][0]["nome"] == "Irmão"
    meus = cliente.get("/api/rh/eu/recibos", headers=he).json()
    assert [x["id"] for x in meus] == [rec["id"]]
    assert cliente.get(f"/api/rh/eu/recibos/{rec['id']}", headers=he).status_code == 200
    assert cliente.get(f"/api/rh/eu/documentos/{doc['id']}", headers=he).status_code == 200
    assert len(cliente.get("/api/rh/eu/documentos", headers=he).json()["documentos"]) == 1
    # sem permissão de RH: a ficha dos outros e os recibos pelo caminho do RH são bloqueados
    assert cliente.get("/api/rh/colaboradores", headers=he).status_code == 403
    assert cliente.get(f"/api/rh/recibos/{rec['id']}", headers=he).status_code == 403
    assert cliente.get("/api/rh/painel", headers=he).status_code == 403
    # o RH não troca o e-mail (login) de quem acessa o sistema; só o administrador
    rh_perfil = cliente.post("/api/config/perfis", headers=h, json={"nome": "RH teste", "permissoes": ["rh_colaboradores.editar"]}).json()
    _, hr, _ = _usuario_com_perfil(cliente, h, "rh.teste@cfme.com.br", rh_perfil["id"])
    r = cliente.patch(f"/api/rh/colaboradores/{eva['id']}", headers=hr, json={"email": "eva.outra@cfme.com.br"})
    assert r.status_code == 403
    ficha = cliente.get(f"/api/rh/colaboradores/{eva['id']}", headers=hr).json()
    assert ficha["salario_atual"] is None and not ficha["ve_remuneracao"]  # sem rh_remuneracao.ver
    assert cliente.get(f"/api/rh/colaboradores/{eva['id']}/pagamentos", headers=hr).status_code == 403
    assert cliente.patch(f"/api/rh/colaboradores/{eva['id']}", headers=hr, json={"salario": "9999"}).status_code == 403
    assert cliente.patch(f"/api/rh/colaboradores/{eva['id']}", headers=hr, json={"jornada": "44h"}).status_code == 200


def test_rotina_avisos_e_agendamento(cliente):  # noqa: F811
    h = _login(cliente)
    cat = _categoria(cliente, h)
    fabi = _novo(cliente, h, "fabi.rh@cfme.com.br", data_nascimento="1992-11-30", data_admissao="2020-11-30")
    cliente.post(f"/api/rh/colaboradores/{fabi['id']}/pagamentos", headers=h, json={
        "descricao": "Salário", "data_vencimento": "2026-10-05", "recorrencia": "mensal",
        "rateio": [{"categoria_id": cat, "valor": "1000.00"}]})
    cfg = cliente.put("/api/rh/configuracoes", headers=h, json={"aviso_aniversario": True, "aviso_tempo_casa": True,
                                                               "departamentos": ["RH", "Contencioso", "RH"], "cidade_documentos": "São Paulo"})
    assert cfg.json()["departamentos"] == ["Contencioso", "RH"]
    modelo = cliente.post("/api/rh/modelos-email", headers=h, json={"nome": "Extrato auto", "assunto": "Extrato {mes_ano}",
                                                                     "corpo": "{tabela_pagamentos}"}).json()
    cliente.put("/api/rh/agendamento-email", headers=h, json={"ativo": True, "dia": 5, "hora": 9, "modelo_id": modelo["id"], "copia": []})

    with SessionLocal() as db:
        tenant = db.get(Usuario, fabi["id"]).tenant_id
        # dia 4: ainda não é dia do e-mail; comemoração da Fabi é em 30/11
        r = rotina.rotina_diaria(db, tenant, datetime(2026, 11, 4, 10))
        assert r["email_pagamento"]["situacao"] == "fora do dia" and r["comemoracoes"] == 0
        r = rotina.rotina_diaria(db, tenant, datetime(2026, 11, 5, 10))
        assert r["email_pagamento"]["situacao"] == "enviado" and r["email_pagamento"]["competencia"] == "2026-10-01"
        assert r["email_pagamento"]["enviados"] >= 1
        assert rotina.rotina_diaria(db, tenant, datetime(2026, 11, 6, 10))["email_pagamento"]["situacao"] == "já enviado"
        r = rotina.rotina_diaria(db, tenant, datetime(2026, 11, 30, 8))
        assert r["comemoracoes"] >= 2  # aniversário e 6 anos de casa da Fabi
        assert rotina.rotina_diaria(db, tenant, datetime(2026, 11, 30, 9))["comemoracoes"] == 0  # nunca repete
        avisos = db.scalars(select(AvisoComemoracao).where(AvisoComemoracao.usuario_id == fabi["id"])).all()
        assert sorted(a.tipo for a in avisos) == ["casa", "nascimento"]

    hist = cliente.get(f"/api/rh/colaboradores/{fabi['id']}/emails", headers=h).json()
    assert hist and hist[0]["automatico"] and hist[0]["assunto"] == "Extrato 10/2026"


def test_painel_e_relatorio(cliente):  # noqa: F811
    h = _login(cliente)
    p = cliente.get("/api/rh/painel", headers=h)
    assert p.status_code == 200, p.text
    d = p.json()
    assert d["ativos"] >= 1 and len(d["serie"]) == 12 and {"turnover_12m", "por_cargo", "por_contrato", "por_departamento",
                                                          "custo_mensal", "antiguidade", "aniversariantes"} <= set(d)
    cat = cliente.get("/api/relatorios/catalogo", headers=h).json()
    fonte = next(f for f in cat["fontes"] if f["id"] == "colaboradores")
    assert {"nome", "departamento", "salario", "custo_mensal"} <= {c["id"] for c in fonte["colunas"]}
    # quem vê colaboradores mas não a remuneração não recebe as colunas de dinheiro
    perfil = cliente.post("/api/config/perfis", headers=h, json={"nome": "RH só ficha", "permissoes": ["rh_colaboradores.ver"]}).json()
    _, hr, _ = _usuario_com_perfil(cliente, h, "rh.ficha@cfme.com.br", perfil["id"])
    fonte = next(f for f in cliente.get("/api/relatorios/catalogo", headers=hr).json()["fontes"] if f["id"] == "colaboradores")
    assert "salario" not in {c["id"] for c in fonte["colunas"]}
