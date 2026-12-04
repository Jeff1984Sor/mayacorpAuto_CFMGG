"""Revisão de fatura: histórico de versões (original, edições agrupadas, restaurar, aprovada, reconstruída, permissão)."""

from datetime import timedelta

from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)


def _preparar(c, h, sufixo: str):
    cli = c.post("/api/nfse/tomadores", headers=h, json={
        "tipo": "PJ", "nome": f"Cliente Versões {sufixo}", "cidade": "São Paulo", "uf": "SP", "tipo_logradouro": "R",
        "logradouro": "RUA AUGUSTA", "numero": "100", "bairro": "CONSOLACAO", "cep": "01305000",
        "emails": [f"versoes{sufixo}@cliente.com.br"]}).json()
    contrato = c.post("/api/faturamento/contratos", headers=h, json={"tomador_id": cli["id"], "nome": f"Versões {sufixo}"})
    assert contrato.status_code == 201, contrato.text
    contrato = contrato.json()
    caso = c.post(f"/api/faturamento/contratos/{contrato['id']}/casos", headers=h, json={"titulo": "Consultoria"}).json()
    c.post(f"/api/faturamento/contratos/{contrato['id']}/regras", headers=h, json={
        "tipo": "recorrente", "descricao": "Mensalidade", "valor": "1000.00", "frequencia": "mensal",
        "data_inicio": "2026-03-01", "termino": "sem"})
    params = {"de": "2026-03-01", "ate": "2026-04-30", "cliente_ids": [cli["id"]]}
    itens = c.get("/api/faturamento/itens-a-faturar", headers=h, params=params).json()["clientes"][0]["contratos"][0]["itens"]
    itens.sort(key=lambda i: i["data"])
    r = c.post("/api/faturamento/revisoes", headers=h, json={"aba": "honorarios", **params, "chaves": [itens[0]["chave"]]})
    assert r.status_code == 201, r.text
    return r.json()[0]["id"], itens, caso


def _envelhecer(rid: int, minutos: int = 30):
    """Simula a pausa: a última versão foi atualizada há `minutos`."""
    from sqlalchemy import select

    from app.core.db import SessionLocal
    from app.modules.faturamento.models import RevisaoVersao

    with SessionLocal() as db:
        v = db.scalars(select(RevisaoVersao).where(RevisaoVersao.revisao_id == rid)
                       .order_by(RevisaoVersao.numero.desc())).first()
        v.atualizado_em = v.atualizado_em - timedelta(minutes=minutos)
        db.commit()


def test_versoes_da_revisao(cliente):  # noqa: F811
    h = _login(cliente)
    rid, itens, caso = _preparar(cliente, h, "V1")

    # original gravada ao criar
    vs = cliente.get(f"/api/faturamento/revisoes/{rid}/versoes", headers=h).json()
    assert [(v["numero"], v["tipo"], v["total"]) for v in vs] == [(1, "original", "1000.00")]
    assert vs[0]["atual"] and not vs[0]["reconstruida"]

    # editar texto e valor em seguida = uma versão só (agrupada)
    rev = cliente.get(f"/api/faturamento/revisoes/{rid}", headers=h).json()
    item = rev["itens"][0]
    cliente.patch(f"/api/faturamento/revisoes/{rid}/itens/{item['id']}", headers=h, json={"descricao": "Mensalidade de março"})
    cliente.patch(f"/api/faturamento/revisoes/{rid}/itens/{item['id']}", headers=h, json={"valor": "900.00"})
    vs = cliente.get(f"/api/faturamento/revisoes/{rid}/versoes", headers=h).json()
    assert [v["numero"] for v in vs] == [2, 1]
    assert vs[0]["tipo"] == "edicao" and vs[0]["total"] == "900.00" and len(vs[0]["resumo"]) == 2

    # mudar algo que não altera itens nem observação (responsável) não cria versão
    cliente.patch(f"/api/faturamento/revisoes/{rid}", headers=h, json={"nota_interna": "conferir com o sócio"})
    assert len(cliente.get(f"/api/faturamento/revisoes/{rid}/versoes", headers=h).json()) == 2

    # depois de uma pausa maior que a janela: versão nova (lançamento avulso + observação + parcela de abril)
    _envelhecer(rid)
    cliente.post(f"/api/faturamento/revisoes/{rid}/lancamentos", headers=h, json={
        "data": "2026-03-20", "descricao": "Ajuste acordado", "valor": "50.00"})
    cliente.patch(f"/api/faturamento/revisoes/{rid}", headers=h, json={"observacao": "Pagamento por PIX"})
    cliente.post(f"/api/faturamento/revisoes/{rid}/incluir", headers=h, json={"chaves": [itens[1]["chave"]]})
    vs = cliente.get(f"/api/faturamento/revisoes/{rid}/versoes", headers=h).json()
    assert [v["numero"] for v in vs] == [3, 2, 1] and vs[0]["total"] == "1950.00"

    # consultar a versão 3 em relação à original: novo, alterado; e a original continua como era
    v3 = cliente.get(f"/api/faturamento/revisoes/{rid}/versoes/3", headers=h, params={"comparar": "original"}).json()
    assert v3["comparada_com"] == 1 and v3["observacao"] == "Pagamento por PIX" and v3["pode_restaurar"] is False
    por_chave = {i["chave"]: i for i in v3["itens"]}
    marco = por_chave[itens[0]["chave"]]
    assert marco["mudanca"] == "alterado" and set(marco["campos"]) == {"descricao", "valor"}
    assert marco["anterior"]["valor"] == "1000.00"
    assert por_chave[itens[1]["chave"]]["mudanca"] == "novo"
    assert sum(1 for i in v3["itens"] if i["mudanca"] == "novo") == 2
    v1 = cliente.get(f"/api/faturamento/revisoes/{rid}/versoes/1", headers=h).json()
    assert [(i["descricao"], i["valor"]) for i in v1["itens"]] == [(itens[0]["descricao"], "1000.00")]
    assert v1["pode_restaurar"] is True

    # excluir um item vira "excluido" na comparação com a anterior
    _envelhecer(rid)
    rev = cliente.get(f"/api/faturamento/revisoes/{rid}", headers=h).json()
    abril = next(i for i in rev["itens"] if i["chave"] == itens[1]["chave"])
    cliente.delete(f"/api/faturamento/revisoes/{rid}/itens/{abril['id']}", headers=h)
    v4 = cliente.get(f"/api/faturamento/revisoes/{rid}/versoes/4", headers=h).json()
    assert next(i for i in v4["itens"] if i["chave"] == itens[1]["chave"])["mudanca"] == "excluido"

    # permissão: quem só vê revisões consulta o histórico, mas não restaura
    perfil = cliente.post("/api/config/perfis", headers=h, json={"nome": "Só revisões (versões)",
                                                                 "permissoes": ["revisoes.ver"]}).json()
    r = cliente.post("/api/config/usuarios", headers=h, json={
        "nome": "Leitor versões", "email": "leitor.versoes@cfme.com.br", "perfil": "operador",
        "senha": "Senha@Forte2026", "perfil_acesso_id": perfil["id"]})
    assert r.status_code == 200, r.text
    lg = cliente.post("/api/auth/login", json={"email": "leitor.versoes@cfme.com.br", "senha": "Senha@Forte2026"}).json()
    hl = {"Authorization": "Bearer " + lg["access_token"]}
    assert cliente.get(f"/api/faturamento/revisoes/{rid}/versoes", headers=hl).status_code == 200
    assert cliente.get(f"/api/faturamento/revisoes/{rid}/versoes/1", headers=hl).status_code == 200
    assert cliente.post(f"/api/faturamento/revisoes/{rid}/versoes/1/restaurar", headers=hl).status_code == 403

    # restaurar a original: avulso e abril saem, março volta ao texto e valor de origem; vira versão nova
    r = cliente.post(f"/api/faturamento/revisoes/{rid}/versoes/1/restaurar", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["versao"] == 5 and r.json()["avisos"] == []
    rev = cliente.get(f"/api/faturamento/revisoes/{rid}", headers=h).json()
    ativos = [i for i in rev["itens"] if not i["excluido"]]
    assert rev["total"] == "1000.00" and rev["observacao"] is None
    assert [(i["descricao"], i["valor"]) for i in ativos] == [(itens[0]["descricao"], "1000.00")]
    vs = cliente.get(f"/api/faturamento/revisoes/{rid}/versoes", headers=h).json()
    assert vs[0]["tipo"] == "restaurada" and vs[0]["numero"] == 5
    # restaurar de novo a mesma: nada muda, nenhuma versão
    r = cliente.post(f"/api/faturamento/revisoes/{rid}/versoes/1/restaurar", headers=h).json()
    assert r["versao"] is None

    # a edição logo depois de restaurar abre versão nova (não entra na restaurada)
    cliente.patch(f"/api/faturamento/revisoes/{rid}/itens/{item['id']}", headers=h, json={"valor": "1100.00"})
    assert cliente.get(f"/api/faturamento/revisoes/{rid}/versoes", headers=h).json()[0]["numero"] == 6

    # aprovar grava a versão "aprovada" ligada à fatura; depois disso só consulta
    r = cliente.post(f"/api/faturamento/revisoes/{rid}/aprovar", headers=h)
    assert r.status_code == 200, r.text
    fatura_id = r.json()["fatura_id"]
    vs = cliente.get(f"/api/faturamento/revisoes/{rid}/versoes", headers=h).json()
    assert vs[0]["tipo"] == "aprovada" and vs[0]["fatura_id"] == fatura_id and vs[0]["fatura_codigo"].startswith("NH ")
    assert vs[0]["total"] == "1100.00" and vs[-1]["tipo"] == "original"
    v1 = cliente.get(f"/api/faturamento/revisoes/{rid}/versoes/1", headers=h).json()
    assert v1["pode_restaurar"] is False and v1["itens"][0]["valor"] == "1000.00"
    assert cliente.post(f"/api/faturamento/revisoes/{rid}/versoes/1/restaurar", headers=h).status_code == 400
    # o card da fatura no Fluxo leva ao histórico da revisão
    fluxo = cliente.get("/api/faturamento/fluxo", headers=h, params={"de": "2020-01-01", "ate": "2030-12-31"}).json()
    card = next(c for col in fluxo["colunas"].values() for c in col["cards"] if c["tipo"] == "fatura" and c["id"] == fatura_id)
    assert card["revisao_id"] == rid


def test_restaurar_respeita_item_que_foi_para_outra_revisao(cliente):  # noqa: F811
    h = _login(cliente)
    rid, itens, _ = _preparar(cliente, h, "V2")
    rev = cliente.get(f"/api/faturamento/revisoes/{rid}", headers=h).json()
    marco = rev["itens"][0]
    cliente.delete(f"/api/faturamento/revisoes/{rid}/itens/{marco['id']}", headers=h)  # volta para Itens a faturar
    params = {"de": "2026-03-01", "ate": "2026-04-30", "cliente_ids": [rev["tomador_id"]]}
    r = cliente.post("/api/faturamento/revisoes", headers=h, json={"aba": "honorarios", **params, "chaves": [itens[0]["chave"]]})
    assert r.status_code == 201, r.text
    r = cliente.post(f"/api/faturamento/revisoes/{rid}/versoes/1/restaurar", headers=h).json()
    assert r["versao"] is None and len(r["avisos"]) == 1 and "outra revisão" in r["avisos"][0]
    rev = cliente.get(f"/api/faturamento/revisoes/{rid}", headers=h).json()
    assert all(i["excluido"] for i in rev["itens"])


def test_revisao_antiga_ganha_original_reconstruida(cliente):  # noqa: F811
    from sqlalchemy import delete

    from app.core.db import SessionLocal
    from app.modules.faturamento.models import RevisaoVersao

    h = _login(cliente)
    rid, _, _ = _preparar(cliente, h, "V3")
    item = cliente.get(f"/api/faturamento/revisoes/{rid}", headers=h).json()["itens"][0]
    cliente.patch(f"/api/faturamento/revisoes/{rid}/itens/{item['id']}", headers=h, json={"valor": "800.00"})
    with SessionLocal() as db:  # como se a revisão fosse de antes do histórico
        db.execute(delete(RevisaoVersao).where(RevisaoVersao.revisao_id == rid))
        db.commit()
    vs = cliente.get(f"/api/faturamento/revisoes/{rid}/versoes", headers=h).json()
    assert [(v["numero"], v["tipo"], v["reconstruida"], v["total"]) for v in vs] == [
        (2, "edicao", True, "800.00"), (1, "original", True, "1000.00")]
    v2 = cliente.get(f"/api/faturamento/revisoes/{rid}/versoes/2", headers=h).json()
    assert v2["itens"][0]["mudanca"] == "alterado" and v2["itens"][0]["anterior"]["valor"] == "1000.00"
    # a próxima edição não entra na versão reconstruída
    cliente.patch(f"/api/faturamento/revisoes/{rid}/itens/{item['id']}", headers=h, json={"valor": "850.00"})
    assert cliente.get(f"/api/faturamento/revisoes/{rid}/versoes", headers=h).json()[0]["numero"] == 3
