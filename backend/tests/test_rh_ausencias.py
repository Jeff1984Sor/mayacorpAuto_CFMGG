"""RH · férias e ausências, benefícios, onboarding e Meu RH (app/modules/rh_ausencias)."""

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from app.modules.rh_ausencias import ferias
from app.modules.rh_ausencias.feriados import nacionais, pascoa
from app.modules.rh_ausencias.models import PeriodoAquisitivo
from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)

HOJE = date.today()
SENHA = "Senha@Forte2026"


def _perfil(c, h, nome, permissoes):
    r = c.post("/api/config/perfis", headers=h, json={"nome": nome, "permissoes": permissoes})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _pessoa(c, h, email, perfil_id, admissao=None):
    r = c.post("/api/config/usuarios", headers=h, json={
        "nome": email.split("@")[0].replace(".", " ").title(), "email": email, "perfil": "operador", "senha": SENHA,
        "perfil_acesso_id": perfil_id, "data_admissao": admissao.isoformat() if admissao else None})
    assert r.status_code == 200, r.text
    lg = c.post("/api/auth/login", json={"email": email, "senha": SENHA}).json()
    return r.json(), {"Authorization": "Bearer " + lg["access_token"]}


def _iso(d: date) -> str:
    return d.isoformat()


def _pedir(c, h, tipo_id, ini, fim, url="/api/rh/eu/ausencias", **extra):
    data = {"tipo_id": str(tipo_id), "data_inicio": _iso(ini), "data_fim": _iso(fim), **{k: str(v) for k, v in extra.items()}}
    arquivos = extra.pop("_arquivo", None)
    data.pop("_arquivo", None)
    return c.post(url, headers=h, data=data, files=arquivos)


def test_feriados_e_periodos():
    assert pascoa(2026) == date(2026, 4, 5) and pascoa(2025) == date(2025, 4, 20)
    f = nacionais(2026)
    assert f[date(2026, 4, 3)] == "Sexta-feira Santa" and f[date(2026, 6, 4)] == "Corpus Christi"
    assert ferias.mais_um_ano(date(2024, 2, 29)) == date(2025, 2, 28)
    p = PeriodoAquisitivo(inicio=date(2024, 1, 10), fim=date(2025, 1, 9), dias_direito=30, dias_usados=0)
    assert ferias.status_periodo(p, date(2024, 6, 1)) == "em_aquisicao"
    assert ferias.status_periodo(p, date(2025, 3, 1)) == "disponivel"
    assert ferias.status_periodo(p, date(2025, 12, 1)) == "vencendo"  # limite 09/01/2026, menos de 60 dias
    assert ferias.status_periodo(p, date(2026, 1, 10)) == "vencido"
    p.dias_usados = 30
    assert ferias.status_periodo(p, date(2026, 1, 10)) == "quitado"


def test_fluxo_ferias_e_ausencias(cliente):  # noqa: F811, PLR0915
    c = cliente
    h = _login(c)
    p_colab = _perfil(c, h, "Colaborador RH teste", ["tarefas.ver"])
    p_rh = _perfil(c, h, "RH teste ausências", ["rh_ausencias.ver", "rh_ausencias.editar", "rh_ausencias.aprovar"])
    ana, ha = _pessoa(c, h, "ana.ferias@cfme.com.br", p_colab, HOJE - timedelta(days=400))
    rh, hr = _pessoa(c, h, "rh.ferias@cfme.com.br", p_rh, HOJE - timedelta(days=2000))
    bia, hb = _pessoa(c, h, "bia.aprova@cfme.com.br", p_colab, HOJE - timedelta(days=100))

    # Meu RH: um período completo (30 dias corridos, padrão CLT) e um em aquisição
    r = c.get("/api/rh/eu/ferias", headers=ha)
    assert r.status_code == 200, r.text
    me = r.json()
    assert me["ferias"]["saldo"] == 30 and me["ferias"]["disponivel_para_pedir"] == 30
    assert [p["status"] for p in me["ferias"]["periodos"]] == ["disponivel", "em_aquisicao"]
    tipos = {t["nome"]: t for t in me["tipos"]}
    t_ferias, t_atestado, t_reserva = tipos["Férias"], tipos["Atestado médico"], tipos["Reserva de férias"]

    # sem a permissão: nada da tela do RH
    assert c.get("/api/rh/ferias/resumo", headers=ha).status_code == 403
    assert c.get("/api/rh/ausencias", headers=ha).status_code == 403

    # saldo insuficiente (e a dica da reserva)
    ini = HOJE + timedelta(days=60)
    r = _pedir(c, ha, t_ferias["id"], ini, ini + timedelta(days=39))
    assert r.status_code == 400 and "Saldo de férias insuficiente" in r.json()["detail"] and "Reserva" in r.json()["detail"]

    r = _pedir(c, ha, t_ferias["id"], ini, ini + timedelta(days=9), observacao="Viagem")
    assert r.status_code == 201, r.text
    ped = r.json()
    assert ped["status"] == "pendente" and ped["dias_corridos"] == 10 and ped["andamentos"][0]["tipo"] == "pedido"
    assert c.get("/api/rh/eu/ferias", headers=ha).json()["ferias"]["disponivel_para_pedir"] == 20

    # conflito de datas
    r = _pedir(c, ha, t_ferias["id"], ini + timedelta(days=5), ini + timedelta(days=6))
    assert r.status_code == 400 and "Já existe" in r.json()["detail"]

    # quem pediu não decide (nem pela rota do RH, nem pelo portal)
    assert c.post(f"/api/rh/ausencias/{ped['id']}/aprovar", headers=ha, json={}).status_code == 403
    assert c.post(f"/api/rh/eu/aprovacoes/{ped['id']}/aprovar", headers=ha, json={}).status_code == 403

    # o RH vê na fila e aprova
    res = c.get("/api/rh/ferias/resumo", headers=hr).json()
    assert ped["id"] in [a["id"] for a in res["pendentes"]]
    assert c.post(f"/api/rh/ausencias/{ped['id']}/recusar", headers=hr, json={}).status_code == 400  # motivo obrigatório
    r = c.post(f"/api/rh/ausencias/{ped['id']}/aprovar", headers=hr, json={"motivo": "Ok", "substituto_id": bia["id"]})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "aprovada" and r.json()["substituto_nome"]
    fp = c.get(f"/api/rh/ferias/pessoa/{ana['id']}", headers=hr).json()
    assert fp["saldo"] == 20 and fp["periodos"][0]["dias_usados"] == 10
    assert c.post(f"/api/rh/ausencias/{ped['id']}/aprovar", headers=hr, json={}).status_code == 400  # já decidido

    # conversa no pedido (com anexo) e o anexo só para quem pode ver
    r = c.post(f"/api/rh/eu/ausencias/{ped['id']}/mensagens", headers=ha, data={"texto": "Posso antecipar?"},
               files={"anexo": ("passagem.pdf", b"%PDF-1.4 teste", "application/pdf")})
    assert r.status_code == 200, r.text
    an = r.json()["andamentos"][-1]
    assert an["anexo_nome"] == "passagem.pdf"
    assert c.get(f"/api/rh/eu/andamentos/{an['id']}/anexo", headers=ha).status_code == 200
    assert c.get(f"/api/rh/eu/andamentos/{an['id']}/anexo", headers=hb).status_code == 404

    # o colaborador cancela férias aprovadas que ainda não começaram: o saldo volta
    r = c.post(f"/api/rh/eu/ausencias/{ped['id']}/cancelar", headers=ha, json={"motivo": "Mudança de planos"})
    assert r.status_code == 200 and r.json()["status"] == "cancelada"
    assert c.get("/api/rh/eu/ferias", headers=ha).json()["ferias"]["saldo"] == 30

    # atestado: exige anexo e não exige aprovação (entra aprovado)
    d = HOJE - timedelta(days=3)
    assert _pedir(c, ha, t_atestado["id"], d, d).status_code == 400
    r = c.post("/api/rh/eu/ausencias", headers=ha, data={"tipo_id": t_atestado["id"], "data_inicio": _iso(d), "data_fim": _iso(d)},
               files={"anexo": ("atestado.png", b"\x89PNG", "image/png")})
    assert r.status_code == 201 and r.json()["status"] == "aprovada", r.text

    # reserva de férias: não confere saldo; aprovada vira Férias
    ini_r = HOJE + timedelta(days=200)
    r = _pedir(c, ha, t_reserva["id"], ini_r, ini_r + timedelta(days=34))
    assert r.status_code == 201, r.text
    r = c.post(f"/api/rh/ausencias/{r.json()['id']}/aprovar", headers=hr, json={})
    assert r.status_code == 200 and r.json()["tipo_nome"] == "Férias"

    # tipo com aprovadores próprios: só eles decidem (pelo portal), nem o RH com permissão
    r = c.post("/api/rh/tipos-ausencia", headers=hr, json={"nome": "Licença prêmio", "aprovadores_ids": [bia["id"]]})
    assert r.status_code == 201, r.text
    t_premio = r.json()
    r = _pedir(c, ha, t_premio["id"], HOJE + timedelta(days=300), HOJE + timedelta(days=301))
    pid = r.json()["id"]
    assert c.post(f"/api/rh/ausencias/{pid}/aprovar", headers=hr, json={}).status_code == 403
    assert pid in [a["id"] for a in c.get("/api/rh/eu/aprovacoes", headers=hb).json()]
    assert c.post(f"/api/rh/eu/aprovacoes/{pid}/recusar", headers=hb, json={"motivo": "Equipe desfalcada"}).json()["status"] == "recusada"

    # calendário, saldos e lista
    cal = c.get("/api/rh/ferias/calendario", headers=hr, params={"de": _iso(date(HOJE.year, 12, 1)),
                                                                  "ate": _iso(date(HOJE.year, 12, 31))}).json()
    assert any(f["nome"] == "Natal" for f in cal["feriados"])
    sal = c.get("/api/rh/ferias/saldos", headers=hr).json()
    assert any(lin["usuario_id"] == ana["id"] for lin in sal["linhas"]) and len(sal["totais"]) == 12
    lista = c.get("/api/rh/ausencias", headers=hr, params={"usuario_id": ana["id"]}).json()
    assert {a["status"] for a in lista} >= {"cancelada", "aprovada", "recusada"}
    assert c.get("/api/rh/ausencias/exportar", headers=hr).status_code == 200

    # férias tiradas antes do sistema (RH) e a regra em dias úteis (22, como o RCA)
    r = c.post(f"/api/rh/ferias/pessoa/{rh['id']}/ja-tiradas", headers=hr, json={"linhas": [
        {"inicio": _iso(HOJE - timedelta(days=1500)), "fim": _iso(HOJE - timedelta(days=1491))}]})
    assert r.status_code == 200 and r.json()["criadas"] == 1, r.text
    fer = next(t for t in c.get("/api/rh/tipos-ausencia", headers=hr).json() if t["codigo"] == "ferias")
    r = c.put(f"/api/rh/tipos-ausencia/{fer['id']}", headers=hr, json={**{k: fer[k] for k in (
        "nome", "cor", "desconta_ferias", "exige_anexo", "exige_aprovacao", "reserva_de_ferias", "aprovadores_ids", "ativo")},
        "dias_por_periodo": 22, "contagem": "uteis"})
    assert r.status_code == 200, r.text
    fp = c.get(f"/api/rh/ferias/pessoa/{ana['id']}", headers=hr).json()
    assert fp["contagem"] == "uteis" and fp["periodos"][0]["dias_direito"] == 22
    # volta ao padrão para os outros testes
    c.put(f"/api/rh/tipos-ausencia/{fer['id']}", headers=hr, json={**{k: fer[k] for k in (
        "nome", "cor", "desconta_ferias", "exige_anexo", "exige_aprovacao", "reserva_de_ferias", "aprovadores_ids", "ativo")},
        "dias_por_periodo": 30, "contagem": "corridos"})

    # feriado do escritório entra na contagem de dias úteis
    r = c.post("/api/rh/ferias/feriados", headers=hr, json={"data": _iso(date(HOJE.year, 1, 25)), "nome": "Aniversário da cidade"})
    assert r.status_code == 201
    fer_ano = c.get("/api/rh/ferias/feriados", headers=hr, params={"ano": HOJE.year}).json()
    assert any(f["proprio"] and f["nome"] == "Aniversário da cidade" for f in fer_ano)
    assert c.delete(f"/api/rh/ferias/feriados/{r.json()['id']}", headers=hr).status_code == 200


def test_beneficios_contas_a_pagar(cliente):  # noqa: F811
    from app.core.db import SessionLocal
    from app.modules.financas.models import ContaPagar

    c = cliente
    h = _login(c)
    p_colab = _perfil(c, h, "Colaborador benefícios", ["tarefas.ver"])
    p_rh = _perfil(c, h, "RH benefícios", ["rh_beneficios.ver", "rh_beneficios.editar"])
    cai, hc = _pessoa(c, h, "caio.beneficio@cfme.com.br", p_colab, HOJE - timedelta(days=30))
    _, hr = _pessoa(c, h, "rh.beneficio@cfme.com.br", p_rh)
    assert c.get("/api/rh/beneficios", headers=hc).status_code == 403

    r = c.post("/api/rh/beneficios/tipos", headers=hr, json={"nome": "Vale-refeição", "periodicidade": "mensal",
                                                             "valor_padrao": "600.00"})
    assert r.status_code == 201, r.text
    vr = r.json()
    seguro = c.post("/api/rh/beneficios/tipos", headers=hr, json={"nome": "Seguro de vida", "periodicidade": "anual",
                                                                  "valor_padrao": "1200.00"}).json()

    r = c.post("/api/rh/beneficios", headers=hr, json={"usuario_id": cai["id"], "tipo_id": vr["id"], "inicio": _iso(HOJE)})
    assert r.status_code == 201, r.text
    ben = r.json()
    assert ben["contas"] == 25 and Decimal(ben["beneficio"]["valor"]) == Decimal("600.00")  # série sem fim: 24 meses à frente
    with SessionLocal() as db:
        contas = list(db.scalars(select(ContaPagar).where(ContaPagar.funcionario_id == cai["id"])))
        assert len(contas) == 25 and all(x.valor == Decimal("600.00") for x in contas)
        assert contas[0].categoria.nome == "Benefícios"
    r = c.post("/api/rh/beneficios", headers=hr, json={"usuario_id": cai["id"], "tipo_id": seguro["id"], "inicio": _iso(HOJE),
                                                         "fim": _iso(HOJE + timedelta(days=400))})
    assert r.status_code == 201 and r.json()["contas"] == 2, r.text

    res = c.get("/api/rh/beneficios/resumo", headers=hr).json()
    assert Decimal(res["custo_mensal"]) >= Decimal("700.00")  # 600 + 1200/12

    # valor novo: as contas em aberto acompanham
    r = c.put(f"/api/rh/beneficios/{ben['beneficio']['id']}", headers=hr, json={"valor": "650.00", "desconto_colaborador": "50.00"})
    assert r.status_code == 200 and Decimal(r.json()["custo_mensal"]) == Decimal("600.00")
    # encerrar: contas que vencem depois do fim são apagadas
    r = c.post(f"/api/rh/beneficios/{ben['beneficio']['id']}/encerrar", headers=hr, json={"fim": _iso(HOJE)})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        restantes = list(db.scalars(select(ContaPagar).where(ContaPagar.funcionario_id == cai["id"],
                                                             ContaPagar.descricao.like("Vale-refeição%"))))
        assert len(restantes) == 1 and restantes[0].valor == Decimal("600.00")

    meus = c.get("/api/rh/eu/beneficios", headers=hc).json()
    assert {b["tipo_nome"] for b in meus["beneficios"]} == {"Vale-refeição", "Seguro de vida"}
    assert all(b["contas_abertas"] == 0 for b in meus["beneficios"])

    assert c.delete(f"/api/rh/beneficios/tipos/{vr['id']}", headers=hr).json()["mensagem"].startswith("Tipo desativado")


def test_onboarding_checklist(cliente):  # noqa: F811
    c = cliente
    h = _login(c)
    p_colab = _perfil(c, h, "Colaborador onboarding", ["tarefas.ver"])
    p_rh = _perfil(c, h, "RH onboarding", ["rh_onboarding.ver", "rh_onboarding.editar"])
    dan, hd = _pessoa(c, h, "dani.novata@cfme.com.br", p_colab, HOJE)
    rh, hr = _pessoa(c, h, "rh.onboarding@cfme.com.br", p_rh)
    assert c.get("/api/rh/onboarding/processos", headers=hd).status_code == 403

    modelos = c.get("/api/rh/onboarding/modelos", headers=hr).json()
    adm = next(m for m in modelos if m["tipo"] == "onboarding")
    assert c.put("/api/rh/onboarding/config", headers=hr, json={"responsavel_rh_id": rh["id"],
                                                                "responsavel_ti_id": rh["id"]}).status_code == 200
    r = c.post("/api/rh/onboarding/processos", headers=hr, json={"usuario_id": dan["id"], "modelo_id": adm["id"]})
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["total_itens"] == len(adm["itens"]) and p["progresso"] == 0 and not p["pode_concluir"]
    assert c.post("/api/rh/onboarding/processos", headers=hr, json={"usuario_id": dan["id"],
                                                                    "modelo_id": adm["id"]}).status_code == 400

    meu = c.get("/api/rh/eu/onboarding", headers=hd).json()
    mine = meu["itens"]
    assert mine and all(i["responsavel_id"] == dan["id"] for i in mine)
    assert meu["processos"][0]["id"] == p["id"]
    outro = next(i for i in p["itens"] if i["responsavel_id"] == rh["id"])
    assert c.post(f"/api/rh/eu/onboarding/itens/{outro['id']}/concluir", headers=hd, json={}).status_code == 403
    r = c.post(f"/api/rh/eu/onboarding/itens/{mine[0]['id']}/concluir", headers=hd, json={"observacao": "Lido"})
    assert r.status_code == 200 and r.json()["status"] == "concluido"

    assert c.post(f"/api/rh/onboarding/processos/{p['id']}/concluir", headers=hr).status_code == 400
    for it in c.get(f"/api/rh/onboarding/processos/{p['id']}", headers=hr).json()["itens"]:
        if it["status"] == "pendente":
            assert c.post(f"/api/rh/onboarding/itens/{it['id']}/nao-aplica", headers=hr, json={}).status_code == 400  # obrigatório sem motivo
            assert c.post(f"/api/rh/onboarding/itens/{it['id']}/concluir", headers=hr, json={}).status_code == 200
    r = c.post(f"/api/rh/onboarding/processos/{p['id']}/concluir", headers=hr)
    assert r.status_code == 200 and r.json()["status"] == "concluido" and r.json()["progresso"] == 100

    # modelo novo com item de "outra pessoa"
    r = c.post("/api/rh/onboarding/modelos", headers=hr, json={"nome": "Desligamento de estagiário", "tipo": "desligamento",
                                                               "itens": [{"titulo": "Devolver crachá", "responsavel_tipo": "outro"}]})
    assert r.status_code == 400
    r = c.post("/api/rh/onboarding/modelos", headers=hr, json={"nome": "Desligamento de estagiário", "tipo": "desligamento",
                                                               "itens": [{"titulo": "Devolver crachá", "responsavel_tipo": "outro",
                                                                          "responsavel_id": rh["id"], "prazo_dias": -1}]})
    assert r.status_code == 201 and r.json()["itens"][0]["responsavel_id"] == rh["id"]


def test_rotina_e_painel(cliente):  # noqa: F811
    from app.core.db import SessionLocal
    from app.core.models import Usuario
    from app.modules.rh_ausencias import painel, rotina

    c = cliente
    h = _login(c)
    p_colab = _perfil(c, h, "Colaborador rotina", ["tarefas.ver"])
    # admissão há ~2 anos e 10 meses: o 1º período vence em menos de 60 dias
    eve, _ = _pessoa(c, h, "eva.vencendo@cfme.com.br", p_colab, ferias.mais_um_ano(ferias.mais_um_ano(HOJE))
                     .replace(year=HOJE.year - 2) + timedelta(days=30))
    with SessionLocal() as db:
        tenant = db.get(Usuario, eve["id"]).tenant_id
        segunda = HOJE - timedelta(days=HOJE.weekday())
        out = rotina.rotina_diaria(db, tenant, hoje=segunda)
        assert out["periodos_em_risco"] >= 1 and out["avisos_ferias"] == 1
        ind = painel.indicadores(db, tenant)
        assert ind["ferias_vencendo"] + ind["ferias_vencidas"] >= 1
        assert {"fora_hoje", "absenteismo_percentual", "custo_beneficios_mensal", "itens_onboarding_atrasados"} <= set(ind)
