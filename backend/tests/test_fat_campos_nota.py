"""Campos da fatura e da nota por cliente (nº de autorização, caso, valor líquido...): configuração na ficha do
cliente, valor livre obrigatório que bloqueia aprovar/emitir, texto da NFS-e (SP sem acento, limite de tamanho),
valor líquido calculado, PDF da NH e permissão. RPS desta suíte: 9961–9979."""

import io
from contextlib import contextmanager
from datetime import date
from decimal import Decimal

from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)


@contextmanager
def _rps_livres(primeiro: int):
    """A emissora usa números de RPS da faixa desta suíte e volta ao que era no fim."""
    from app.core.db import SessionLocal
    from app.modules.rpa_nfse.models import Emissora

    with SessionLocal() as db:
        e = db.query(Emissora).order_by(Emissora.id).first()
        antes, e.prox_rps = e.prox_rps, primeiro
        db.commit()
        eid = e.id
    try:
        yield
    finally:
        with SessionLocal() as db:
            db.get(Emissora, eid).prox_rps = antes
            db.commit()


def _base(c, h, sufixo: str, cnpj: str):
    cli = c.post("/api/nfse/tomadores", headers=h, json={
        "tipo": "PJ", "nome": f"Seguradora Campos {sufixo}", "cpf_cnpj": cnpj, "cidade": "São Paulo", "uf": "SP",
        "tipo_logradouro": "R", "logradouro": "RUA AUGUSTA", "numero": "100", "bairro": "CONSOLACAO",
        "cep": "01305000", "emails": [f"campos{sufixo}@cliente.com.br"]})
    assert cli.status_code in (200, 201), cli.text
    cli = cli.json()
    contrato = c.post("/api/faturamento/contratos", headers=h, json={"tomador_id": cli["id"], "nome": f"Sinistros {sufixo}"})
    assert contrato.status_code == 201, contrato.text
    contrato = contrato.json()
    caso = c.post(f"/api/faturamento/contratos/{contrato['id']}/casos", headers=h,
                  json={"titulo": f"Regulação de sinistro {sufixo}"}).json()
    hoje = date.today().isoformat()
    r = c.post(f"/api/faturamento/casos/{caso['id']}/regras", headers=h, json={
        "tipo": "fixo", "descricao": "Honorários de regulação", "valor": "1150.00", "data_pagamento": hoje})
    assert r.status_code == 201, r.text
    params = {"de": hoje, "ate": hoje, "cliente_ids": [cli["id"]]}
    return cli, contrato, caso, params


def _revisao(c, h, params) -> int:
    itens = c.get("/api/faturamento/itens-a-faturar", headers=h, params=params).json()["clientes"][0]["contratos"][0]["itens"]
    r = c.post("/api/faturamento/revisoes", headers=h, json={"aba": "honorarios", **params,
                                                            "chaves": [i["chave"] for i in itens]})
    assert r.status_code == 201, r.text
    return r.json()[0]["id"]


def _texto_pdf(conteudo: bytes) -> str:
    from pypdf import PdfReader

    return " ".join(pg.extract_text() for pg in PdfReader(io.BytesIO(conteudo)).pages)


def test_campos_da_fatura_e_da_nota(cliente):  # noqa: F811
    h = _login(cliente)
    cli, contrato, caso, params = _base(cliente, h, "A", "41827365000171")
    url = f"/api/faturamento/clientes/{cli['id']}/campos-nota"

    # ---- configuração: vazia, validação e gravação
    r = cliente.get(url, headers=h).json()
    assert r["campos"] == [] and "livre" in r["fontes"] and set(r["saidas"]) == {"ambos", "nh", "nota"}
    assert cliente.put(url, headers=h, json={"campos": [{"rotulo": "", "fonte": "livre"}]}).status_code in (400, 422)
    assert cliente.put(url, headers=h, json={"campos": [{"rotulo": "Sinistro", "fonte": "campo_caso"}]}).status_code == 400
    sin = cliente.post("/api/faturamento/campos", headers=h, json={"nome": "Nº do sinistro", "tipo": "texto",
                                                                    "tomador_id": cli["id"]}).json()
    ficha = cliente.get(f"/api/faturamento/casos/{caso['id']}", headers=h).json()
    cliente.put(f"/api/faturamento/casos/{caso['id']}", headers=h, json={
        "titulo": ficha["titulo"], "campos": {str(sin["id"]): "1037344/2026"}})
    campos = [
        {"rotulo": "Nº de autorização", "fonte": "livre", "saida": "ambos", "obrigatorio": True},
        {"rotulo": "Sinistro", "fonte": "campo_caso", "campo_id": sin["id"], "saida": "nota"},
        {"rotulo": "Caso", "fonte": "caso_titulo", "saida": "nh"},
        {"rotulo": "Valor líquido", "fonte": "valor_liquido", "saida": "ambos"},
        {"rotulo": "Centro de custo", "fonte": "livre", "saida": "nh", "obrigatorio": False},
    ]
    r = cliente.put(url, headers=h, json={"campos": campos})
    assert r.status_code == 200, r.text
    gravados = r.json()["campos"]
    assert [c["id"] for c in gravados] == ["c1", "c2", "c3", "c4", "c5"]
    assert gravados[0]["obrigatorio"] and not gravados[3]["obrigatorio"]
    # reordenar mantém os ids (o valor já digitado continua ligado ao campo)
    r = cliente.put(url, headers=h, json={"campos": [gravados[1], gravados[0], *gravados[2:]]})
    assert [c["id"] for c in r.json()["campos"]] == ["c2", "c1", "c3", "c4", "c5"]
    assert cliente.get(url, headers=h).json()["campos"][1]["rotulo"] == "Nº de autorização"

    # retenção do cliente (para o valor líquido): 1.150,00 − 70,73 = 1.079,27
    emissora = cliente.get("/api/nfse/emissoras", headers=h).json()[0]
    r = cliente.post("/api/config/parametros-fiscais", headers=h, json={
        "emissora_id": emissora["id"], "escopo": "tomador", "tomador_id": cli["id"], "descricao": "Retém (campos)",
        "ret_ir": "0.015", "ret_pis": "0.0065", "ret_cofins": "0.03", "ret_csll": "0.01", "retencao_pis_cofins": "3"})
    assert r.status_code in (200, 201), r.text

    # ---- revisão: o obrigatório em branco impede aprovar, com mensagem clara
    rid = _revisao(cliente, h, params)
    v = cliente.get(f"/api/faturamento/revisoes/{rid}/campos-nota", headers=h).json()
    assert v["editavel"] and v["faltando"] == ["Nº de autorização"]
    por_id = {c["id"]: c for c in v["campos"]}
    assert por_id["c2"]["valor"] == "1037344/2026" and por_id["c4"]["valor"] == "R$ 1.079,27"
    r = cliente.post(f"/api/faturamento/revisoes/{rid}/aprovar", headers=h)
    assert r.status_code == 400 and "Nº de autorização" in r.json()["detail"], r.text
    # campo que não é do cliente é ignorado; valor longo demais é recusado
    r = cliente.put(f"/api/faturamento/revisoes/{rid}/campos-nota", headers=h, json={"valores": {"c1": "x" * 201}})
    assert r.status_code == 400
    r = cliente.put(f"/api/faturamento/revisoes/{rid}/campos-nota", headers=h,
                    json={"valores": {"c1": "  AUT-2026/0099 ", "zz": "ignorado"}})
    assert r.status_code == 200 and r.json()["faltando"] == [], r.text
    r = cliente.post(f"/api/faturamento/revisoes/{rid}/aprovar", headers=h)
    assert r.status_code == 200, r.text
    fid = r.json()["fatura_id"]

    # ---- a fatura herdou o valor; o PDF da NH traz o bloco com os campos "nh"/"ambos"
    v = cliente.get(f"/api/faturamento/faturas/{fid}/campos-nota", headers=h).json()
    assert v["editavel"] and {c["id"]: c["valor"] for c in v["campos"]}["c1"] == "AUT-2026/0099"
    pdf = cliente.get(f"/api/nfse/faturas/{fid}/pdf", headers=h)
    assert pdf.status_code == 200
    texto = _texto_pdf(pdf.content)
    for trecho in ("Nº de autorização: AUT-2026/0099", f"Caso: {caso['titulo']}", "Valor líquido: R$ 1.079,27"):
        assert trecho in texto, (trecho, texto)
    assert "Sinistro: 1037344/2026" not in texto  # esse sai só na nota

    # ---- na fatura sem NFS-e dá para mudar (e o obrigatório não pode ficar vazio na emissão)
    r = cliente.put(f"/api/faturamento/faturas/{fid}/campos-nota", headers=h, json={"valores": {"c1": ""}})
    assert r.status_code == 200 and r.json()["faltando"] == ["Nº de autorização"]
    r = cliente.post("/api/faturamento/emitir-nfse", headers=h, json={"fatura_ids": [fid]})
    assert r.status_code == 400 and "Nº de autorização" in r.json()["detail"], r.text
    cliente.put(f"/api/faturamento/faturas/{fid}/campos-nota", headers=h,
                json={"valores": {"c1": "AUT-2026/0100", "c5": "CC 12"}})

    with _rps_livres(9961):
        r = cliente.post("/api/faturamento/emitir-nfse", headers=h, json={"fatura_ids": [fid]})
    assert r.status_code == 200, r.text
    lote = cliente.get(f"/api/nfse/importacoes/{r.json()['lote_id']}", headers=h).json()
    rps = lote["rps"][0]
    assert rps["numero"] == 9961
    linhas = rps["discriminacao"].split("\n")
    assert linhas[-3:] == ["Sinistro: 1037344/2026", "Nº de autorização: AUT-2026/0100", "Valor líquido: R$ 1.079,27"], linhas
    assert not any(x.startswith(("Caso:", "Centro de custo")) for x in linhas)  # só na fatura

    # SP: o XML vai sem acento (e com a linha do líquido que a Prefeitura não mostra)
    from app.modules.rpa_nfse.prefeitura_sp.xml_layout2 import discriminacao_com_liquido

    xml = discriminacao_com_liquido(rps["discriminacao"], Decimal("1150.00"), {"ret_ir": Decimal("17.25")})
    assert "No de autorizacao: AUT-2026/0100" in xml and "Valor liquido: R$ 1.079,27" in xml
    assert xml.isascii()

    # com o lote montado e a NFS-e não emitida ainda dá para mudar; com a nota emitida (ou cancelada), não
    assert cliente.get(f"/api/faturamento/faturas/{fid}/campos-nota", headers=h).json()["editavel"]
    cliente.delete(f"/api/nfse/importacoes/{lote['id']}", headers=h)
    from types import SimpleNamespace

    from app.modules.faturamento.routes_campos_nota import _bloqueio
    from app.modules.rpa_nfse.models import StatusFatura

    assert "NFS-e" in _bloqueio(SimpleNamespace(origem="faturamento", nfse_id=7, status=StatusFatura.aberta))
    assert _bloqueio(SimpleNamespace(origem="faturamento", nfse_id=None, status=StatusFatura.cancelada))
    assert "arquivo" in _bloqueio(SimpleNamespace(origem="nota", nfse_id=7, status=StatusFatura.aberta))

    # ---- permissão: quem só vê faturas lê, mas não altera; só vê clientes não muda a configuração
    perfil = cliente.post("/api/config/perfis", headers=h, json={
        "nome": "Só ver (campos nota)", "permissoes": ["faturas.ver", "clientes.ver", "revisoes.ver"]}).json()
    r = cliente.post("/api/config/usuarios", headers=h, json={
        "nome": "Leitor campos", "email": "leitor.campos@cfme.com.br", "perfil": "operador",
        "senha": "Senha@Forte2026", "perfil_acesso_id": perfil["id"]})
    assert r.status_code == 200, r.text
    lg = cliente.post("/api/auth/login", json={"email": "leitor.campos@cfme.com.br", "senha": "Senha@Forte2026"}).json()
    hl = {"Authorization": "Bearer " + lg["access_token"]}
    assert cliente.get(url, headers=hl).status_code == 200
    assert cliente.put(url, headers=hl, json={"campos": []}).status_code == 403
    assert cliente.get(f"/api/faturamento/faturas/{fid}/campos-nota", headers=hl).status_code == 200
    assert cliente.put(f"/api/faturamento/faturas/{fid}/campos-nota", headers=hl, json={"valores": {}}).status_code == 403


def test_fatura_do_arquivo_e_cliente_sem_campos_nao_mudam(cliente):  # noqa: F811
    h = _login(cliente)
    cli, _, _, params = _base(cliente, h, "B", "52938461000103")
    # sem configuração: a revisão aprova como sempre e o texto da nota é o de antes
    rid = _revisao(cliente, h, params)
    assert cliente.get(f"/api/faturamento/revisoes/{rid}/campos-nota", headers=h).json()["campos"] == []
    fid = cliente.post(f"/api/faturamento/revisoes/{rid}/aprovar", headers=h).json()["fatura_id"]

    from app.core.db import SessionLocal
    from app.modules.faturamento import campos_nota
    from app.modules.faturamento.service import discriminacao_nfse
    from app.modules.rpa_nfse import fatura as faturas
    from app.modules.rpa_nfse.models import Fatura

    with SessionLocal() as db:
        f = db.get(Fatura, fid)
        assert campos_nota.discriminacao(db, f) == (discriminacao_nfse(db, f), None)
        # fatura que nasceu da nota do arquivo (Lello): nunca tem campos, mesmo com o cliente configurado
        f.tomador.campos_nota = [{"id": "c1", "rotulo": "Autorização", "fonte": "livre", "campo_id": None,
                                  "saida": "ambos", "obrigatorio": True}]
        f.origem = "nota"
        assert campos_nota.valores_da_fatura(db, f) == [] and campos_nota.linhas(db, f, "nh") == []
        campos_nota.exigir_na_emissao(db, [f])  # não bloqueia
        assert faturas.gerar_pdf(f, None, faturas.service.config_nfse(db, f.tenant_id))[:4] == b"%PDF"
        db.rollback()
    v = cliente.get(f"/api/faturamento/faturas/{fid}/campos-nota", headers=h).json()
    assert v["campos"] == [] and v["editavel"]


def test_texto_da_nota_respeita_o_limite():
    from app.modules.faturamento.campos_nota import FOLGA_SP, LIMITE_NOTA, encaixar

    curto, aviso = encaixar("Honorários", ["Nº de autorização: 1"], LIMITE_NOTA)
    assert curto == "Honorários\nNº de autorização: 1" and aviso is None
    # texto dos itens enorme: os campos ficam inteiros no fim, o resto é cortado com "..." e aviso claro
    limite = LIMITE_NOTA - FOLGA_SP
    texto, aviso = encaixar("- item muito longo\n" * 200, ["Nº de autorização: AUT-1", "Valor líquido: R$ 1,00"], limite)
    assert len(texto) <= limite and texto.endswith("Nº de autorização: AUT-1\nValor líquido: R$ 1,00")
    assert "..." in texto and aviso and "cortad" in aviso
    # sem campos e dentro do limite: nada muda
    assert encaixar("abc", [], limite) == ("abc", None)
