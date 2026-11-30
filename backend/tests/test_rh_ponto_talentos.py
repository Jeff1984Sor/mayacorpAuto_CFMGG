"""RH · desempenho (ciclo, autoavaliação, gestor, nota final, metas, feedback) e recrutamento (vagas, funil, portal
público de candidatura com o escritório no token, contratação)."""

import io

from openpyxl import load_workbook

from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)
from tests.test_perfis import _usuario_com_perfil

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


def _perfil(c, h, nome, permissoes):
    r = c.post("/api/config/perfis", headers=h, json={"nome": nome, "permissoes": permissoes})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_desempenho(cliente):  # noqa: F811
    h = _login(cliente)
    pid = _perfil(cliente, h, "Só tarefas (desempenho)", ["tarefas.ver"])
    u, hu, _ = _usuario_com_perfil(cliente, h, "colab.desemp@cfme.com.br", pid)
    g, hg, _ = _usuario_com_perfil(cliente, h, "gestor.desemp@cfme.com.br", pid)
    assert cliente.get("/api/rh/desempenho/ciclos", headers=hu).status_code == 403

    comp = []
    for nome in ("Técnica jurídica", "Comunicação"):
        r = cliente.post("/api/rh/desempenho/competencias", headers=h, json={"nome": nome})
        assert r.status_code == 201, r.text
        comp.append(r.json()["id"])
    ciclo = {"nome": "2026/2", "inicio": "2026-07-01", "fim": "2026-12-31", "prazo_auto": "2026-12-10",
             "prazo_gestor": "2026-12-20", "competencia_ids": comp}
    assert cliente.post("/api/rh/desempenho/ciclos", headers=h, json={**ciclo, "fim": "2026-01-01"}).status_code == 400
    r = cliente.post("/api/rh/desempenho/ciclos", headers=h, json=ciclo)
    assert r.status_code == 201 and r.json()["status"] == "rascunho", r.text
    cid = r.json()["id"]
    r = cliente.post(f"/api/rh/desempenho/ciclos/{cid}/abrir", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["criadas"] >= 2 and r.json()["ciclo"]["status"] == "aberto"
    assert cliente.post(f"/api/rh/desempenho/ciclos/{cid}/abrir", headers=h).status_code == 409
    outro = cliente.post("/api/rh/desempenho/ciclos", headers=h, json={**ciclo, "nome": "outro"}).json()
    assert cliente.post(f"/api/rh/desempenho/ciclos/{outro['id']}/abrir", headers=h).status_code == 409  # já há um aberto
    assert cliente.delete(f"/api/rh/desempenho/ciclos/{outro['id']}", headers=h).status_code == 200

    # autoavaliação do colaborador
    meu = cliente.get("/api/rh/eu/desempenho", headers=hu).json()
    av = meu["aberta"]
    assert av and av["status"] == "pendente_auto" and len(av["notas"]) == 2
    notas = [{"id": n["id"], "nota": 4, "comentario": "ok"} for n in av["notas"]]
    r = cliente.put(f"/api/rh/eu/desempenho/avaliacoes/{av['id']}/auto", headers=hu,
                    json={"notas": notas[:1], "enviar": True})
    assert r.status_code == 400  # falta nota
    r = cliente.put(f"/api/rh/eu/desempenho/avaliacoes/{av['id']}/auto", headers=hu,
                    json={"notas": notas, "comentario": "Foi um bom semestre", "enviar": True})
    assert r.status_code == 200 and r.json()["status"] == "pendente_gestor", r.text
    assert cliente.put(f"/api/rh/eu/desempenho/avaliacoes/{av['id']}/auto", headers=hu, json={"notas": notas}).status_code == 409

    # o colega comum não avalia; o RH põe o gestor como avaliador e ele avalia pelo Meu RH
    gest = {"notas": [{"id": n["id"], "nota": nota} for n, nota in zip(av["notas"], (5, 4), strict=True)],
            "pontos_fortes": "Dedicação", "comentario_gestor": "Parabéns", "concluir": False}
    assert cliente.put(f"/api/rh/eu/desempenho/avaliacoes/{av['id']}/gestor", headers=hg, json=gest).status_code == 403
    assert cliente.put(f"/api/rh/desempenho/avaliacoes/{av['id']}/avaliador", headers=h,
                       json={"avaliador_id": u["id"]}).status_code == 400
    r = cliente.put(f"/api/rh/desempenho/avaliacoes/{av['id']}/avaliador", headers=h, json={"avaliador_id": g["id"]})
    assert r.status_code == 200 and r.json()["avaliador_id"] == g["id"]
    assert any(a["id"] == av["id"] for a in cliente.get("/api/rh/eu/desempenho", headers=hg).json()["a_avaliar"])
    r = cliente.put(f"/api/rh/eu/desempenho/avaliacoes/{av['id']}/gestor", headers=hg, json=gest)
    assert r.status_code == 200 and r.json()["status"] == "pendente_gestor"
    # antes de concluir, o avaliado não vê as notas do gestor
    visto = cliente.get(f"/api/rh/eu/desempenho/avaliacoes/{av['id']}", headers=hu).json()
    assert visto["nota_final"] is None and all(n["nota_gestor"] is None for n in visto["notas"]) and visto["pontos_fortes"] is None
    r = cliente.put(f"/api/rh/eu/desempenho/avaliacoes/{av['id']}/gestor", headers=hg, json={**gest, "concluir": True})
    assert r.status_code == 200 and r.json()["status"] == "concluida" and float(r.json()["nota_final"]) == 4.5, r.text
    visto = cliente.get(f"/api/rh/eu/desempenho/avaliacoes/{av['id']}", headers=hu).json()
    assert float(visto["nota_final"]) == 4.5 and visto["pontos_fortes"] == "Dedicação"
    assert cliente.put(f"/api/rh/eu/desempenho/avaliacoes/{av['id']}/gestor", headers=hg, json=gest).status_code == 409
    assert cliente.get(f"/api/rh/eu/desempenho/avaliacoes/{av['id']}/pdf", headers=hu).content.startswith(b"%PDF")

    # metas e feedback
    r = cliente.post("/api/rh/eu/desempenho/metas", headers=hu, json={"titulo": "Pós em processo civil", "peso": 2})
    assert r.status_code == 201 and r.json()["ciclo_id"] == cid, r.text
    mid = r.json()["id"]
    assert cliente.post("/api/rh/eu/desempenho/metas", headers=hu, json={"titulo": "x", "usuario_id": g["id"]}).status_code == 403
    r = cliente.patch(f"/api/rh/eu/desempenho/metas/{mid}", headers=hu, json={"progresso": 100})
    assert r.json()["status"] == "concluida"
    assert cliente.patch(f"/api/rh/eu/desempenho/metas/{mid}", headers=hg, json={"progresso": 10}).status_code == 404
    r = cliente.post("/api/rh/eu/desempenho/feedbacks", headers=hg, json={"para_id": u["id"], "texto": "Ótima petição!"})
    assert r.status_code == 201
    assert cliente.post("/api/rh/eu/desempenho/feedbacks", headers=hg, json={"para_id": g["id"], "texto": "eu"}).status_code == 400
    meu = cliente.get("/api/rh/eu/desempenho", headers=hu).json()
    assert meu["feedbacks_recebidos"][0]["texto"] == "Ótima petição!" and meu["historico"][0]["id"] == av["id"]

    # visão do RH
    res = cliente.get("/api/rh/desempenho/resumo", headers=h).json()
    assert res["aberto"]["id"] == cid and res["aberto"]["concluidas"] >= 1 and res["ranking"]
    pessoa = cliente.get(f"/api/rh/desempenho/pessoa/{u['id']}", headers=h).json()
    assert pessoa["avaliacoes"] and pessoa["metas"] and pessoa["feedbacks"]
    r = cliente.get(f"/api/rh/desempenho/ciclos/{cid}/exportar", headers=h)
    assert load_workbook(io.BytesIO(r.content)).active.max_row >= 3
    r = cliente.post(f"/api/rh/desempenho/ciclos/{cid}/encerrar", headers=h)
    assert r.json()["status"] == "encerrado"
    assert cliente.put(f"/api/rh/desempenho/ciclos/{cid}", headers=h, json=ciclo).status_code == 409


def test_recrutamento(cliente):  # noqa: F811
    h = _login(cliente)
    pid = _perfil(cliente, h, "Só tarefas (recrutamento)", ["tarefas.ver"])
    _, hu, _ = _usuario_com_perfil(cliente, h, "colab.recrut@cfme.com.br", pid)
    assert cliente.get("/api/rh/recrutamento/vagas", headers=hu).status_code == 403

    r = cliente.post("/api/rh/recrutamento/vagas", headers=h, json={
        "titulo": "Advogado(a) trabalhista pleno", "descricao": "Atuação contenciosa", "modalidade": "hibrido",
        "salario_min": 6000, "salario_max": 8000, "exibir_salario": True})
    assert r.status_code == 201, r.text
    vaga = r.json()
    assert [e["nome"] for e in vaga["etapas"]][0] == "Triagem" and vaga["status"] == "rascunho"
    token = cliente.get("/api/rh/recrutamento/portal", headers=h).json()["token"]

    # rascunho não aparece no portal; aberta aparece (sem login)
    assert all(v["id"] != vaga["id"] for v in cliente.get("/api/public/vagas", params={"token": token}).json()["vagas"])
    assert cliente.post(f"/api/rh/recrutamento/vagas/{vaga['id']}/abrir", headers=h).json()["status"] == "aberta"
    portal = cliente.get("/api/public/vagas", params={"token": token}).json()
    pub = next(v for v in portal["vagas"] if v["id"] == vaga["id"])
    assert float(pub["salario_min"]) == 6000 and portal["escritorio"]
    assert cliente.get("/api/public/vagas", params={"token": "falso"}).status_code == 404
    assert cliente.get("/api/public/vagas", params={"token": _login(cliente)["Authorization"][7:]}).status_code == 404

    form = {"nome": "Maria Candidata", "email": "Maria.Cand@exemplo.com", "telefone": "11999990000", "consentimento": "true"}
    url = f"/api/public/vagas/{vaga['id']}/candidatar"
    assert cliente.post(url, params={"token": token}, data={**form, "consentimento": "false"},
                        files={"curriculo": ("cv.pdf", PDF, "application/pdf")}).status_code == 400
    assert cliente.post(url, params={"token": token}, data=form,
                        files={"curriculo": ("cv.txt", b"oi", "text/plain")}).status_code == 400
    r = cliente.post(url, params={"token": token}, data=form, files={"curriculo": ("cv.pdf", PDF, "application/pdf")})
    assert r.status_code == 201, r.text
    assert cliente.post(url, params={"token": token}, data=form,
                        files={"curriculo": ("cv.pdf", PDF, "application/pdf")}).status_code == 409
    # honeypot: finge que deu certo e não grava nada
    r = cliente.post(url, params={"token": token}, data={**form, "email": "robo@spam.com", "website": "x"},
                     files={"curriculo": ("cv.pdf", PDF, "application/pdf")})
    assert r.status_code == 201
    assert not cliente.get("/api/rh/recrutamento/candidatos", headers=h, params={"q": "robo@spam"}).json()

    funil = cliente.get(f"/api/rh/recrutamento/vagas/{vaga['id']}/funil", headers=h).json()
    k = funil["colunas"][0]["candidaturas"][0]
    assert k["nome"] == "Maria Candidata" and k["email"] == "maria.cand@exemplo.com"
    cand = cliente.get(f"/api/rh/recrutamento/candidatos/{k['candidato_id']}", headers=h).json()
    assert cand["tem_curriculo"] and cand["origem"] == "portal"
    assert cliente.get(f"/api/rh/recrutamento/candidatos/{k['candidato_id']}/curriculo", headers=h).content == PDF

    # mover, entrevista, avaliação, contratação
    etapa2 = funil["colunas"][1]["etapa"]["id"]
    r = cliente.post(f"/api/rh/recrutamento/candidaturas/{k['id']}/mover", headers=h, json={"etapa_id": etapa2})
    assert r.status_code == 200 and r.json()["etapa"] == "Entrevista RH"
    r = cliente.post(f"/api/rh/recrutamento/candidaturas/{k['id']}/entrevistas", headers=h,
                     json={"data_hora": "2099-05-10T14:00:00", "tipo": "rh", "local_ou_link": "Sala 2"})
    assert r.status_code == 201 and r.json()["entrevistas"][0]["tipo_rotulo"] == "RH"
    ent = r.json()["entrevistas"][0]["id"]
    r = cliente.put(f"/api/rh/recrutamento/entrevistas/{ent}", headers=h, json={"feedback": "Muito boa", "nota": 5})
    assert r.json()["entrevistas"][0]["realizada"]
    r = cliente.patch(f"/api/rh/recrutamento/candidaturas/{k['id']}", headers=h, json={"avaliacao_interna": 5})
    assert r.json()["avaliacao_interna"] == 5
    r = cliente.post(f"/api/rh/recrutamento/candidaturas/{k['id']}/contratar", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "aprovado" and r.json()["etapa"] == "Contratado"
    assert r.json()["novo_colaborador"]["email"] == "maria.cand@exemplo.com"
    assert len(r.json()["historico"]) >= 4
    assert cliente.post(f"/api/rh/recrutamento/candidaturas/{k['id']}/mover", headers=h,
                        json={"etapa_id": etapa2}).status_code == 409

    # cadastro pelo RH + banco de talentos; e-mail repetido é recusado
    r = cliente.post("/api/rh/recrutamento/candidatos", headers=h, data={"nome": "João Indicado", "email": "joao@ex.com",
                                                                         "origem": "indicacao", "vaga_id": str(vaga["id"])})
    assert r.status_code == 201 and r.json()["candidaturas"][0]["vaga_id"] == vaga["id"], r.text
    assert cliente.post("/api/rh/recrutamento/candidatos", headers=h,
                        data={"nome": "Outro", "email": "JOAO@ex.com"}).status_code == 409
    assert cliente.post("/api/rh/recrutamento/candidaturas", headers=h,
                        json={"vaga_id": vaga["id"], "candidato_id": r.json()["id"]}).status_code == 409
    # etapa com candidato não sai
    etapas = [{"id": e["id"], "nome": e["nome"]} for e in vaga["etapas"]]
    assert cliente.put(f"/api/rh/recrutamento/vagas/{vaga['id']}/etapas", headers=h, json=etapas[1:]).status_code == 409
    r = cliente.put(f"/api/rh/recrutamento/vagas/{vaga['id']}/etapas", headers=h, json=[*etapas, {"nome": "Integração"}])
    assert r.status_code == 200 and r.json()["etapas"][-1]["nome"] == "Integração"
    assert cliente.delete(f"/api/rh/recrutamento/vagas/{vaga['id']}", headers=h).status_code == 409

    res = cliente.get("/api/rh/recrutamento/resumo", headers=h).json()
    assert res["abertas"] >= 1
    r = cliente.get("/api/rh/recrutamento/exportar", headers=h)
    assert load_workbook(io.BytesIO(r.content)).active.max_row >= 3
    assert cliente.post(f"/api/rh/recrutamento/vagas/{vaga['id']}/encerrar", headers=h).json()["status"] == "encerrada"
    assert cliente.post(url, params={"token": token}, data={**form, "email": "tarde@ex.com"},
                        files={"curriculo": ("cv.pdf", PDF, "application/pdf")}).status_code == 404
