"""RH › Treinamentos: conteúdo, matrícula (manual e obrigatória por cargo), aulas em sequência, quiz, aceite, prova com
nota mínima e tentativas, certificado (PDF e validação pública), validade com novo ciclo, rotina e permissões."""

import random
from datetime import date, timedelta
from io import BytesIO
from urllib.parse import parse_qs, urlparse

from openpyxl import load_workbook
from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.models import Cargo, Usuario
from app.modules.rh_treinamentos import certificado as cert_mod
from app.modules.rh_treinamentos import painel, rotina, service
from app.modules.rh_treinamentos.models import TrnCertificado, TrnCurso, TrnMatricula
from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)
from tests.test_perfis import _usuario_com_perfil

API = "/api/rh/treinamentos"
EU = "/api/rh/eu/treinamentos"


def _pergunta(enunciado, certa=0, n=3, **kw):
    return {"enunciado": enunciado, "tipo": "multipla", "explicacao": f"Explicação de {enunciado}",
            "alternativas": [{"texto": f"Opção {i}", "correta": i == certa} for i in range(n)], **kw}


def _montar_curso(c, h, titulo="LGPD no escritório", banco=4, **kw):
    r = c.post(f"{API}/cursos", headers=h, json={"titulo": titulo, "carga_horaria_min": 90, "nota_minima": 70, "max_tentativas": 2,
                                                  "questoes_prova": 3, **kw})
    assert r.status_code == 201, r.text
    curso = r.json()
    mod = c.post(f"{API}/cursos/{curso['id']}/modulos", headers=h, json={"titulo": "Fundamentos"}).json()
    a1 = c.post(f"{API}/modulos/{mod['id']}/aulas", headers=h, json={"titulo": "O que é dado pessoal", "duracao_min": 8}).json()
    a2 = c.post(f"{API}/modulos/{mod['id']}/aulas", headers=h, json={"titulo": "Política interna", "duracao_min": 5}).json()
    assert c.post(f"{API}/aulas/{a1['id']}/blocos", headers=h, json={"tipo": "texto", "config": {"texto": "Dado pessoal é..."}}).status_code == 201
    assert c.post(f"{API}/aulas/{a1['id']}/blocos", headers=h, json={"tipo": "video", "config": {"url": "https://youtu.be/abc"}}).status_code == 201
    r = c.post(f"{API}/aulas/{a1['id']}/blocos", headers=h, json={"tipo": "link", "config": {"url": "ftp://x"}})
    assert r.status_code == 400 and "http" in r.json()["detail"]
    q = c.post(f"{API}/aulas/{a1['id']}/quiz", headers=h, json=_pergunta("Fixação 1", certa=1))
    assert q.status_code == 201, q.text
    aceite = c.post(f"{API}/aulas/{a2['id']}/blocos", headers=h, json={"tipo": "aceite", "titulo": "Termo de confidencialidade",
                                                                       "config": {"texto": "Concordo em guardar sigilo.", "versao": "1"}})
    assert aceite.status_code == 201 and aceite.json()["interativo"]
    for i in range(banco):
        assert c.post(f"{API}/cursos/{curso['id']}/banco", headers=h, json=_pergunta(f"Prova {i}", modulo_id=mod["id"])).status_code == 201
    return curso, mod, a1, a2, q.json(), aceite.json()


def test_validacoes_de_conteudo(cliente):  # noqa: F811
    h = _login(cliente)
    curso = cliente.post(f"{API}/cursos", headers=h, json={"titulo": "Validações"}).json()
    r = cliente.post(f"{API}/cursos/{curso['id']}/banco", headers=h, json={
        "enunciado": "Duas certas?", "alternativas": [{"texto": "a", "correta": True}, {"texto": "b", "correta": True}]})
    assert r.status_code == 400 and "exatamente uma" in r.json()["detail"]
    r = cliente.post(f"{API}/cursos/{curso['id']}/banco", headers=h, json={
        "enunciado": "Verdadeiro?", "tipo": "vf", "alternativas": [{"texto": "V", "correta": True}, {"texto": "F"}, {"texto": "?"}]})
    assert r.status_code == 400
    # sorteio proporcional por módulo (maiores restos)
    assert service._cotas({1: [0] * 6, 2: [0] * 3, 3: [0]}, 5) == {1: 3, 2: 2, 3: 0}
    assert service.somar_meses(date(2026, 1, 31), 1) == date(2026, 2, 28)
    # curso sem matrícula pode ser excluído
    assert cliente.delete(f"{API}/cursos/{curso['id']}", headers=h).status_code == 200


def test_fluxo_completo_do_colaborador(cliente):  # noqa: F811
    h = _login(cliente)
    curso, mod, a1, a2, quiz, aceite = _montar_curso(cliente, h, validade_meses=12, prazo_dias=10)
    # perfil sem nenhuma permissão de RH: faz o curso pelo Meu RH, mas não vê a gestão
    perfil = cliente.post("/api/config/perfis", headers=h, json={"nome": "Só tarefas trn", "permissoes": ["tarefas.ver"]}).json()
    u, hu, _ = _usuario_com_perfil(cliente, h, "aluno.trn@cfme.com.br", perfil["id"])
    assert cliente.get(f"{API}/cursos", headers=hu).status_code == 403
    assert cliente.post(f"{API}/cursos", headers=hu, json={"titulo": "Hack"}).status_code == 403

    # rascunho não aparece; publicado e aberto a todos aparece em "disponíveis"
    assert all(x["curso_id"] != curso["id"] for x in cliente.get(EU, headers=hu).json()["disponiveis"])
    body = {**{k: curso[k] for k in ("titulo", "carga_horaria_min", "nota_minima", "max_tentativas", "questoes_prova", "validade_meses",
                                     "prazo_dias")}, "ativo": True}
    assert cliente.put(f"{API}/cursos/{curso['id']}", headers=h, json=body).status_code == 200
    assert any(x["curso_id"] == curso["id"] for x in cliente.get(EU, headers=hu).json()["disponiveis"])

    # RH matricula (atribuído, com prazo do curso)
    r = cliente.post(f"{API}/cursos/{curso['id']}/matriculas", headers=h, json={"usuario_ids": [u["id"]]})
    assert r.json() == {"criadas": 1, "ja_tinham": 0}
    assert cliente.post(f"{API}/cursos/{curso['id']}/matriculas", headers=h, json={"usuario_ids": [u["id"]]}).json()["ja_tinham"] == 1
    det = cliente.get(f"{EU}/cursos/{curso['id']}", headers=hu).json()
    assert det["curso"]["origem"] == "atribuido" and det["curso"]["prazo"] == (service.hoje() + timedelta(days=10)).isoformat()
    assert [a["estado"] for a in det["modulos"][0]["aulas"]] == ["disponivel", "bloqueada"]
    assert det["prova"]["situacao"] == "aulas"

    # aula 2 bloqueada até concluir a 1
    assert cliente.get(f"{EU}/aulas/{a2['id']}", headers=hu).status_code == 400
    player = cliente.get(f"{EU}/aulas/{a1['id']}", headers=hu).json()
    assert player["pendencias"] and "correta" not in player["quiz"][0]["alternativas"][0]
    r = cliente.post(f"{EU}/aulas/{a1['id']}/concluir", headers=hu)
    assert r.status_code == 400 and "quiz" in r.json()["detail"]
    errada = next(a["id"] for a in quiz["alternativas"] if not a["correta"])
    resp = cliente.post(f"{EU}/perguntas/{quiz['id']}/responder", headers=hu, json={"alternativa_id": errada}).json()
    assert resp["correta"] is False and resp["correta_id"] and resp["explicacao"]
    r = cliente.post(f"{EU}/aulas/{a1['id']}/concluir", headers=hu)
    assert r.status_code == 200 and r.json()["progresso_pct"] == 50 and r.json()["proxima_id"] == a2["id"]

    # aula 2: termo precisa de assinatura
    assert "Assine" in cliente.post(f"{EU}/aulas/{a2['id']}/concluir", headers=hu).json()["detail"]
    assert cliente.post(f"{EU}/blocos/{aceite['id']}/aceite", headers=hu, json={"nome": "", "aceito": True}).status_code == 400
    p = cliente.post(f"{EU}/blocos/{aceite['id']}/aceite", headers=hu, json={"nome": "Aluno Teste", "aceito": True}).json()
    assert p["blocos"][0]["cumprido"] and p["blocos"][0]["aceite"]["nome"] == "Aluno Teste"
    assert cliente.post(f"{EU}/aulas/{a2['id']}/concluir", headers=hu).json()["aprovado"] is False  # tem prova

    # prova: sorteia 3 do banco de 4, sem gabarito na tela
    det = cliente.get(f"{EU}/cursos/{curso['id']}", headers=hu).json()
    assert det["prova"]["situacao"] == "liberada" and det["prova"]["questoes"] == 3
    prova = cliente.post(f"{EU}/cursos/{curso['id']}/prova", headers=hu).json()
    assert len(prova["questoes"]) == 3 and "correta" not in prova["questoes"][0]["alternativas"][0]
    # reabrir devolve a mesma tentativa
    assert cliente.post(f"{EU}/cursos/{curso['id']}/prova", headers=hu).json()["id"] == prova["id"]
    # 1ª tentativa: tudo errado
    with SessionLocal() as db:
        from app.modules.rh_treinamentos.models import TrnTentativa

        t = db.get(TrnTentativa, prova["id"])
        erradas = [next(a["id"] for a in q["alternativas"] if not a["correta"]) for q in t.questoes]
        certas = None
    for i, alt in enumerate(erradas):
        assert cliente.post(f"{EU}/provas/{prova['id']}/responder", headers=hu, json={"idx": i, "alternativa_id": alt}).status_code == 200
    assert cliente.post(f"{EU}/provas/{prova['id']}/responder", headers=hu, json={"idx": 0, "alternativa_id": 999999}).status_code == 400
    res = cliente.post(f"{EU}/provas/{prova['id']}/finalizar", headers=hu).json()
    assert res["aprovado"] is False and float(res["nota"]) == 0 and len(res["erradas"]) == 3 and res["tentativas_restantes"] == 1
    assert res["erradas"][0]["certa"] and res["erradas"][0]["explicacao"]
    assert cliente.post(f"{EU}/provas/{prova['id']}/responder", headers=hu, json={"idx": 0, "alternativa_id": erradas[0]}).status_code == 400

    # 2ª tentativa errada: esgota → reprovado; RH libera mais uma (registrada)
    prova2 = cliente.post(f"{EU}/cursos/{curso['id']}/prova", headers=hu).json()
    res = cliente.post(f"{EU}/provas/{prova2['id']}/finalizar", headers=hu).json()  # em branco conta como errada
    assert res["aprovado"] is False and res["tentativas_restantes"] == 0
    mats = cliente.get(f"{API}/cursos/{curso['id']}/matriculas", headers=h).json()
    m = next(x for x in mats if x["usuario_id"] == u["id"])
    assert m["status"] == "reprovado" and m["tentativas_usadas"] == 2
    assert cliente.get(f"{EU}/cursos/{curso['id']}", headers=hu).json()["prova"]["situacao"] == "esgotado"
    r = cliente.post(f"{API}/matriculas/{m['id']}/liberar-tentativa", headers=h, json={"motivo": "Pediu nova chance"})
    assert r.status_code == 200 and r.json()["status"] == "em_andamento" and r.json()["tentativas_total"] == 3
    assert cliente.get(f"{API}/matriculas/{m['id']}", headers=h).json()["liberacoes"][0]["motivo"] == "Pediu nova chance"

    # 3ª tentativa: tudo certo → aprovado, certificado com validade
    prova3 = cliente.post(f"{EU}/cursos/{curso['id']}/prova", headers=hu).json()
    with SessionLocal() as db:
        t = db.get(TrnTentativa, prova3["id"])
        certas = [next(a["id"] for a in q["alternativas"] if a["correta"]) for q in t.questoes]
    for i, alt in enumerate(certas):
        cliente.post(f"{EU}/provas/{prova3['id']}/responder", headers=hu, json={"idx": i, "alternativa_id": alt})
    res = cliente.post(f"{EU}/provas/{prova3['id']}/finalizar", headers=hu).json()
    assert res["aprovado"] and float(res["nota"]) == 100 and res["certificado_id"]
    det = cliente.get(f"{EU}/cursos/{curso['id']}", headers=hu).json()
    assert det["curso"]["status"] == "aprovado" and det["curso"]["valido_ate"] == service.somar_meses(service.hoje(), 12).isoformat()
    assert det["prova"]["situacao"] == "aprovado"

    # certificado: PDF (a pessoa e o RH) e validação pública pelo link do QR Code
    pdf = cliente.get(f"{EU}/certificados/{res['certificado_id']}/pdf", headers=hu)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert cliente.get(f"{API}/certificados/{res['certificado_id']}/pdf", headers=h).status_code == 200
    with SessionLocal() as db:
        cert = db.get(TrnCertificado, res["certificado_id"])
        url = cert_mod.url_validacao(cert.codigo)
        codigo = cert.codigo
    tok = parse_qs(urlparse(url).query)["token"][0]
    pub = cliente.get(f"/api/public/treinamentos/certificado?token={tok}")
    assert pub.status_code == 200 and "Certificado válido" in pub.text and codigo in pub.text
    assert cliente.get("/api/public/treinamentos/certificado?token=invalido").status_code == 404
    # certificado de outra pessoa não abre pelo Meu RH
    assert cliente.get(f"{EU}/certificados/{res['certificado_id']}/pdf", headers=h).status_code == 404

    # acerto por questão e relatório (tela e Excel)
    ac = cliente.get(f"{API}/cursos/{curso['id']}/questoes", headers=h).json()
    assert ac["tentativas"] == 3 and ac["banco"] == 4 and ac["questoes"][0]["pct"] <= ac["questoes"][-1]["pct"]
    rel = cliente.get(f"{API}/relatorio", headers=h, params={"curso_id": curso["id"], "situacao": "concluido"}).json()
    assert [x["usuario_id"] for x in rel] == [u["id"]]
    xl = cliente.get(f"{API}/relatorio.xlsx", headers=h, params={"curso_id": curso["id"]})
    ws = load_workbook(BytesIO(xl.content)).active
    assert ws["A1"].value == "Colaborador" and ws.max_row >= 2
    assert cliente.get(f"{API}/pessoa/{u['id']}", headers=h).json()[0]["status"] == "aprovado"
    # matrícula com certificado não pode ser cancelada; curso com matrícula não pode ser excluído
    assert cliente.delete(f"{API}/matriculas/{m['id']}", headers=h).status_code == 409
    assert cliente.delete(f"{API}/cursos/{curso['id']}", headers=h).status_code == 409

    # validade: vence → novo ciclo, progresso recomeça, certificado antigo fica
    with SessionLocal() as db:
        mt = db.get(TrnMatricula, m["id"])
        mt.valido_ate = service.hoje() - timedelta(days=1)
        db.commit()
        tenant = mt.tenant_id
        resumo = rotina.rotina_diaria(db, tenant)
        assert resumo["vencidas"] == 1
        db.refresh(mt)
        assert mt.status == "vencido" and mt.ciclo == 2 and mt.progresso_pct == 0
        assert db.scalar(select(TrnCertificado).where(TrnCertificado.matricula_id == mt.id)) is not None
    det = cliente.get(f"{EU}/cursos/{curso['id']}", headers=hu).json()
    assert det["modulos"][0]["aulas"][0]["estado"] == "disponivel" and det["prova"]["tentativas_usadas"] == 0
    assert len(cliente.get(EU, headers=hu).json()["certificados"]) == 1


def test_curso_sem_prova_aprova_na_ultima_aula_e_previa(cliente):  # noqa: F811
    h = _login(cliente)
    curso, mod, a1, a2, quiz, aceite = _montar_curso(cliente, h, titulo="Boas-vindas", banco=0, ativo=True)
    # prévia do RH: abre qualquer aula, confere quiz sem gravar
    prev = cliente.get(f"{API}/cursos/{curso['id']}/previa/aulas/{a2['id']}", headers=h).json()
    assert prev["previa"] and prev["numero"] == 2
    certa = next(a["id"] for a in quiz["alternativas"] if a["correta"])
    assert cliente.post(f"{API}/perguntas/{quiz['id']}/conferir", headers=h, json={"alternativa_id": certa}).json()["correta"]

    me = cliente.post(f"{EU}/cursos/{curso['id']}/matricular", headers=h).json()  # o próprio admin se inscreve
    assert me["curso"]["origem"] == "voluntario" and me["prova"]["tem_prova"] is False
    cliente.post(f"{EU}/perguntas/{quiz['id']}/responder", headers=h, json={"alternativa_id": certa})
    assert cliente.post(f"{EU}/aulas/{a1['id']}/concluir", headers=h).status_code == 200
    cliente.post(f"{EU}/blocos/{aceite['id']}/aceite", headers=h, json={"nome": "Admin", "aceito": True})
    r = cliente.post(f"{EU}/aulas/{a2['id']}/concluir", headers=h).json()
    assert r["aprovado"] is True and r["progresso_pct"] == 100
    meus = cliente.get(EU, headers=h).json()
    assert any(c["curso_id"] == curso["id"] and c["certificado_id"] for c in meus["matriculas"])
    # mudar a versão do termo pede nova assinatura (para quem ainda vai fazer)
    r = cliente.put(f"{API}/blocos/{aceite['id']}", headers=h, json={"tipo": "aceite", "config": {"texto": "Novo texto", "versao": "2"}})
    assert r.status_code == 200 and r.json()["config"]["versao"] == "2"


def test_obrigatorio_por_cargo_rotina_e_conclusao_manual(cliente):  # noqa: F811
    h = _login(cliente)
    with SessionLocal() as db:
        admin = db.scalar(select(Usuario).where(Usuario.email == "admin@cfme.com.br"))
        tenant = admin.tenant_id
        cargo = Cargo(tenant_id=tenant, nome="Estagiário TRN", ordem=99, ativo=True)
        db.add(cargo)
        db.flush()
        estag = Usuario(tenant_id=tenant, nome="Estagiária Treino", email="estag.trn@cfme.com.br", cargo_id=cargo.id, ativo=True,
                        acesso_sistema=True)
        semacesso = Usuario(tenant_id=tenant, nome="Copeira Treino", email="copa.trn@cfme.com.br", cargo_id=cargo.id, ativo=True,
                            acesso_sistema=False)
        db.add_all([estag, semacesso])
        db.commit()
        cargo_id, estag_id, sem_id = cargo.id, estag.id, semacesso.id

    r = cliente.post(f"{API}/cursos", headers=h, json={"titulo": "Ética para estagiários", "ativo": True, "obrigatorio": True,
                                                       "obrigatorio_cargos": [cargo_id, 999999], "prazo_dias": 5})
    assert r.status_code == 201, r.text
    curso = r.json()
    assert curso["obrigatorio_cargos"] == [cargo_id] and curso["cargos_nomes"] == ["Estagiário TRN"]
    assert curso["matriculados"] == 2 and curso["pendentes"] == 2  # matriculou na hora quem tem o cargo
    mats = cliente.get(f"{API}/cursos/{curso['id']}/matriculas", headers=h).json()
    assert {x["usuario_id"] for x in mats} == {estag_id, sem_id} and all(x["origem"] == "obrigatorio" for x in mats)
    # obrigatória não é cancelada enquanto o curso exige
    m_estag = next(x for x in mats if x["usuario_id"] == estag_id)
    assert cliente.delete(f"{API}/matriculas/{m_estag['id']}", headers=h).status_code == 409

    # pessoa nova com o cargo entra na rotina diária
    with SessionLocal() as db:
        nova = Usuario(tenant_id=tenant, nome="Novo Estagiário", email="novo.trn@cfme.com.br", cargo_id=cargo_id, ativo=True, acesso_sistema=True)
        db.add(nova)
        db.commit()
        r1 = rotina.rotina_diaria(db, tenant)
        assert r1["matriculas_obrigatorias"] == 1
        assert rotina.rotina_diaria(db, tenant)["matriculas_obrigatorias"] == 0  # idempotente
        # atrasado: prazo vencido aparece no painel e na situação "atrasado"
        m = db.scalar(select(TrnMatricula).where(TrnMatricula.usuario_id == estag_id, TrnMatricula.curso_id == curso["id"]))
        m.prazo = service.hoje() - timedelta(days=1)
        m.lembrete_em = None
        db.commit()
        ind = painel.indicadores(db, tenant)
        assert ind["atrasados"] >= 1 and ind["pendentes_obrigatorios"] >= 3
        # aviso de prazo (dia seguinte ao vencimento) uma vez por dia
        env = service.lembretes(db, tenant)
        assert env["prazos"] >= 1
        db.commit()
        assert service.lembretes(db, tenant)["prazos"] == 0
    atr = cliente.get(f"{API}/relatorio", headers=h, params={"situacao": "atrasado", "curso_id": curso["id"]}).json()
    assert [x["usuario_id"] for x in atr] == [estag_id] and atr[0]["atrasada"]

    # quem não entra no sistema: RH registra a conclusão (turma presencial) e o certificado sai
    m_sem = next(x for x in mats if x["usuario_id"] == sem_id)
    assert cliente.post(f"{API}/matriculas/{m_sem['id']}/lembrete", headers=h).status_code == 400
    r = cliente.post(f"{API}/matriculas/{m_sem['id']}/concluir", headers=h,
                     json={"data": "2026-11-20", "nota": 90, "observacao": "Turma presencial de novembro"})
    assert r.status_code == 200 and r.json()["status"] == "aprovado" and r.json()["certificado_id"]
    assert r.json()["conclusao_manual"] == "Turma presencial de novembro"
    assert cliente.post(f"{API}/matriculas/{m_sem['id']}/concluir", headers=h, json={"data": "2026-11-20"}).status_code == 400
    assert cliente.get(f"{API}/resumo", headers=h).json()["indicadores"]["concluidos_12_meses"] >= 1

    # tirar o cargo do curso libera o cancelamento
    body = {"titulo": curso["titulo"], "ativo": True, "obrigatorio": False}
    assert cliente.put(f"{API}/cursos/{curso['id']}", headers=h, json=body).status_code == 200
    assert cliente.delete(f"{API}/matriculas/{m_estag['id']}", headers=h).status_code == 200


def test_config_e_mover(cliente):  # noqa: F811
    h = _login(cliente)
    r = cliente.put(f"{API}/config", headers=h, json={"lembrete_dias": 5, "aviso_prazo_dias": 2, "avisar_matricula": False,
                                                      "emails_rh": ["RH@cfme.com.br", "rh@cfme.com.br"]})
    assert r.status_code == 200 and r.json()["emails_rh"] == ["rh@cfme.com.br"]
    assert cliente.put(f"{API}/config", headers=h, json={"emails_rh": ["sem-arroba"]}).status_code == 400
    curso = cliente.post(f"{API}/cursos", headers=h, json={"titulo": "Ordem"}).json()
    m1 = cliente.post(f"{API}/cursos/{curso['id']}/modulos", headers=h, json={"titulo": "A"}).json()
    m2 = cliente.post(f"{API}/cursos/{curso['id']}/modulos", headers=h, json={"titulo": "B"}).json()
    assert cliente.post(f"{API}/mover", headers=h, json={"tipo": "modulo", "id": m2["id"], "direcao": -1}).status_code == 200
    cont = cliente.get(f"{API}/cursos/{curso['id']}/conteudo", headers=h).json()
    assert [m["id"] for m in cont["modulos"]] == [m2["id"], m1["id"]]
    # sorteio determinístico com rng próprio
    with SessionLocal() as db:
        c = db.get(TrnCurso, curso["id"])
        assert service.banco(db, c) == []
        try:
            service.sortear(db, c, random.Random(1))
        except service.Recusado as e:
            assert "não tem questões" in str(e)
