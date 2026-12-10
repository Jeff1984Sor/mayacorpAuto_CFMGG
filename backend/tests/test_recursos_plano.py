"""O plano manda: cada recurso do plano libera o módulo (menu e servidor), com exceções por cliente na ficha do admin.

Um banco por escritório (controle próprio do teste). A instalação de banco único e o admin da MayaCorp têm tudo; os
escritórios que já existiam quando o recurso entrou ficam com "Liberar todos" ligado pela migration.
"""

import tempfile
from pathlib import Path

import pytest
from sqlalchemy import select, text

from app.core import tenancy
from app.core.permissoes import RECURSO_FORA_DO_PLANO, recurso_da_rota
from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)

SENHA = "Recurso@2026x"


def test_mapa_rota_recurso():
    assert recurso_da_rota("/api/crm/prospects") == "crm"
    assert recurso_da_rota("/api/rh/eu") == "rh"
    assert recurso_da_rota("/api/rh/eu/recibos") == "rh"
    assert recurso_da_rota("/api/rh/eu/equipamentos") == "equipamentos"
    assert recurso_da_rota("/api/rh/eu/ferias") == "rh_ferias"
    assert recurso_da_rota("/api/rh/eu/ponto/bater") == "rh_ponto"
    assert recurso_da_rota("/api/rh/eu/treinamentos/cursos/1") == "rh_talentos"
    assert recurso_da_rota("/api/rh/ferias") == "rh_ferias"
    assert recurso_da_rota("/api/rh/recrutamento/vagas") == "rh_talentos"
    assert recurso_da_rota("/api/rh/colaboradores") == "rh"
    assert recurso_da_rota("/api/equipamentos") == "equipamentos"
    assert recurso_da_rota("/api/public/vagas/3") == "rh_talentos"
    assert recurso_da_rota("/api/public/termo-equipamento") == "equipamentos"
    assert recurso_da_rota("/api/boletos/convenios") == "boletos"
    assert recurso_da_rota("/api/relatorios/catalogo") == "relatorios"
    assert recurso_da_rota("/api/financeiro/comissoes") == "comissoes"
    assert recurso_da_rota("/api/config/usuarios/7/comissoes") == "comissoes"
    assert recurso_da_rota("/api/config/usuarios/comissoes/alvos") == "comissoes"
    assert recurso_da_rota("/api/financeiro/conciliacao/3") == "conciliacao"
    assert recurso_da_rota("/api/mcp") == "claude"
    assert recurso_da_rota("/api/mcp/oauth/token") == "claude"
    # a base (gestão e partes) nunca é bloqueada
    for base in ("/api/nfse/tomadores", "/api/faturamento/casos", "/api/pessoas", "/api/financeiro/contas",
                 "/api/config/usuarios", "/api/config/usuarios/7", "/api/auth/me", "/api/meu-plano", "/api/hub/automacoes",
                 "/api/faturamento/crm", "/api/public/identidade"):
        assert recurso_da_rota(base) is None, base


def test_banco_unico_tem_tudo(cliente):  # noqa: F811
    """Sem o banco de controle (a suíte inteira roda assim) nada muda: tudo liberado."""
    assert not tenancy.multi()
    h = _login(cliente)
    assert cliente.get("/api/auth/me", headers=h).json()["recursos"] is None
    assert cliente.get("/api/crm/prospects", headers=h).status_code == 200


@pytest.fixture(scope="module")
def multi(cliente):  # noqa: F811
    from alembic.config import Config

    from alembic import command
    from app.controle import models, planos, service
    from app.core.config import BASE_DIR

    pasta = Path(tempfile.mkdtemp(prefix="mayajus-recursos-"))
    tenancy.forcar_controle(f"sqlite:///{(pasta / 'controle.db').as_posix()}")
    models._fabrica = None
    service.limpar_cache()
    # um escritório que já existia antes dos recursos valerem: a migration liga "Liberar todos" para ele
    cfg = Config(str(BASE_DIR / "alembic_controle.ini"))
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "d8f1b3a5c279")
    with models.engine_controle().begin() as conn:
        conn.execute(text("INSERT INTO cliente (slug, nome, banco, status, criado_em, tipo) "
                          "VALUES ('antigo', 'Escritório Antigo', 'mayajus_antigo_rec', 'ativo', '2026-01-01 00:00:00', "
                          "'escritorio')"))
    service.migrar_controle()
    assert service.registrar_principal_se_faltar() == "cfme"
    with models.SessaoControle() as db:
        solo = db.scalar(select(models.Plano).where(models.Plano.nome == "Solo"))
        assert "crm" not in solo.recursos and "relatorios" in solo.recursos
        solo_id = solo.id
    service.provisionar("rec-solo", "Solo Advogados", admin_nome="Rita", admin_email="rita@solo.adv.br",
                        admin_senha=SENHA, dominios=["app.solo.adv.br"], plano_id=solo_id)
    service.provisionar("mayacorp-rec", "MayaCorp", admin_nome="Jefferson", admin_email="jeff@rec.mayacorp.com.br",
                        dominios=["admin.rec.test"], tipo="mayacorp", admin_login="jeffrec", admin_senha=SENHA)
    assert planos.RECURSOS_BASE == ("gestao", "partes")
    yield cliente
    tenancy.forcar_controle(None)
    models._fabrica = None
    service.limpar_cache()


def _entrar(c, email, senha=SENHA):
    r = c.post("/api/auth/login", json={"email": email, "senha": senha})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def _id(c, adm, slug):
    from app.controle import models

    with models.SessaoControle() as db:
        return db.scalar(select(models.Cliente.id).where(models.Cliente.slug == slug))


def test_existentes_migrados_com_tudo(multi):
    from app.controle import models, service

    with models.SessaoControle() as db:
        antigo = db.scalar(select(models.Cliente).where(models.Cliente.slug == "antigo"))
        assert antigo.recursos_todos is True
        novo = db.scalar(select(models.Cliente).where(models.Cliente.slug == "rec-solo"))
        assert novo.recursos_todos is False  # cliente novo segue o plano
    assert service.recursos_do("antigo") is None
    # o escritório do banco principal (CFME) também nasce com tudo
    assert multi.get("/api/auth/me", headers=_login(multi)).json()["recursos"] is None
    assert multi.get("/api/crm/prospects", headers=_login(multi)).status_code == 200


def test_escritorio_novo_segue_o_plano(multi):
    c = multi
    rita = _entrar(c, "rita@solo.adv.br")
    rec = c.get("/api/auth/me", headers=rita).json()["recursos"]
    assert set(rec) == {"gestao", "partes", "relatorios", "claude"}
    r = c.get("/api/crm/prospects", headers=rita)
    assert r.status_code == 403
    assert r.json() == {"detail": "Este recurso não está incluído no plano do escritório.",
                        "codigo": RECURSO_FORA_DO_PLANO, "recurso": "crm"}
    for rota in ("/api/rh/eu", "/api/rh/colaboradores", "/api/equipamentos", "/api/boletos", "/api/financeiro/comissoes",
                 "/api/financeiro/conciliacao", "/api/rh/eu/ponto"):
        r = c.get(rota, headers=rita)
        assert r.status_code == 403 and r.json()["codigo"] == RECURSO_FORA_DO_PLANO, rota
    # rotas da base nunca são bloqueadas
    for rota in ("/api/nfse/tomadores", "/api/faturamento/casos", "/api/pessoas", "/api/financeiro/contas",
                 "/api/relatorios/catalogo"):
        assert c.get(rota, headers=rita).status_code == 200, rota
    # rota pública do escritório sem o recurso: 404 (o candidato não vê "plano")
    r = c.get("/api/public/vagas", headers={"Host": "app.solo.adv.br"})
    assert r.status_code == 404 and r.json()["codigo"] == RECURSO_FORA_DO_PLANO
    # rotinas do worker de módulo fora do plano não rodam
    from app.controle import service

    with tenancy.usando(service.por_slug("rec-solo")):
        assert not tenancy.tem_recurso("rh") and tenancy.tem_recurso("relatorios") and tenancy.tem_recurso("gestao")


def test_excecoes_na_ficha_do_cliente(multi):
    c = multi
    adm = _entrar(c, "jeff@rec.mayacorp.com.br")
    rita = _entrar(c, "rita@solo.adv.br")
    cid = _id(c, adm, "rec-solo")
    r = c.get(f"/api/admin/clientes/{cid}/recursos", headers=adm)
    assert r.status_code == 200, r.text
    ficha = r.json()
    assert ficha["plano"] == "Solo" and ficha["todos"] is False
    cat = {x["chave"]: x for x in ficha["catalogo"]}
    assert cat["gestao"]["base"] and cat["gestao"]["liberado"]
    assert cat["relatorios"]["no_plano"] and not cat["crm"]["no_plano"] and not cat["crm"]["liberado"]
    # nos escritórios o admin nem existe
    assert c.get(f"/api/admin/clientes/{cid}/recursos", headers=rita).status_code == 404

    # liberar só para ele
    r = c.put(f"/api/admin/clientes/{cid}/recursos", headers=adm, json={"extras": ["crm", "gestao"], "retirados": []})
    assert r.status_code == 200, r.text
    assert r.json()["extras"] == ["crm"]  # a base não é exceção
    assert "crm" in c.get("/api/auth/me", headers=rita).json()["recursos"]
    assert c.get("/api/crm/prospects", headers=rita).status_code == 200

    # retirar um recurso do plano só dele (a base nunca sai)
    r = c.put(f"/api/admin/clientes/{cid}/recursos", headers=adm,
              json={"extras": ["crm"], "retirados": ["relatorios", "gestao"]})
    assert r.status_code == 200 and r.json()["retirados"] == ["relatorios"], r.text
    r = c.get("/api/relatorios/catalogo", headers=rita)
    assert r.status_code == 403 and r.json()["recurso"] == "relatorios"
    assert c.get("/api/faturamento/casos", headers=rita).status_code == 200
    assert c.put(f"/api/admin/clientes/{cid}/recursos", headers=adm,
                 json={"extras": ["inventado"]}).status_code == 400

    # "Liberar todos os recursos (ignorar o plano)"
    r = c.put(f"/api/admin/clientes/{cid}/recursos", headers=adm, json={"todos": True, "extras": ["crm"],
                                                                         "retirados": ["relatorios"]})
    assert r.status_code == 200 and r.json()["efetivos"] is None
    assert c.get("/api/auth/me", headers=rita).json()["recursos"] is None
    assert c.get("/api/relatorios/catalogo", headers=rita).status_code == 200
    assert c.get("/api/rh/colaboradores", headers=rita).status_code != 403

    # auditado no banco do admin
    from app.core.db import SessionLocal
    from app.core.models import Auditoria

    with tenancy.usando(tenancy.Escritorio(slug="mayacorp-rec", banco="mayajus_mayacorp_rec", mayacorp=True)), \
            SessionLocal() as db:
        acoes = list(db.scalars(select(Auditoria).where(Auditoria.acao == "admin.cliente.recursos")))
        assert len(acoes) == 3 and "todos liberados" in acoes[-1].descricao

    # volta a seguir o plano
    r = c.put(f"/api/admin/clientes/{cid}/recursos", headers=adm, json={})
    assert r.status_code == 200 and "crm" not in r.json()["efetivos"]
    assert c.get("/api/crm/prospects", headers=rita).status_code == 403


def test_plano_alterado_vale_na_hora(multi):
    c = multi
    adm = _entrar(c, "jeff@rec.mayacorp.com.br")
    rita = _entrar(c, "rita@solo.adv.br")
    solo = next(p for p in c.get("/api/admin/planos", headers=adm).json() if p["nome"] == "Solo")
    corpo = {k: solo[k] for k in ("nome", "preco_mensal", "preco_anual", "usuarios", "notas_mes", "preco_nota_excedente",
                                  "preco_usuario_adicional", "ativo", "ordem")}
    r = c.put(f"/api/admin/planos/{solo['id']}", headers=adm, json={**corpo, "recursos": [*solo["recursos"], "crm"]})
    assert r.status_code == 200, r.text
    assert c.get("/api/crm/prospects", headers=rita).status_code == 200
    c.put(f"/api/admin/planos/{solo['id']}", headers=adm, json={**corpo, "recursos": solo["recursos"]})
    assert c.get("/api/crm/prospects", headers=rita).status_code == 403


def test_painel_mayacorp_tem_tudo(multi):
    c = multi
    adm = _entrar(c, "jeff@rec.mayacorp.com.br")
    me = c.get("/api/auth/me", headers=adm).json()
    assert me["painel_mayacorp"] is True and me["recursos"] is None
    assert c.get("/api/crm/prospects", headers=adm).status_code == 200
