"""Comercial (CRM): o prospect é o cadastro do cliente com a marca ligada e NÃO aparece como cliente em lugar nenhum
até ser convertido; funil, oportunidades, atividades, propostas, indicadores por período e permissões."""

from datetime import date

from sqlalchemy import select

from app.modules.crm import service
from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)
from tests.test_boletos_api import _cnpj
from tests.test_perfis import _usuario_com_perfil

N = 7300  # raiz dos CNPJs destes testes (o banco é o mesmo da suíte)


def _prospect(c, h, nome, n, **kw):
    r = c.post("/api/crm/prospects", headers=h, json={
        "tipo": "PJ", "nome": nome, "cpf_cnpj": _cnpj(N + n), "cidade": "São Paulo", "uf": "SP", "emails": ["contato@prospect.com.br"],
        "prospect_origem": "indicacao", **kw})
    assert r.status_code == 201, r.text
    return r.json()


def _db():
    from app.core.db import SessionLocal

    return SessionLocal()


def test_regras_puras_periodo_e_funil():
    h = date(2026, 5, 20)
    assert service.periodo("mes", None, None, h) == (date(2026, 5, 1), date(2026, 5, 31))
    assert service.periodo("mes_anterior", None, None, h) == (date(2026, 4, 1), date(2026, 4, 30))
    assert service.periodo("trimestre", None, None, h) == (date(2026, 4, 1), date(2026, 6, 30))
    assert service.periodo("semestre", None, None, h) == (date(2026, 1, 1), date(2026, 6, 30))
    assert service.periodo("ano", None, None, h) == (date(2026, 1, 1), date(2026, 12, 31))
    assert service.periodo("12m", None, None, h) == (date(2025, 6, 1), date(2026, 5, 31))
    assert service.anterior(date(2026, 4, 1), date(2026, 6, 30)) == (date(2026, 1, 1), date(2026, 3, 31))
    assert service.anterior(date(2026, 5, 1), date(2026, 5, 31)) == (date(2026, 4, 1), date(2026, 4, 30))
    assert service.anterior(date(2026, 5, 10), date(2026, 5, 19)) == (date(2026, 4, 30), date(2026, 5, 9))
    try:
        service.periodo("personalizado", date(2026, 5, 2), date(2026, 5, 1))
        raise AssertionError("fim antes do início")
    except service.RegraCrm:
        pass
    for ruim in ([{"nome": "Só uma", "probabilidade": 10}],
                 [{"nome": "A", "probabilidade": 10}, {"nome": "a", "probabilidade": 20}],
                 [{"nome": "A", "probabilidade": 10}, {"nome": "Ganha", "probabilidade": 100}],
                 [{"nome": "A", "probabilidade": 10}, {"nome": "B", "probabilidade": 120}]):
        try:
            service.validar_funil(ruim)
            raise AssertionError(ruim)
        except service.RegraCrm:
            pass


def test_prospect_isolado_ate_converter(cliente):  # noqa: F811
    """O mais importante: o prospect não aparece como cliente em nenhuma lista, escolha ou faturamento."""
    c, h = cliente, _login(cliente)
    p = _prospect(c, h, "PROSPECT ISOLADO LTDA", 1)
    pid, doc = p["id"], p["cpf_cnpj"]

    # listas e escolhas de cliente
    assert all(x["id"] != pid for x in c.get("/api/nfse/tomadores?por_pagina=200&q=ISOLADO", headers=h).json()["itens"])
    assert all(x["id"] != pid for x in c.get(f"/api/nfse/tomadores?por_pagina=200&q={doc}", headers=h).json()["itens"])
    assert c.get(f"/api/nfse/tomadores/{pid}", headers=h).status_code == 404
    assert c.put(f"/api/nfse/tomadores/{pid}", headers=h, json={"tipo": "PJ", "nome": "Outro nome", "emails": []}).status_code == 404
    assert c.get(f"/api/nfse/tomadores/{pid}/notas", headers=h).status_code == 404
    import io

    from openpyxl import load_workbook

    xl = load_workbook(io.BytesIO(c.get("/api/nfse/tomadores/exportar", headers=h).content)).active
    assert all(r[1] != "PROSPECT ISOLADO LTDA" for r in xl.iter_rows(values_only=True))
    assert all(x["id"] != pid for x in c.get("/api/config/usuarios/comissoes/alvos?alcance=cliente&q=ISOLADO", headers=h).json())
    # a Pessoa do prospect existe (cadastro único), mas não é "cliente"
    pes = c.get(f"/api/pessoas?q={doc}", headers=h).json()
    lista = pes["itens"] if isinstance(pes, dict) else pes
    assert lista and all(not x.get("eh_cliente") and not x.get("cliente_id") for x in lista)
    clientes_pes = c.get("/api/pessoas?eh_cliente=true&q=ISOLADO", headers=h).json()
    assert not (clientes_pes["itens"] if isinstance(clientes_pes, dict) else clientes_pes)

    # faturamento recusado: contrato, contrato único e pagador
    r = c.post("/api/faturamento/contratos", headers=h, json={"tomador_id": pid, "nome": "Não pode"})
    assert r.status_code == 409 and "Converta o prospect em cliente antes" in r.json()["detail"], r.text
    assert c.post(f"/api/faturamento/clientes/{pid}/contrato", headers=h).status_code == 409

    # cadastrar cliente com o CNPJ do prospect: acha o prospect e manda converter (nunca duplica)
    achado = c.get(f"/api/nfse/tomadores/prospect-do-documento?doc={doc}", headers=h).json()
    assert achado == {"id": pid, "nome": "PROSPECT ISOLADO LTDA"}
    r = c.post("/api/nfse/tomadores", headers=h, json={"tipo": "PJ", "nome": "Duplicado", "cpf_cnpj": doc, "emails": []})
    assert r.status_code == 409 and "prospect" in r.json()["detail"]
    # e criar prospect com documento de prospect/cliente também não duplica
    assert c.post("/api/crm/prospects", headers=h, json={"tipo": "PJ", "nome": "Outro", "cpf_cnpj": doc, "emails": []}).status_code == 409

    # na lista do comercial ele está
    assert any(x["id"] == pid for x in c.get("/api/crm/prospects?q=ISOLADO", headers=h).json())

    # converter: passa a aparecer em tudo de cliente, com data e quem converteu
    r = c.post(f"/api/crm/prospects/{pid}/converter", headers=h, json={})
    assert r.status_code == 200, r.text
    assert r.json()["eh_prospect"] is False and r.json()["convertido_em"] == date.today().isoformat()
    assert r.json()["convertido_por_nome"]
    assert any(x["id"] == pid for x in c.get("/api/nfse/tomadores?por_pagina=200&q=ISOLADO", headers=h).json()["itens"])
    assert c.get(f"/api/nfse/tomadores/{pid}", headers=h).status_code == 200
    assert c.post(f"/api/crm/prospects/{pid}/converter", headers=h, json={}).status_code == 400  # já é cliente
    assert c.post("/api/faturamento/contratos", headers=h, json={"tomador_id": pid, "nome": "Agora pode"}).status_code == 201
    pes = c.get("/api/pessoas?eh_cliente=true&q=ISOLADO", headers=h).json()
    assert any(x.get("cliente_id") == pid for x in (pes["itens"] if isinstance(pes, dict) else pes))
    # não está mais entre os prospects, mas está entre os convertidos (e cliente com contrato não volta a prospect)
    assert all(x["id"] != pid for x in c.get("/api/crm/prospects?q=ISOLADO", headers=h).json())
    assert any(x["id"] == pid for x in c.get("/api/crm/prospects?situacao=convertidos&q=ISOLADO", headers=h).json())
    r = c.post(f"/api/crm/prospects/{pid}/voltar-a-prospect", headers=h)
    assert r.status_code == 400 and "contrato" in r.json()["detail"]
    with _db() as db:
        from app.core.models import Auditoria

        assert db.scalar(select(Auditoria.id).where(Auditoria.acao == "crm.prospect.converter", Auditoria.entidade_id == str(pid))
                         ) or db.scalar(select(Auditoria.id).where(Auditoria.acao == "crm.prospect.converter"))


def test_guarda_do_flush_recusa_fatura_de_prospect(cliente):  # noqa: F811
    """Qualquer caminho (importação, robô, MCP) que grave contrato/fatura para prospect é recusado no flush."""
    import pytest

    from app.modules.faturamento.models import Contrato
    from app.modules.rpa_nfse.models import ProspectNaoFatura, Tomador

    c, h = cliente, _login(cliente)
    p = _prospect(c, h, "PROSPECT GUARDA LTDA", 2)
    with _db() as db:
        t = db.get(Tomador, p["id"])
        db.add(Contrato(tenant_id=t.tenant_id, numero=999001, tomador_id=t.id, nome="Por trás"))
        with pytest.raises(ProspectNaoFatura):
            db.flush()
        db.rollback()


def test_funil_oportunidades_ganhar_perder_e_caso(cliente):  # noqa: F811
    c, h = cliente, _login(cliente)
    cfg = c.get("/api/crm/config", headers=h).json()
    etapas = [e for e in cfg["etapas"] if e["ativo"]]
    assert [e["probabilidade"] for e in etapas][:4] == [10, 30, 60, 80]
    assert "Preço" in [m["nome"] for m in cfg["motivos"]]
    p = _prospect(c, h, "PROSPECT FUNIL LTDA", 3)

    r = c.post("/api/crm/oportunidades", headers=h, json={
        "tomador_id": p["id"], "titulo": "Consultoria tributária", "valor_estimado": "10000.00",
        "proxima_acao": "Ligar para o diretor", "proxima_acao_data": date.today().isoformat()})
    assert r.status_code == 201, r.text
    o = r.json()
    assert o["etapa_id"] == etapas[0]["id"] and o["probabilidade"] == 10 and o["ponderado"] == "1000.00"
    assert o["origem"] == "indicacao" and o["tarefa_id"]  # a próxima ação virou Tarefa do responsável
    tarefa = c.get(f"/api/faturamento/tarefas/{o['tarefa_id']}", headers=h)
    if tarefa.status_code == 200:
        assert "Ligar para o diretor" in tarefa.json()["titulo"]

    # mover pelo funil: probabilidade da etapa
    r = c.post(f"/api/crm/oportunidades/{o['id']}/mover", headers=h, json={"etapa_id": etapas[2]["id"]})
    assert r.json()["probabilidade"] == 60 and r.json()["ponderado"] == "6000.00"
    # prospect no kanban: a coluna é a etapa da oportunidade aberta mais avançada
    lin = next(x for x in c.get("/api/crm/prospects?q=FUNIL", headers=h).json() if x["id"] == p["id"])
    assert lin["estagio"] == f"etapa:{etapas[2]['id']}" and lin["valor_aberto"] == "10000.00"

    # perder exige motivo; nada é excluído
    assert c.post(f"/api/crm/oportunidades/{o['id']}/perder", headers=h, json={}).status_code == 400
    assert c.delete(f"/api/crm/oportunidades/{o['id']}", headers=h).status_code == 405
    motivo = cfg["motivos"][0]["id"]
    r = c.post(f"/api/crm/oportunidades/{o['id']}/perder", headers=h, json={"motivo_id": motivo, "observacao": "caro"})
    assert r.json()["situacao"] == "perdida" and r.json()["motivo_perda_nome"] == cfg["motivos"][0]["nome"]
    lin = next(x for x in c.get("/api/crm/prospects?q=FUNIL", headers=h).json() if x["id"] == p["id"])
    assert lin["estagio"] == "perdido"
    assert c.post(f"/api/crm/oportunidades/{o['id']}/mover", headers=h, json={"etapa_id": etapas[1]["id"]}).status_code == 400
    r = c.post(f"/api/crm/oportunidades/{o['id']}/reabrir", headers=h)
    assert r.json()["situacao"] == "aberta" and r.json()["motivo_perda_id"] is None

    # caso não abre para prospect; ganhar com conversão abre caminho para o caso
    r = c.post(f"/api/crm/oportunidades/{o['id']}/ganhar", headers=h, json={"valor_fechado": "12000.00", "converter": True})
    assert r.status_code == 200 and r.json()["situacao"] == "ganha" and r.json()["valor_fechado"] == "12000.00"
    assert r.json()["eh_prospect"] is False
    assert c.post(f"/api/crm/oportunidades/{o['id']}/ganhar", headers=h, json={}).status_code == 400  # já encerrada
    r = c.post(f"/api/crm/oportunidades/{o['id']}/criar-caso", headers=h, json={"tipo_caso": "consultivo"})
    assert r.status_code == 200, r.text
    assert r.json()["caso_id"] and r.json()["contrato_id"]
    caso = c.get(f"/api/faturamento/casos/{r.json()['caso_id']}", headers=h).json()
    assert caso["titulo"] == "Consultoria tributária"
    assert c.post(f"/api/crm/oportunidades/{o['id']}/criar-caso", headers=h, json={}).status_code == 409
    # cliente existente pode ter novas oportunidades; a ficha do cliente mostra o histórico comercial
    assert c.post("/api/crm/oportunidades", headers=h, json={"tomador_id": p["id"], "titulo": "Novo caso trabalhista"}).status_code == 201
    hist = c.get(f"/api/crm/clientes/{p['id']}/oportunidades", headers=h).json()
    assert {x["titulo"] for x in hist} >= {"Consultoria tributária", "Novo caso trabalhista"}
    tl = c.get(f"/api/crm/prospects/{p['id']}/linha-do-tempo", headers=h).json()
    assert {"criado", "criada", "etapa", "perdida", "reaberta", "ganha", "convertido", "caso"} <= {e["tipo"] for e in tl}


def test_configurar_funil(cliente):  # noqa: F811
    c, h = cliente, _login(cliente)
    etapas = c.get("/api/crm/config", headers=h).json()["etapas"]
    corpo = [{"id": e["id"], "nome": e["nome"], "probabilidade": e["probabilidade"], "cor": e["cor"], "ativo": e["ativo"]} for e in etapas]
    assert c.put("/api/crm/etapas", headers=h, json=corpo[:1]).status_code == 400  # ≥ 2 etapas
    assert c.put("/api/crm/etapas", headers=h, json=[*corpo, {"nome": "Perdida", "probabilidade": 0}]).status_code == 400
    r = c.put("/api/crm/etapas", headers=h, json=[*corpo, {"nome": "Contrato em assinatura", "probabilidade": 90, "cor": "#1A8F5E"}])
    assert r.status_code == 200 and r.json()[-1]["probabilidade"] == 90


def test_atividades_e_hoje(cliente):  # noqa: F811
    c, h = cliente, _login(cliente)
    p = _prospect(c, h, "PROSPECT ATIVIDADES LTDA", 4)
    base = {"tomador_id": p["id"], "assunto": "Reunião de diagnóstico", "data": date.today().isoformat()}
    assert c.post("/api/crm/atividades", headers=h, json={**base, "tipo": "reuniao"}).status_code == 400  # sem horário
    r = c.post("/api/crm/atividades", headers=h, json={**base, "tipo": "reuniao", "hora_inicio": "15:00", "hora_fim": "14:00"})
    assert r.status_code == 400 and "depois do início" in r.json()["detail"]
    r = c.post("/api/crm/atividades", headers=h, json={**base, "tipo": "reuniao", "hora_inicio": "14:00", "hora_fim": "15:00"})
    assert r.status_code == 201 and r.json()["feita"] is False
    aid = r.json()["id"]
    assert any(x["id"] == aid for x in c.get("/api/crm/hoje", headers=h).json()["hoje"])
    r = c.post(f"/api/crm/atividades/{aid}/concluir", headers=h, json={"resultado": "Pediram proposta"})
    assert r.json()["feita"] is True and r.json()["resultado"] == "Pediram proposta"
    nota = c.post("/api/crm/atividades", headers=h, json={**base, "tipo": "nota", "assunto": "Indicado pelo Dr. Silva"}).json()
    assert nota["feita"] is True  # nota é registro, não pendência
    assert len(c.get(f"/api/crm/atividades?tomador_id={p['id']}", headers=h).json()) == 2


def test_proposta_pdf_e_envio(cliente):  # noqa: F811
    c, h = cliente, _login(cliente)
    p = _prospect(c, h, "PROSPECT PROPOSTA LTDA", 5)
    o = c.post("/api/crm/oportunidades", headers=h, json={"tomador_id": p["id"], "titulo": "Defesa trabalhista"}).json()
    r = c.post(f"/api/crm/oportunidades/{o['id']}/propostas", headers=h, json={
        "titulo": "Proposta de honorários — defesa trabalhista", "escopo": "Acompanhamento da reclamação até o trânsito.",
        "forma_cobranca": "misto", "valor": "5000.00", "percentual_exito": "10", "condicoes": "50% na assinatura.",
        "validade": "2026-12-31"})
    assert r.status_code == 201, r.text
    prop = r.json()
    assert prop["status"] == "rascunho" and prop["numero"] >= 1
    pdf = c.get(f"/api/crm/propostas/{prop['id']}/pdf", headers=h)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF" and len(pdf.content) > 1500
    r = c.post(f"/api/crm/propostas/{prop['id']}/enviar", headers=h, json={"para": ["contato@prospect.com.br"]})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "enviada" and r.json()["enviada_para"] == "contato@prospect.com.br"
    # "aceita" não fecha a oportunidade sozinha
    assert c.post(f"/api/crm/propostas/{prop['id']}/status", headers=h, json={"status": "aceita"}).json()["status"] == "aceita"
    assert c.get(f"/api/crm/oportunidades/{o['id']}", headers=h).json()["situacao"] == "aberta"
    assert c.put(f"/api/crm/propostas/{prop['id']}", headers=h, json={"titulo": "Nova", "escopo": "Outro escopo"}).status_code == 409


def test_indicadores_por_periodo(cliente):  # noqa: F811
    """Os números saem das datas de conversão/fechamento. Um responsável só deste teste isola os dados da suíte."""
    from app.modules.crm.models import CrmOportunidade
    from app.modules.rpa_nfse.models import Tomador

    c, h = cliente, _login(cliente)
    perfis = {x["nome"]: x for x in c.get("/api/config/perfis", headers=h).json()}
    vend, _, _ = _usuario_com_perfil(c, h, "vendedor.crm@cfme.com.br", perfis["Operador"]["id"])
    v = vend["id"]
    a = _prospect(c, h, "IND A LTDA", 11, prospect_responsavel_id=v)
    b = _prospect(c, h, "IND B LTDA", 12, prospect_responsavel_id=v, prospect_origem="site")
    cc = _prospect(c, h, "IND C LTDA", 13, prospect_responsavel_id=v)
    motivo = c.get("/api/crm/config", headers=h).json()["motivos"][0]["id"]

    def op(t, titulo, valor):
        return c.post("/api/crm/oportunidades", headers=h, json={"tomador_id": t["id"], "titulo": titulo, "valor_estimado": valor,
                                                                 "responsavel_id": v, "aberta_em": "2025-03-01"}).json()

    o1, o2, o3, o4 = op(a, "G1", "1000.00"), op(b, "G2", "3000.00"), op(cc, "P1", "500.00"), op(cc, "Aberta", "2000.00")
    c.post(f"/api/crm/oportunidades/{o1['id']}/ganhar", headers=h, json={"valor_fechado": "1000.00", "data": "2025-03-11"})
    c.post(f"/api/crm/oportunidades/{o2['id']}/ganhar", headers=h, json={"valor_fechado": "3000.00", "data": "2025-03-21"})
    c.post(f"/api/crm/oportunidades/{o3['id']}/perder", headers=h, json={"motivo_id": motivo, "data": "2025-03-15"})
    c.post(f"/api/crm/prospects/{a['id']}/converter", headers=h, json={"data": "2025-03-12"})
    c.post(f"/api/crm/prospects/{b['id']}/converter", headers=h, json={"data": "2025-04-02"})
    with _db() as db:  # entraram no comercial em março/2025
        for t in (a, b, cc):
            db.get(Tomador, t["id"]).prospect_desde = date(2025, 3, 1)
        assert db.get(CrmOportunidade, o4["id"]).situacao == "aberta"
        db.commit()

    r = c.get(f"/api/crm/indicadores?preset=personalizado&de=2025-03-01&ate=2025-03-31&responsavel_id={v}", headers=h).json()
    at = r["atual"]
    assert at["prospects_novos"] == 3 and at["convertidos"] == 1
    assert at["taxa_conversao_prospects"] == 33.3  # 1 ÷ (1 + 2 novos ainda prospects: C e B, que só converteu em abril)
    assert at["oportunidades_criadas"] == 4 and at["ganhas"] == 2 and at["valor_ganho"] == 4000
    assert at["perdidas"] == 1 and at["valor_perdido"] == 500
    assert at["taxa_ganho"] == 66.7 and at["ticket_medio"] == 2000
    assert at["ciclo_medio"] == 15.0 and at["ciclo_mediano"] == 15.0  # 10 e 20 dias
    assert at["abertas"] == 1 and at["valor_aberto"] == 2000 and at["ponderado"] == 200  # 2000 × 10%
    assert r["anterior_de"] == "2025-02-01" and r["anterior_ate"] == "2025-02-28" and r["anterior"]["ganhas"] == 0
    assert r["perdas_por_motivo"][0]["qtd"] == 1 and r["formulas"]["taxa_ganho"].startswith("Ganhas ÷")
    assert [s["mes"] for s in r["serie"]] == ["2025-03"] and r["serie"][0]["ganhas"] == 2
    assert {x["id"] for x in r["convertidos_lista"]} == {a["id"]}
    assert {x["titulo"] for x in r["ganhas_lista"]} == {"G1", "G2"}
    abr = c.get(f"/api/crm/indicadores?de=2025-04-01&ate=2025-04-30&responsavel_id={v}", headers=h).json()["atual"]
    assert abr["convertidos"] == 1 and abr["ganhas"] == 0
    tri = c.get(f"/api/crm/indicadores?de=2025-01-01&ate=2025-06-30&responsavel_id={v}", headers=h).json()
    assert tri["atual"]["convertidos"] == 2 and len(tri["serie"]) == 6
    xl = c.get(f"/api/crm/indicadores/excel?de=2025-03-01&ate=2025-03-31&responsavel_id={v}", headers=h)
    assert xl.status_code == 200 and xl.content[:2] == b"PK"
    conv = c.get("/api/crm/prospects?situacao=convertidos&de=2025-03-01&ate=2025-03-31", headers=h).json()
    assert a["id"] in {x["id"] for x in conv} and b["id"] not in {x["id"] for x in conv}


def test_permissoes_do_comercial(cliente):  # noqa: F811
    c, h = cliente, _login(cliente)
    perfis = {x["nome"]: x for x in c.get("/api/config/perfis", headers=h).json()}
    assert {"crm_prospects.converter", "crm_oportunidades.editar"} <= set(perfis["Operador"]["permissoes"])
    assert "crm_config.editar" not in perfis["Operador"]["permissoes"]
    p = _prospect(c, h, "PROSPECT PERMISSAO LTDA", 6)
    _, hv, _ = _usuario_com_perfil(c, h, "visual.crm@cfme.com.br", perfis["Visualizador"]["id"])
    assert c.get("/api/crm/prospects", headers=hv).status_code == 200
    assert c.post("/api/crm/prospects", headers=hv, json={"tipo": "PJ", "nome": "Nao", "emails": []}).status_code == 403
    assert c.post(f"/api/crm/prospects/{p['id']}/converter", headers=hv, json={}).status_code == 403
    assert c.post("/api/crm/oportunidades", headers=hv, json={"tomador_id": p["id"], "titulo": "x y"}).status_code == 403
    _, ho, _ = _usuario_com_perfil(c, h, "operador.crm@cfme.com.br", perfis["Operador"]["id"])
    assert c.put("/api/crm/etapas", headers=ho, json=[]).status_code == 403  # configurar o funil é do administrador
    assert c.post(f"/api/crm/prospects/{p['id']}/converter", headers=ho, json={}).status_code == 200
    assert c.post(f"/api/crm/prospects/{p['id']}/voltar-a-prospect", headers=ho).status_code == 403  # só administrador
    r = c.post(f"/api/crm/prospects/{p['id']}/voltar-a-prospect", headers=h)
    assert r.status_code == 200 and r.json()["eh_prospect"] is True
