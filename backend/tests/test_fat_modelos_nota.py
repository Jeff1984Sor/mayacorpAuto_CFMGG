"""Modelos de nota (Configurações › Modelo de Notas): os 2 padrões nascem sozinhos e desenham a NH/ND como sempre;
CRUD e regras (sistema, um padrão por tipo, em uso); modelo do cliente muda o PDF; layouts agrupados, "somente
horas" e inglês; prévia sem gravar; permissão. Esta suíte não emite NFS-e."""

import io
from datetime import date
from decimal import Decimal

from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)

URL = "/api/faturamento/modelos-nota"


def _cnpj(base12: str) -> str:
    def dv(n: str) -> str:
        pesos = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2][-len(n):]
        r = sum(int(a) * b for a, b in zip(n, pesos, strict=True)) % 11
        return "0" if r < 2 else str(11 - r)

    d1 = dv(base12)
    return base12 + d1 + dv(base12 + d1)


def _texto_pdf(conteudo: bytes) -> str:
    from pypdf import PdfReader

    return " ".join(" ".join(pg.extract_text() for pg in PdfReader(io.BytesIO(conteudo)).pages).split())


def _fatura_nh(c, h, sufixo: str, cnpj: str):
    """Cliente → contrato → caso → parcela fixa → revisão → fatura NH (sem NFS-e)."""
    cli = c.post("/api/nfse/tomadores", headers=h, json={
        "tipo": "PJ", "nome": f"Cliente Modelo {sufixo}", "cpf_cnpj": cnpj, "cidade": "São Paulo", "uf": "SP",
        "tipo_logradouro": "R", "logradouro": "RUA DAS MODELOS", "numero": "10", "bairro": "CENTRO", "cep": "01001000",
        "emails": [f"modelo{sufixo.lower()}@cliente.com.br"]})
    assert cli.status_code in (200, 201), cli.text
    cli = cli.json()
    contrato = c.post("/api/faturamento/contratos", headers=h, json={"tomador_id": cli["id"], "nome": f"Consultoria {sufixo}"}).json()
    caso = c.post(f"/api/faturamento/contratos/{contrato['id']}/casos", headers=h, json={"titulo": f"Parecer {sufixo}"}).json()
    hoje = date.today().isoformat()
    r = c.post(f"/api/faturamento/casos/{caso['id']}/regras", headers=h, json={
        "tipo": "fixo", "descricao": f"Honorários do parecer {sufixo}", "valor": "2300.00", "data_pagamento": hoje})
    assert r.status_code == 201, r.text
    params = {"de": hoje, "ate": hoje, "cliente_ids": [cli["id"]]}
    itens = c.get("/api/faturamento/itens-a-faturar", headers=h, params=params).json()["clientes"][0]["contratos"][0]["itens"]
    r = c.post("/api/faturamento/revisoes", headers=h, json={"aba": "honorarios", **params, "chaves": [i["chave"] for i in itens]})
    assert r.status_code == 201, r.text
    r = c.post(f"/api/faturamento/revisoes/{r.json()[0]['id']}/aprovar", headers=h)
    assert r.status_code == 200, r.text
    return cli, contrato, caso, r.json()["fatura_id"]


def _corpo(m: dict, **mudar) -> dict:
    base = {k: v for k, v in m.items() if k not in ("id", "sistema", "padrao", "clientes")}
    base["instrucoes"] = base.get("instrucoes") or []
    return {**base, **mudar}


def test_padroes_nascem_sozinhos_e_crud(cliente):  # noqa: F811
    from app.core.db import SessionLocal
    from app.modules.faturamento import modelos_nota

    h = _login(cliente)
    lista = cliente.get(URL, headers=h)
    assert lista.status_code == 200, lista.text
    sistema = {m["tipo"]: m for m in lista.json() if m["sistema"]}
    assert set(sistema) == {"honorarios", "despesas"}
    nh, nd = sistema["honorarios"], sistema["despesas"]
    assert nh["nome"] == "NH — Nota de Honorários" and nh["titulo"] == "Nota de Honorários" and nh["padrao"]
    assert nd["titulo"] == "Nota de Despesas" and nd["subtitulo"] == "Reembolso de despesas · documento não fiscal"
    assert nh["agrupamento"] == "nenhum" and nh["idioma"] == "pt" and all(nh[c] for c in modelos_nota.LIGA_DESLIGA)
    # idempotente: ler de novo e chamar a função não cria nada
    assert [m["id"] for m in cliente.get(URL, headers=h).json() if m["sistema"]] == [m["id"] for m in lista.json() if m["sistema"]]
    with SessionLocal() as db:
        tid = db.get(modelos_nota.ModeloNota, nh["id"]).tenant_id
        assert modelos_nota.garantir_modelos(db, tid) == 0
    assert all(m["tipo"] == "despesas" for m in cliente.get(URL, headers=h, params={"tipo": "despesas"}).json())

    # criar, nome repetido, tipo não muda, duplicar
    novo = cliente.post(URL, headers=h, json=_corpo(nh, nome="NH Resumida (CRUD)", titulo="Fatura {codigo}",
                                                    col_categoria=False, col_valor_hora=False))
    assert novo.status_code == 201, novo.text
    novo = novo.json()
    assert not novo["sistema"] and not novo["padrao"] and novo["clientes"] == 0
    assert cliente.post(URL, headers=h, json=_corpo(nh, nome="nh resumida (crud)")).status_code == 409
    assert cliente.put(f"{URL}/{novo['id']}", headers=h, json=_corpo(novo, tipo="despesas")).status_code == 400
    sem_coluna = {c: False for c in ("col_data", "col_integrante", "col_categoria", "col_valor_hora", "col_horas", "col_valor", "col_descricao")}
    assert cliente.put(f"{URL}/{novo['id']}", headers=h, json=_corpo(novo, **sem_coluna)).status_code == 400
    assert cliente.put(f"{URL}/{novo['id']}", headers=h, json=_corpo(novo, cor_destaque="azul")).status_code == 422
    r = cliente.put(f"{URL}/{novo['id']}", headers=h, json=_corpo(novo, rodape="Linha 1\nLinha 2", cor_destaque="#1a8f5e",
                                                                 instrucoes=[{"titulo": "Instrução 1", "texto": "Pague até {vencimento}"},
                                                                             {"titulo": "", "texto": ""}]))
    assert r.status_code == 200, r.text
    assert r.json()["cor_destaque"] == "#1A8F5E" and len(r.json()["instrucoes"]) == 1  # instrução vazia sai
    copia = cliente.post(f"{URL}/{novo['id']}/duplicar", headers=h)
    assert copia.status_code == 201 and copia.json()["nome"] == "Cópia de NH Resumida (CRUD)"
    assert cliente.post(f"{URL}/{novo['id']}/duplicar", headers=h).json()["nome"] == "Cópia 2 de NH Resumida (CRUD)"

    # padrão: um por tipo; o padrão não se desativa nem se exclui; o do sistema não se exclui
    r = cliente.post(f"{URL}/{novo['id']}/padrao", headers=h)
    assert r.status_code == 200 and r.json()["padrao"]
    padroes = [m for m in cliente.get(URL, headers=h, params={"tipo": "honorarios"}).json() if m["padrao"]]
    assert [m["id"] for m in padroes] == [novo["id"]]
    assert cliente.put(f"{URL}/{novo['id']}", headers=h, json=_corpo(r.json(), ativo=False)).status_code == 400
    assert cliente.delete(f"{URL}/{novo['id']}", headers=h).status_code == 400
    assert cliente.post(f"{URL}/{nh['id']}/padrao", headers=h).status_code == 200  # volta o do sistema
    assert cliente.delete(f"{URL}/{nh['id']}", headers=h).status_code == 400
    assert cliente.delete(f"{URL}/{copia.json()['id']}", headers=h).status_code == 200

    # em uso por cliente: não exclui (pede para trocar), mas desativa
    cli = cliente.post("/api/nfse/tomadores", headers=h, json={"tipo": "PJ", "nome": "Cliente Modelo Uso",
                                                              "cpf_cnpj": _cnpj("861230001111"), "modelo_nh_id": novo["id"]})
    assert cli.status_code in (200, 201), cli.text
    assert cli.json()["modelo_nh_id"] == novo["id"] and cli.json()["modelo_nd_id"] is None
    assert cliente.get(f"{URL}/{novo['id']}", headers=h).json()["clientes"] == 1
    r = cliente.delete(f"{URL}/{novo['id']}", headers=h)
    assert r.status_code == 409 and "1 cliente" in r.json()["detail"]
    assert cliente.put(f"{URL}/{novo['id']}", headers=h, json=_corpo(novo, ativo=False)).status_code == 200
    # modelo de outro tipo no cliente é recusado
    r = cliente.put(f"/api/nfse/tomadores/{cli.json()['id']}", headers=h, json={
        "tipo": "PJ", "nome": "Cliente Modelo Uso", "cpf_cnpj": _cnpj("861230001111"), "modelo_nd_id": novo["id"]})
    assert r.status_code == 400

    # auditoria
    from app.core.models import Auditoria

    with SessionLocal() as db:
        acoes = {a.acao for a in db.query(Auditoria).filter(Auditoria.entidade == "fat_modelo_nota")}
    assert {"faturamento.modelo_nota.criar", "faturamento.modelo_nota.alterar", "faturamento.modelo_nota.padrao",
            "faturamento.modelo_nota.excluir"} <= acoes


def test_pdf_padrao_e_modelo_do_cliente(cliente):  # noqa: F811
    from app.core.db import SessionLocal
    from app.core.models import Identidade
    from app.modules.faturamento import modelos_nota
    from app.modules.rpa_nfse import fatura as faturas
    from app.modules.rpa_nfse.models import Fatura
    from app.modules.rpa_nfse.service import config_nfse

    h = _login(cliente)
    cli, contrato, caso, fid = _fatura_nh(cliente, h, "PDF", _cnpj("861230002222"))
    padrao = _texto_pdf(cliente.get(f"/api/nfse/faturas/{fid}/pdf", headers=h).content)
    # o padrão gravado desenha o mesmo que o desenho de sempre (o modelo em memória com tudo ligado)
    with SessionLocal() as db:
        f = db.get(Fatura, fid)
        antes = faturas.gerar_pdf(f, db.get(Identidade, f.tenant_id), config_nfse(db, f.tenant_id),
                                  modelo=modelos_nota.modelo_transiente("honorarios"))
        assert _texto_pdf(faturas.gerar_pdf(f, db.get(Identidade, f.tenant_id), config_nfse(db, f.tenant_id))) == _texto_pdf(antes)
    assert _texto_pdf(antes) == padrao
    for trecho in ("Nota de Honorários", "Emissão", "Vencimento", "Documento nº", "Cliente: Cliente Modelo PDF",
                   f"Contrato: #{contrato['numero']}", "Data Integrante Categoria Hora Prof. Horas Valor (R$)",
                   "Honorários do parecer PDF", "TOTAL A PAGAR", "R$ 2.300,00", "Dados para pagamento", "MayaJus",
                   "Página 1 de 1"):
        assert trecho in padrao, (trecho, padrao)

    # modelo do cliente: agrupado por contrato › caso, título com variável, inglês, rodapé de 2 linhas
    nh = next(m for m in cliente.get(URL, headers=h, params={"tipo": "honorarios"}).json() if m["sistema"])
    proprio = cliente.post(URL, headers=h, json=_corpo(
        nh, nome="NH agrupada (cliente)", titulo="Invoice {codigo}", idioma="en", agrupamento="contrato_caso",
        col_categoria=False, observacao="Ref. {cliente}", rodape="Rua X, 1\nSão Paulo", mostrar_endereco_cliente=False,
        instrucoes=[{"titulo": "Late payment", "texto": "2% fine after {vencimento}"}])).json()
    t = cliente.get(f"/api/nfse/tomadores/{cli['id']}", headers=h).json()
    assert t["modelo_nh_id"] is None and t["modelo_nd_id"] is None  # sem escolha = o padrão
    corpo = {k: t[k] for k in ("tipo", "nome", "cpf_cnpj", "cidade", "uf", "tipo_logradouro", "logradouro", "numero",
                               "bairro", "cep", "emails")}
    r = cliente.put(f"/api/nfse/tomadores/{cli['id']}", headers=h, json={**corpo, "modelo_nh_id": proprio["id"]})
    assert r.status_code == 200 and r.json()["modelo_nh_id"] == proprio["id"], r.text
    # PUT sem os campos não apaga a escolha
    assert cliente.put(f"/api/nfse/tomadores/{cli['id']}", headers=h, json=corpo).json()["modelo_nh_id"] == proprio["id"]
    with SessionLocal() as db:
        f = db.get(Fatura, fid)
        texto = _texto_pdf(faturas.gerar_pdf(f, db.get(Identidade, f.tenant_id), config_nfse(db, f.tenant_id)))
    for trecho in ("Invoice NH", "Issue date", "Due date", "Client: Cliente Modelo PDF", f"Engagement #{contrato['numero']}",
                   f"Matter #{caso['numero']}", "Subtotal", "TOTAL DUE", "Payment details", "Ref. Cliente Modelo PDF",
                   "Late payment", "Rua X, 1", "São Paulo", "Page 1 of 1", "Date Professional Hourly rate Hours Amount (R$)"):
        assert trecho in texto, (trecho, texto)
    for fora in ("Nota de Honorários", "Categoria", "RUA DAS MODELOS", "MayaJus", "Position"):
        assert fora not in texto, (fora, texto)
    # modelo desativado: o cliente volta a sair com o padrão
    cliente.put(f"{URL}/{proprio['id']}", headers=h, json=_corpo(proprio, ativo=False))
    with SessionLocal() as db:
        f = db.get(Fatura, fid)
        assert modelos_nota.modelo_da_fatura(db, f).sistema
    # voltar ao padrão grava vazio
    assert cliente.put(f"/api/nfse/tomadores/{cli['id']}", headers=h, json={**corpo, "modelo_nh_id": None}).json()["modelo_nh_id"] is None


def test_layouts_somente_horas_e_resumo():
    """Em memória (sem banco): agrupado por contrato › caso › profissional com subtotais de horas e "somente horas"
    (sem valores nos itens, total a pagar continua); "só o total" esconde a tabela."""
    from app.modules.faturamento import modelos_nota
    from app.modules.faturamento.models import Caso, FaturaItem
    from app.modules.rpa_nfse import fatura as faturas
    from app.modules.rpa_nfse.models import ConfigNfse, Emissora, Fatura, StatusFatura, TipoFatura, Tomador

    e = Emissora(razao_social="ESCRITORIO TESTE", cnpj="11222333000181", ccm="12345678")
    f = Fatura(tenant_id=1, tipo=TipoFatura.honorarios, origem="faturamento", numero=42, ano=2026,
               data_emissao=date(2026, 3, 2), data_vencimento=date(2026, 3, 12), status=StatusFatura.aberta,
               desconto=Decimal(0), juros=Decimal(0), descricao="Honorários de março", valor=Decimal("1600.00"))
    f.emissora, f.tomador = e, Tomador(tipo="PJ", nome="CLIENTE LAYOUT", cpf_cnpj="11444777000161")
    c1, c2 = Caso(numero=7, titulo="Ação revisional", contrato_id=None), Caso(numero=9, titulo="Parecer societário", contrato_id=None)
    f.itens = [FaturaItem(id=1, tipo="hora", caso=c1, data=date(2026, 3, 1), descricao="Inicial", profissional="Bruna",
                          quantidade=Decimal("2"), valor_unitario=Decimal("400"), valor=Decimal("800")),
               FaturaItem(id=2, tipo="hora", caso=c1, data=date(2026, 2, 27), descricao="Reunião", profissional="Ana",
                          quantidade=Decimal("1"), valor_unitario=Decimal("400"), valor=Decimal("400")),
               FaturaItem(id=3, tipo="hora", caso=c2, data=date(2026, 3, 1), descricao="Minuta", profissional="Ana",
                          quantidade=Decimal("1"), valor_unitario=Decimal("400"), valor=Decimal("400"))]
    cfg = ConfigNfse()

    m = modelos_nota.modelo_transiente("honorarios")
    m.agrupamento, m.col_valor, m.col_valor_hora = "contrato_caso_profissional", False, False  # somente horas
    texto = _texto_pdf(faturas.gerar_pdf(f, None, cfg, modelo=m))
    for trecho in ("Sem contrato", "Caso #7 — Ação revisional", "Caso #9 — Parecer societário", "Subtotal Ana: 01:00",
                   "Subtotal Bruna: 02:00", "Subtotal Caso #7 — Ação revisional: 03:00", "Total de horas", "04:00",
                   "TOTAL A PAGAR", "R$ 1.600,00"):
        assert trecho in texto, (trecho, texto)
    assert "R$ 800,00" not in texto and "Valor (R$)" not in texto  # itens sem valor
    assert texto.index("Ana") < texto.index("Bruna")  # profissional em ordem

    m2 = modelos_nota.modelo_transiente("honorarios")
    m2.agrupamento, m2.col_horas = "contrato_caso", False  # somente valor: subtotal em R$, sem total de horas
    texto = _texto_pdf(faturas.gerar_pdf(f, None, cfg, modelo=m2))
    assert "Subtotal Caso #7 — Ação revisional: R$ 1.200,00" in texto and "Total de horas" not in texto, texto
    assert texto.index("Reunião") < texto.index("Inicial")  # dentro do caso, por data

    m3 = modelos_nota.modelo_transiente("honorarios")
    m3.itens_modo, m3.mostrar_pagamento = "total", False
    texto = _texto_pdf(faturas.gerar_pdf(f, None, cfg, modelo=m3))
    assert "Honorários de março" in texto and "Integrante" not in texto and "Dados para pagamento" not in texto


def test_previa_nao_grava_e_permissao(cliente):  # noqa: F811
    from app.core.db import SessionLocal
    from app.modules.faturamento.models import ModeloNota
    from app.modules.rpa_nfse.models import Fatura

    h = _login(cliente)
    nd = next(m for m in cliente.get(URL, headers=h, params={"tipo": "despesas"}).json() if m["sistema"])
    with SessionLocal() as db:
        antes = (db.query(Fatura).count(), db.query(ModeloNota).count())
    r = cliente.get(f"{URL}/{nd['id']}/previa.pdf", headers=h)
    assert r.status_code == 200 and r.content[:4] == b"%PDF", r.text
    assert "Nota de Despesas" in _texto_pdf(r.content)
    r = cliente.post(f"{URL}/previa", headers=h, json=_corpo(nd, nome="Rascunho", titulo="Expense report", idioma="en"))
    assert r.status_code == 200 and "Expense report" in _texto_pdf(r.content)
    with SessionLocal() as db:
        assert (db.query(Fatura).count(), db.query(ModeloNota).count()) == antes

    perfil = cliente.post("/api/config/perfis", headers=h, json={
        "nome": "Só ver (modelos nota)", "permissoes": ["clientes.ver", "cfg_faturamento.ver"]}).json()
    r = cliente.post("/api/config/usuarios", headers=h, json={
        "nome": "Leitor modelos", "email": "leitor.modelos@cfme.com.br", "perfil": "operador",
        "senha": "Senha@Forte2026", "perfil_acesso_id": perfil["id"]})
    assert r.status_code == 200, r.text
    lg = cliente.post("/api/auth/login", json={"email": "leitor.modelos@cfme.com.br", "senha": "Senha@Forte2026"}).json()
    hl = {"Authorization": "Bearer " + lg["access_token"]}
    assert cliente.get(URL, headers=hl).status_code == 200
    assert cliente.get(f"{URL}/{nd['id']}/previa.pdf", headers=hl).status_code == 200
    assert cliente.post(URL, headers=hl, json=_corpo(nd, nome="Proibido")).status_code == 403
    assert cliente.put(f"{URL}/{nd['id']}", headers=hl, json=_corpo(nd)).status_code == 403
    assert cliente.post(f"{URL}/{nd['id']}/padrao", headers=hl).status_code == 403
    assert cliente.post(f"{URL}/{nd['id']}/duplicar", headers=hl).status_code == 403
    assert cliente.delete(f"{URL}/{nd['id']}", headers=hl).status_code == 403
