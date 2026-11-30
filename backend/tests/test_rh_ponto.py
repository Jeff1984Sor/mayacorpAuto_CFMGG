"""RH · ponto e jornada: cálculo do dia e do mês, bater o ponto, ajustes com aprovação, fechamento que trava o mês,
exportação e a permissão rh_ponto (o "Meu ponto" é livre)."""

from datetime import date, datetime, time

from openpyxl import load_workbook

from app.modules.rh_ponto import ponto
from app.modules.rh_ponto.comum import BRASILIA, hhmm
from app.modules.rh_ponto.models import PontoEscala
from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)
from tests.test_perfis import _usuario_com_perfil


def _escala(**kw) -> PontoEscala:
    base = dict(nome="Comercial", entrada=time(9, 0), saida=time(18, 0), intervalo_minutos=60, dias_semana="1,2,3,4,5",
                tolerancia_minutos=10)
    return PontoEscala(**{**base, **kw})


def test_calculo_do_dia():
    esc = _escala()
    assert esc.minutos_dia == 480 and esc.minutos_semana == 2400
    agora = datetime(2025, 3, 20, 15, 0, tzinfo=BRASILIA)  # quinta
    seg = date(2025, 3, 17)
    # dia normal com intervalo: 9h às 18h, 1h de almoço = 8h
    d = ponto.resumo_dia(seg, {"entrada": time(9, 5), "saida_intervalo": time(12, 0), "volta_intervalo": time(13, 0),
                               "saida": time(18, 30)}, esc, None, agora)
    assert (d.trabalhado, d.previsto, d.saldo, d.status, d.atraso) == (505, 480, 25, "ok", 0)
    # atraso além da tolerância
    d = ponto.resumo_dia(seg, {"entrada": time(9, 30), "saida": time(18, 0)}, esc, None, agora)
    assert d.status == "atraso" and d.atraso == 30 and d.trabalhado == 510
    # falta: dia útil que passou sem batida
    d = ponto.resumo_dia(seg, {}, esc, None, agora)
    assert d.status == "falta" and d.saldo == -480
    # sábado com batidas = hora extra inteira
    d = ponto.resumo_dia(date(2025, 3, 15), {"entrada": time(10, 0), "saida": time(12, 0)}, esc, None, agora)
    assert d.status == "extra" and d.saldo == 120
    # hoje em aberto conta até agora, sem saldo negativo ainda
    d = ponto.resumo_dia(agora.date(), {"entrada": time(9, 0), "saida_intervalo": time(12, 0), "volta_intervalo": time(13, 0)},
                         esc, None, agora)
    assert d.trabalhado == 300 and d.status == "incompleto" and d.saldo == 0
    # ausência aprovada zera o previsto
    d = ponto.resumo_dia(seg, {}, esc, "Férias", agora)
    assert d.status == "ausente" and d.previsto == 0 and d.saldo == 0
    # dia futuro não conta
    d = ponto.resumo_dia(date(2025, 3, 21), {}, esc, None, agora)
    assert d.status == "futuro" and d.saldo == 0
    assert hhmm(-75, sinal=True) == "-01:15" and hhmm(605) == "10:05"


def test_ajustes_validados():
    regs = ponto.validar_registros([{"tipo": "saida", "hora": "18:00"}, {"tipo": "entrada", "hora": "9:00"}])
    assert regs == [{"tipo": "entrada", "hora": "09:00"}, {"tipo": "saida", "hora": "18:00"}]
    for ruim in ([{"tipo": "entrada", "hora": "19:00"}, {"tipo": "saida", "hora": "18:00"}], [{"tipo": "entrada", "hora": "x"}],
                 [{"tipo": "almoco", "hora": "12:00"}], [{"tipo": "entrada", "hora": None}]):
        try:
            ponto.validar_registros(ruim)
        except Exception as e:  # noqa: BLE001
            assert getattr(e, "status_code", None) == 400
        else:
            raise AssertionError(f"aceitou {ruim}")


def _perfil(c, h, nome, permissoes):
    r = c.post("/api/config/perfis", headers=h, json={"nome": nome, "permissoes": permissoes})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_fluxo_do_ponto(cliente):  # noqa: F811
    h = _login(cliente)
    # um colaborador só com o "Meu RH" (sem permissão de RH)
    pid = _perfil(cliente, h, "Só tarefas (ponto)", ["tarefas.ver"])
    u, hu, _ = _usuario_com_perfil(cliente, h, "colab.ponto@cfme.com.br", pid)
    assert cliente.get("/api/rh/ponto/escalas", headers=hu).status_code == 403
    assert cliente.post("/api/rh/ponto/ajustes/1/aprovar", headers=hu).status_code == 403

    # escala + vínculo
    r = cliente.post("/api/rh/ponto/escalas", headers=h, json={"nome": "Comercial teste", "entrada": "09:00", "saida": "18:00",
                                                               "intervalo_minutos": 60, "dias_semana": [1, 2, 3, 4, 5]})
    assert r.status_code == 201, r.text
    esc = r.json()
    assert esc["minutos_dia"] == 480
    assert cliente.post("/api/rh/ponto/escalas", headers=h, json={"nome": "x", "entrada": "18:00", "saida": "09:00"}).status_code == 400
    r = cliente.post("/api/rh/ponto/vinculos", headers=h, json={"usuario_id": u["id"], "escala_id": esc["id"],
                                                                "vigente_desde": "2025-01-01"})
    assert r.status_code == 201 and r.json()["vigente"], r.text

    # bater o ponto: entrada → intervalo → volta → saída; a quinta é recusada
    tipos = []
    for _ in range(4):
        r = cliente.post("/api/rh/eu/ponto/bater", headers=hu)
        assert r.status_code == 201, r.text
        tipos.append(r.json()["tipo"])
    assert tipos == ["entrada", "saida_intervalo", "volta_intervalo", "saida"]
    assert cliente.post("/api/rh/eu/ponto/bater", headers=hu).status_code == 409
    meu = cliente.get("/api/rh/eu/ponto", headers=hu).json()
    assert meu["proximo"] is None and meu["escala"] == "Comercial teste" and meu["hoje"]["entrada"]

    # RH lança batidas de um mês passado (segunda, 06/01/2025: 9h–18h30 com 1h de almoço = +30min)
    for tipo, hora in (("entrada", "09:00"), ("saida_intervalo", "12:00"), ("volta_intervalo", "13:00"), ("saida", "18:30")):
        r = cliente.post("/api/rh/ponto/batidas", headers=h, json={"usuario_id": u["id"], "data": "2025-01-06", "tipo": tipo,
                                                                   "hora": hora})
        assert r.status_code == 201, r.text
    esp = cliente.get("/api/rh/ponto/espelho", headers=h, params={"usuario_id": u["id"], "ano": 2025, "mes": 1}).json()
    dia6 = next(d for d in esp["dias"] if d["data"] == "2025-01-06")
    assert dia6["trabalhado_min"] == 510 and dia6["saldo_min"] == 30 and dia6["status"] == "ok"
    assert esp["faltas"] == 22  # os outros dias úteis de janeiro/2025 (23) ficaram sem batida
    assert esp["saldo_min"] == 30 - 22 * 480 and not esp["fechado"]

    # pedido de ajuste do dia 07/01 → aprovação pelo RH substitui as batidas do dia
    r = cliente.post("/api/rh/eu/ponto/ajustes", headers=hu, json={"data": "2025-01-07", "justificativa": "Esqueci de bater",
                                                                   "registros": [{"tipo": "entrada", "hora": "09:00"},
                                                                                 {"tipo": "saida", "hora": "17:00"}]})
    assert r.status_code == 201, r.text
    aj = r.json()
    assert cliente.post("/api/rh/eu/ponto/ajustes", headers=hu, json={
        "data": "2025-01-07", "justificativa": "de novo", "registros": [{"tipo": "entrada", "hora": "09:00"}]}).status_code == 409
    assert cliente.post("/api/rh/eu/ponto/ajustes", headers=hu, json={
        "data": "2099-01-07", "justificativa": "futuro", "registros": [{"tipo": "entrada", "hora": "09:00"}]}).status_code == 400
    # o colaborador comum não decide (nem pela rota da equipe: não é gestor de ninguém)
    assert cliente.post(f"/api/rh/eu/equipe/ajustes/{aj['id']}/aprovar", headers=hu).status_code == 403
    # mês com ajuste pendente não fecha
    r = cliente.post("/api/rh/ponto/fechamentos", headers=h, json={"ano": 2025, "mes": 1, "usuario_ids": [u["id"]]})
    assert r.status_code == 409, r.text
    r = cliente.post(f"/api/rh/ponto/ajustes/{aj['id']}/aprovar", headers=h, json={})
    assert r.status_code == 200 and r.json()["status"] == "aprovado", r.text
    assert cliente.post(f"/api/rh/ponto/ajustes/{aj['id']}/recusar", headers=h).status_code == 409
    esp = cliente.get("/api/rh/ponto/espelho", headers=h, params={"usuario_id": u["id"], "ano": 2025, "mes": 1}).json()
    dia7 = next(d for d in esp["dias"] if d["data"] == "2025-01-07")
    assert dia7["entrada"] == "09:00" and dia7["saida"] == "17:00" and dia7["trabalhado_min"] == 480
    assert any(b["origem"] == "ajuste" for b in esp["batidas"])

    # fechamento: mês corrente/futuro não fecha; janeiro/2025 fecha e trava
    assert cliente.post("/api/rh/ponto/fechamentos", headers=h, json={"ano": 2099, "mes": 1}).status_code == 400
    r = cliente.post("/api/rh/ponto/fechamentos", headers=h, json={"ano": 2025, "mes": 1, "usuario_ids": [u["id"]]})
    assert r.status_code == 200 and r.json()["fechados"] == 1, r.text
    r = cliente.post("/api/rh/ponto/fechamentos", headers=h, json={"ano": 2025, "mes": 1, "usuario_ids": [u["id"]]})
    assert r.json()["fechados"] == 0 and r.json()["ja_fechados"] == 1
    fech = cliente.get("/api/rh/ponto/fechamentos", headers=h, params={"ano": 2025, "mes": 1, "usuario_id": u["id"]}).json()
    assert len(fech) == 1 and fech[0]["saldo_min"] == 30 - 21 * 480  # 06 (+30), 07 (0), 21 faltas
    r = cliente.post("/api/rh/ponto/batidas", headers=h, json={"usuario_id": u["id"], "data": "2025-01-08", "tipo": "entrada",
                                                               "hora": "09:00"})
    assert r.status_code == 409 and "fechado" in r.json()["detail"]
    assert cliente.post("/api/rh/eu/ponto/ajustes", headers=hu, json={
        "data": "2025-01-08", "justificativa": "x x", "registros": [{"tipo": "entrada", "hora": "09:00"}]}).status_code == 409
    # banco de horas = meses fechados + o mês corrente
    banco = next(b for b in cliente.get("/api/rh/ponto/banco-horas", headers=h).json() if b["usuario_id"] == u["id"])
    assert banco["banco_min"] <= fech[0]["saldo_min"] + 24 * 60
    # reabrir destrava
    assert cliente.delete(f"/api/rh/ponto/fechamentos/{fech[0]['id']}", headers=h).status_code == 200
    r = cliente.post("/api/rh/ponto/batidas", headers=h, json={"usuario_id": u["id"], "data": "2025-01-08", "tipo": "entrada",
                                                               "hora": "09:00"})
    assert r.status_code == 201

    # recusa com motivo
    r = cliente.post("/api/rh/eu/ponto/ajustes", headers=hu, json={"data": "2025-01-09", "justificativa": "Médico",
                                                                   "registros": [{"tipo": "entrada", "hora": "10:00"}]})
    r = cliente.post(f"/api/rh/ponto/ajustes/{r.json()['id']}/recusar", headers=h, json={"motivo": "Sem atestado"})
    assert r.json()["status"] == "recusado" and r.json()["motivo_decisao"] == "Sem atestado"

    # telas e arquivos
    hoje_ = cliente.get("/api/rh/ponto/hoje", headers=h).json()
    assert any(x["usuario_id"] == u["id"] and x["entrada"] for x in hoje_["linhas"])
    r = cliente.get("/api/rh/ponto/exportar", headers=h, params={"ano": 2025, "mes": 1})
    assert r.status_code == 200
    wb = load_workbook(__import__("io").BytesIO(r.content))
    assert wb.sheetnames == ["Resumo", "Batidas"] and wb["Batidas"].max_row >= 7
    r = cliente.get("/api/rh/ponto/espelho/pdf", headers=h, params={"usuario_id": u["id"], "ano": 2025, "mes": 1})
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert cliente.get("/api/rh/eu/ponto/pdf", headers=hu).content.startswith(b"%PDF")
    # escala em uso não some: fica inativa
    r = cliente.delete(f"/api/rh/ponto/escalas/{esc['id']}", headers=h)
    assert "inativa" in r.json()["mensagem"]


def test_rotina_e_painel(cliente):  # noqa: F811
    from app.core.db import SessionLocal
    from app.core.models import Usuario
    from app.modules.rh_ponto import painel, rotina

    with SessionLocal() as db:
        t = db.query(Usuario).first().tenant_id
        ind = painel.indicadores(db, t)
        assert {"ponto", "desempenho", "recrutamento"} <= set(ind)
        assert ind["ponto"]["colaboradores"] >= 1
        r = rotina.rotina_diaria(db, t, date(2025, 2, 1))
        assert set(r) == {"lembretes_autoavaliacao", "lembretes_gestor", "lembretes_entrevista", "aviso_ajustes"}
