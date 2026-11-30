"""Equipamentos: inventário, catálogos, fotos, por pessoa, termo de responsabilidade (link público e Meu RH),
aviso ao financeiro, importação da planilha e permissões."""

import io
from datetime import date, timedelta

from openpyxl import Workbook
from PIL import Image

from app.modules.equipamentos import service
from app.modules.equipamentos import termo as svc_termo
from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)
from tests.test_perfis import _usuario_com_perfil


def _png() -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (40, 30), (30, 45, 107)).save(b, "PNG")
    return b.getvalue()


def _opcoes(c, h):
    r = c.get("/api/equipamentos/opcoes", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _cat(op, catalogo, nome):
    return next(i["id"] for i in op["catalogos"][catalogo] if i["nome"] == nome)


def test_migration_bate_com_os_models(cliente):  # noqa: F811
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    from app.core.db import Base, engine

    with engine.connect() as conn:
        dif = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    nossas = [d for d in dif if "eqp_" in repr(d)]
    assert nossas == [], nossas


def test_da_descricao_e_garantia():
    d = service.da_descricao('Dell Latitude 15 3550 (Core i5-1345U, RAM 16GB, SSD 512GB, tela 15,6")')
    assert d == {"processador": "Intel Core i5-1345U", "memoria_ram": "16 GB", "espaco_disco": "SSD 512 GB",
                 "tela": "15,6 polegadas"}
    assert service.da_descricao("Mouse sem fio") == {}
    hoje = date(2026, 11, 30)
    assert service.situacao_garantia(None, hoje) is None
    assert service.situacao_garantia(date(2026, 11, 1), hoje) == "vencida"
    assert service.situacao_garantia(date(2026, 12, 20), hoje) == "vencendo"
    assert service.situacao_garantia(date(2027, 6, 1), hoje) == "ok"


def test_cadastro_catalogos_lista_e_fotos(cliente):  # noqa: F811
    c, h = cliente, _login(cliente)
    op = _opcoes(c, h)
    assert {"Notebook", "Monitor"} <= {i["nome"] for i in op["catalogos"]["categoria"]}
    assert op["proximo_numero"]

    # catálogo: nome repetido (sem diferenciar acento/maiúscula) é recusado
    r = c.post("/api/equipamentos/catalogos", headers=h, json={"catalogo": "marca", "nome": "Positivo"})
    assert r.status_code == 201, r.text
    positivo = r.json()["id"]
    assert c.post("/api/equipamentos/catalogos", headers=h, json={"catalogo": "marca", "nome": "POSITIVO"}).status_code == 409

    # qualquer pessoa ativa da equipe (outros testes mexem no admin: e-mail, equipe MayaCorp, que some desta lista)
    eu = next(p for p in op["pessoas"] if p["ativo"])
    base = {"numero_item": "EQ-T-0001", "nome": "Notebook Latitude", "categoria_id": _cat(op, "categoria", "Notebook"),
            "marca_id": positivo, "modelo": "Latitude 3550 (Core i5-1345U, RAM 16GB, SSD 512GB)", "numero_serie": "ABC1234",
            "valor_pago": "5200.00", "pago_por": "escritorio", "usuario_id": eu["id"],
            "garantia_ate": (date.today() + timedelta(days=20)).isoformat()}
    r = c.post("/api/equipamentos", headers=h, json=base)
    assert r.status_code == 201, r.text
    nb = r.json()
    assert nb["marca_nome"] == "Positivo" and nb["usuario_nome"] and nb["garantia"] == "vencendo"
    # número repetido não entra
    assert c.post("/api/equipamentos", headers=h, json={**base, "nome": "Outro"}).status_code == 409
    # catálogo de outro tipo no campo errado é recusado
    assert c.post("/api/equipamentos", headers=h, json={"nome": "X", "tipo_id": positivo}).status_code == 400
    r = c.post("/api/equipamentos", headers=h, json={"numero_item": "EQ-T-0002", "nome": "Monitor 24\"", "valor_pago": "900",
                                                     "posse": "Fulano da planilha"})
    assert r.status_code == 201
    mon = r.json()
    assert c.get("/api/equipamentos/proximo-numero", headers=h).json()["numero"] == "EQ-T-0003"

    # marca em uso não é apagada: é desativada
    r = c.delete(f"/api/equipamentos/catalogos/{positivo}", headers=h)
    assert r.status_code == 200 and "desativado" in r.json()["mensagem"]

    # completar pela descrição: só preenche o que está vazio
    r = c.post(f"/api/equipamentos/{nb['id']}/completar", headers=h).json()
    assert set(r["feito"]) == {"processador", "memória", "disco"}
    assert r["equipamento"]["memoria_ram"] == "16 GB"
    assert c.post(f"/api/equipamentos/{mon['id']}/completar", headers=h).json()["feito"] == ["tela"]

    # lista: busca, filtros e totais
    r = c.get("/api/equipamentos", headers=h, params={"q": "EQ-T-"}).json()
    assert r["total"] == 2 and r["totais"]["valor"] in ("6100.00", "6100", 6100) and r["totais"]["sem_dono"] == 1
    r = c.get("/api/equipamentos", headers=h, params={"q": "EQ-T-", "sem_dono": True}).json()
    assert [i["id"] for i in r["itens"]] == [mon["id"]]
    r = c.get("/api/equipamentos", headers=h, params={"q": "EQ-T-", "garantia": "vencendo"}).json()
    assert [i["id"] for i in r["itens"]] == [nb["id"]]
    r = c.get("/api/equipamentos", headers=h, params={"q": "EQ-T-", "ordem": "-valor"}).json()
    assert [i["id"] for i in r["itens"]] == [nb["id"], mon["id"]]
    r = c.get("/api/equipamentos", headers=h, params={"usuario_id": eu["id"], "q": "abc1234"}).json()
    assert r["total"] == 1

    # fotos: várias, legenda, ordem, arquivo que não é imagem é recusado
    r = c.post(f"/api/equipamentos/{nb['id']}/fotos", headers=h,
               files=[("fotos", ("frente.png", _png(), "image/png")), ("fotos", ("etiqueta.jpg", _png(), "image/jpeg"))])
    assert r.status_code == 200, r.text
    fotos = r.json()["fotos"]
    assert len(fotos) == 2
    assert c.post(f"/api/equipamentos/{nb['id']}/fotos", headers=h,
                  files=[("fotos", ("x.txt", b"oi", "text/plain"))]).status_code == 400
    assert c.post(f"/api/equipamentos/{nb['id']}/fotos", headers=h,
                  files=[("fotos", ("falsa.jpg", b"nao sou imagem", "image/jpeg"))]).status_code == 400
    r = c.get(f"/api/equipamentos/fotos/{fotos[0]['id']}", headers=h)
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert c.put(f"/api/equipamentos/fotos/{fotos[1]['id']}", headers=h, json={"legenda": "Etiqueta"}).json()["legenda"] == "Etiqueta"
    r = c.post(f"/api/equipamentos/{nb['id']}/fotos/ordem", headers=h, json={"ids": [fotos[1]["id"], fotos[0]["id"]]})
    assert [f["id"] for f in r.json()["fotos"]] == [fotos[1]["id"], fotos[0]["id"]]
    assert c.delete(f"/api/equipamentos/fotos/{fotos[0]['id']}", headers=h).status_code == 200
    assert len(c.get(f"/api/equipamentos/{nb['id']}", headers=h).json()["fotos"]) == 1

    # excluir o item apaga as fotos junto
    assert c.delete(f"/api/equipamentos/{mon['id']}", headers=h).status_code == 200
    assert c.get(f"/api/equipamentos/{mon['id']}", headers=h).status_code == 404


def test_termo_link_publico_meu_rh_e_financeiro(cliente):  # noqa: F811
    c, h = cliente, _login(cliente)
    sem = c.post("/api/config/perfis", headers=h, json={"nome": "Sem equipamentos", "permissoes": ["tarefas.ver"]}).json()
    pessoa, hp, me = _usuario_com_perfil(c, h, "dono.equip@cfme.com.br", sem["id"])
    uid = pessoa["id"]
    op = _opcoes(c, h)
    ids = []
    for n, nome in ((1, "Notebook do termo"), (2, "Mouse do termo")):
        r = c.post("/api/equipamentos", headers=h, json={"numero_item": f"TRM-{n:03d}", "nome": nome, "usuario_id": uid,
                                                         "valor_pago": "100.50", "categoria_id": _cat(op, "categoria", "Mouse")})
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])

    linhas = {x["usuario_id"]: x for x in c.get("/api/equipamentos/pessoas", headers=h).json()["linhas"]}
    assert linhas[uid]["qtd"] == 2 and linhas[uid]["situacao"] == "sem"

    # gerar → rascunho (não conta como termo ainda); o segundo rascunho substitui o primeiro
    r = c.post(f"/api/equipamentos/pessoas/{uid}/termo", headers=h)
    assert r.status_code == 201, r.text
    r = c.post(f"/api/equipamentos/pessoas/{uid}/termo", headers=h)
    t = r.json()
    assert t["status"] == "rascunho" and t["qtd_itens"] == 2 and t["email_para"] == ["dono.equip@cfme.com.br"]
    assert "dono.equip" in t["texto"] and "{nome}" not in t["texto"]
    painel = c.get(f"/api/equipamentos/pessoas/{uid}", headers=h).json()
    assert painel["rascunho"]["id"] == t["id"] and painel["situacao"] == "sem" and painel["termos"] == []
    pdf = c.get(f"/api/equipamentos/termos/{t['id']}/pdf", headers=h)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"

    # enviar (SMTP não configurado nos testes: vai para a caixa de saída) → enviado, com link público
    r = c.post(f"/api/equipamentos/termos/{t['id']}/enviar", headers=h,
               json={"para": ["dono.equip@cfme.com.br"], "recado": "Confira, por favor."})
    assert r.status_code == 200, r.text
    enviado = r.json()
    assert enviado["status"] == "enviado" and enviado["link"]
    token = enviado["link"].rsplit("/", 1)[1]
    painel = c.get(f"/api/equipamentos/pessoas/{uid}", headers=h).json()
    assert painel["situacao"] == "enviado" and painel["envios"][0]["tipo"] == "termo" and painel["envios"][0]["sucesso"]
    assert c.post(f"/api/equipamentos/termos/{t['id']}/descartar", headers=h).status_code == 400

    # link público: sem login
    r = c.get("/api/public/termo-equipamento", params={"token": token})
    assert r.status_code == 200, r.text
    pub = r.json()
    assert pub["status"] == "enviado" and len(pub["itens"]) == 2 and pub["pessoa_nome"] == pessoa["nome"]
    assert c.get("/api/public/termo-equipamento", params={"token": token + "x"}).status_code == 404
    assert c.get("/api/public/termo-equipamento/pdf", params={"token": token}).content[:4] == b"%PDF"
    assert c.post("/api/public/termo-equipamento/aceitar", params={"token": token},
                  json={"nome": "Dono", "concordo": False}).status_code == 400
    r = c.post("/api/public/termo-equipamento/aceitar", params={"token": token},
               json={"nome": "Dono do Equipamento", "concordo": True}, headers={"X-Forwarded-For": "200.1.2.3"})
    assert r.status_code == 200 and r.json()["status"] == "aceito"
    assert c.post("/api/public/termo-equipamento/aceitar", params={"token": token},
                  json={"nome": "De novo", "concordo": True}).status_code == 400  # aceito não muda mais
    det = c.get(f"/api/equipamentos/termos/{t['id']}", headers=h).json()
    assert det["aceito_ip"] == "200.1.2.3" and det["aceito_via"] == "link" and det["aceito_nome"] == "Dono do Equipamento"
    assert c.get(f"/api/equipamentos/pessoas/{uid}", headers=h).json()["situacao"] == "aceito"

    # a lista mudou depois do termo
    c.put(f"/api/equipamentos/{ids[1]}", headers=h, json={"numero_item": "TRM-002", "nome": "Mouse do termo",
                                                           "usuario_id": None, "posse": "Estoque"})
    assert c.get(f"/api/equipamentos/pessoas/{uid}", headers=h).json()["situacao"] == "mudou"

    # Meu RH: a pessoa vê só os dela e responde pelo sistema (sem permissão de equipamentos)
    assert c.get("/api/equipamentos", headers=hp).status_code == 403
    novo = c.post(f"/api/equipamentos/pessoas/{uid}/termo", headers=h).json()
    c.post(f"/api/equipamentos/termos/{novo['id']}/enviar", headers=h, json={"para": ["dono.equip@cfme.com.br"]})
    meu = c.get("/api/rh/eu/equipamentos", headers=hp).json()
    assert [i["id"] for i in meu["itens"]] == [ids[0]] and meu["pendente"]["id"] == novo["id"]
    assert c.post(f"/api/rh/eu/equipamentos/termos/{novo['id']}/recusar", headers=hp, json={}).status_code == 400
    r = c.post(f"/api/rh/eu/equipamentos/termos/{novo['id']}/recusar", headers=hp,
               json={"observacao": "Falta o carregador na lista."})
    assert r.status_code == 200 and r.json()["status"] == "recusado" and r.json()["aceito_via"] == "sistema"
    assert c.get(f"/api/equipamentos/pessoas/{uid}", headers=h).json()["situacao"] == "recusado"
    # termo de outra pessoa não aparece no Meu RH
    assert c.get(f"/api/rh/eu/equipamentos/termos/{novo['id']}/pdf", headers=h).status_code == 404
    assert c.get(f"/api/rh/eu/equipamentos/termos/{novo['id']}/pdf", headers=hp).status_code == 200

    # aviso ao financeiro: prévia com os e-mails da configuração e histórico do envio
    cfg = c.put("/api/equipamentos/config", headers=h, json={"texto_termo": "Eu, {nome}, recebi. {cidade}, {data}.",
                                                             "emails_financeiro": ["fin@cfme.com.br", "x"]}).json()
    assert cfg["emails_financeiro"] == ["fin@cfme.com.br"] and cfg["personalizado"]
    prev = c.get(f"/api/equipamentos/pessoas/{uid}/aviso-financeiro", headers=h).json()
    assert prev["para"] == ["fin@cfme.com.br"] and prev["qtd"] == 1 and "Notebook do termo" in prev["corpo"]
    r = c.post(f"/api/equipamentos/pessoas/{uid}/aviso-financeiro", headers=h, json={"para": prev["para"]})
    assert r.status_code == 200 and r.json()["tipo"] == "financeiro"
    novo = c.post(f"/api/equipamentos/pessoas/{uid}/termo", headers=h).json()
    assert novo["texto"].startswith(f"Eu, {pessoa['nome']}, recebi.")
    # texto vazio é recusado; restaurar = mandar o padrão
    assert c.put("/api/equipamentos/config", headers=h, json={"texto_termo": "  "}).status_code == 400
    assert not c.put("/api/equipamentos/config", headers=h,
                     json={"texto_termo": svc_termo.TEXTO_PADRAO, "emails_financeiro": []}).json()["personalizado"]


def test_importar_planilha_com_previa(cliente):  # noqa: F811
    c, h = cliente, _login(cliente)
    perfis = {p["nome"]: p for p in c.get("/api/config/perfis", headers=h).json()}
    pessoa, _, _ = _usuario_com_perfil(c, h, "zuleica.importa@cfme.com.br", perfis["Visualizador"]["id"])
    assert c.patch(f"/api/config/usuarios/{pessoa['id']}", headers=h, json={"nome": "Zuleica Importação"}).status_code == 200

    wb = Workbook()
    ws = wb.active
    ws.title = "Ativos imobilizados"
    ws.append(["Controle de ativos"])
    ws.append(["Nº do Item", "Tipo do Item", "Categoria", "Marca", "Modelo", "Data da compra", "Local da compra",
               "Valor pago", "Pago por", "Telefone", "Status do item", "Posse do item"])
    ws.append(["IMP-0001", "Computador", "Notebook", "Lenovo", "ThinkPad E14", "15/03/2024", "Kabum", 4500.5,
               "Escritório", "", "Em uso", "Zuleica"])
    ws.append(["IMP-0002", "Periférico", "Headset", "Jabra Nova", "Evolve 20", date(2024, 4, 1), "", "R$ 350,00",
               "Sócio", "", "Em uso", "Pessoa de Fora"])
    ws.append(["TOTAL", "", "", "", "", "", "", 4850.5])
    arq = io.BytesIO()
    wb.save(arq)
    conteudo = arq.getvalue()
    xlsx = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    r = c.post("/api/equipamentos/importar", headers=h, files={"arquivo": ("ativos.xlsx", conteudo, xlsx)})
    assert r.status_code == 200, r.text
    prev = r.json()
    assert prev["qtd"] == 2 and prev["novos"] == 2 and prev["vinculados"] == 1 and prev["gravados"] == 0
    assert prev["nao_vinculados"] == ["Pessoa de Fora"]
    assert c.get("/api/equipamentos", headers=h, params={"q": "IMP-"}).json()["total"] == 0  # a prévia não grava
    marcas = {i["nome"] for i in _opcoes(c, h)["catalogos"]["marca"]}
    assert "Jabra Nova" not in marcas

    r = c.post("/api/equipamentos/importar", headers=h, files={"arquivo": ("ativos.xlsx", conteudo, xlsx)},
               data={"gravar": "true"})
    assert r.status_code == 200 and r.json()["gravados"] == 2
    itens = {i["numero_item"]: i for i in c.get("/api/equipamentos", headers=h, params={"q": "IMP-"}).json()["itens"]}
    assert itens["IMP-0001"]["usuario_id"] == pessoa["id"] and itens["IMP-0001"]["valor_pago"] == "4500.50"
    assert itens["IMP-0001"]["data_compra"] == "2024-03-15" and itens["IMP-0001"]["pago_por"] == "escritorio"
    assert itens["IMP-0002"]["posse"] == "Pessoa de Fora" and itens["IMP-0002"]["marca_nome"] == "Jabra Nova"
    assert itens["IMP-0002"]["valor_pago"] == "350.00" and itens["IMP-0002"]["pago_por"] == "socio"

    # de novo: atualiza, não duplica
    r = c.post("/api/equipamentos/importar", headers=h, files={"arquivo": ("ativos.xlsx", conteudo, xlsx)})
    assert r.json()["atualizados"] == 2 and r.json()["novos"] == 0
    c.post("/api/equipamentos/importar", headers=h, files={"arquivo": ("ativos.xlsx", conteudo, xlsx)}, data={"gravar": "true"})
    assert c.get("/api/equipamentos", headers=h, params={"q": "IMP-"}).json()["total"] == 2

    assert c.post("/api/equipamentos/importar", headers=h, files={"arquivo": ("a.csv", b"x", "text/csv")}).status_code == 400


def test_permissoes(cliente):  # noqa: F811
    c, h = cliente, _login(cliente)
    r = c.post("/api/config/perfis", headers=h, json={"nome": "Só ver equipamentos", "permissoes": ["equipamentos.ver"]})
    assert r.status_code == 201, r.text
    _, hv, _ = _usuario_com_perfil(c, h, "ver.equip@cfme.com.br", r.json()["id"])
    assert c.get("/api/equipamentos", headers=hv).status_code == 200
    assert c.get("/api/equipamentos/pessoas", headers=hv).status_code == 200
    assert c.post("/api/equipamentos", headers=hv, json={"nome": "Não pode"}).status_code == 403
    eid = c.post("/api/equipamentos", headers=h, json={"nome": "Cadeira"}).json()["id"]
    assert c.delete(f"/api/equipamentos/{eid}", headers=hv).status_code == 403
    assert c.put("/api/equipamentos/config", headers=hv, json={"texto_termo": "x"}).status_code == 403
    assert c.get("/api/rh/eu/equipamentos", headers=hv).status_code == 200  # Meu RH é livre
    assert c.get("/api/equipamentos").status_code == 401
