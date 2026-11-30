"""Ordenação por coluna (`ordem`) em Boletos, Pessoas, Auditoria e Contas a pagar."""

from datetime import date, timedelta

from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)
from tests.test_ordem import _nomes


def _cpf(base: int) -> str:
    c = f"{base:09d}"
    for _ in range(2):
        resto = sum(int(d) * p for d, p in zip(c, range(len(c) + 1, 1, -1), strict=True)) % 11
        c += str(0 if resto < 2 else 11 - resto)
    return c


CPF_A, CPF_Z = _cpf(731905001), _cpf(631905002)  # A > Z de propósito: a ordem do documento não é a do nome


def test_pessoas_ordenam_por_nome_e_documento(cliente):  # noqa: F811
    h = _login(cliente)
    for nome, cpf in (("Ordpes Ana", CPF_A), ("ordpes Zeca", CPF_Z), ("Ordpes Érico", None)):
        corpo = {"tipo_pessoa": "fisica" if cpf else "sem_documento", "nome": nome, **({"cpf_cnpj": cpf} if cpf else {})}
        r = cliente.post("/api/pessoas", headers=h, json=corpo)
        assert r.status_code == 201, r.text
    path = "/api/pessoas"
    cresc = _nomes(cliente, h, path, "nome", q="Ordpes")
    assert cresc == ["Ordpes Ana", "Ordpes Érico", "ordpes Zeca"]  # sem diferenciar maiúscula nem acento
    assert _nomes(cliente, h, path, "-nome", q="Ordpes") == cresc[::-1]
    docs = _nomes(cliente, h, path, "cpf_cnpj", "cpf_cnpj", q="Ordpes")
    assert docs == [CPF_Z, CPF_A, None]  # vazio no fim
    assert _nomes(cliente, h, path, "-cpf_cnpj", "cpf_cnpj", q="Ordpes") == [CPF_A, CPF_Z, None]
    assert _nomes(cliente, h, path, "nao_existe", q="Ordpes") == _nomes(cliente, h, path, None, q="Ordpes")
    for campo in ("tipo_pessoa_nome", "-ativo", "cidade", "-oabs", "cliente_id"):
        assert len(_nomes(cliente, h, path, campo, q="Ordpes")) == 3


def test_boletos_ordenam_por_valor_e_pagador(cliente):  # noqa: F811
    h = _login(cliente)
    emissora = cliente.get("/api/nfse/emissoras", headers=h).json()[0]
    conta = cliente.post("/api/financeiro/contas", headers=h, json={"nome": "Santander ordem", "banco": "Santander"}).json()
    r = cliente.post("/api/boletos/convenios", headers=h, json={
        "nome": "Santander ordem", "emissora_id": emissora["id"], "conta_bancaria_id": conta["id"], "agencia": "4321",
        "agencia_dv": "1", "conta": "13000999", "conta_dv": "2", "codigo_beneficiario": "7654321",
        "codigo_transmissao": "432100007654321", "proximo_nosso_numero": 500})
    assert r.status_code == 201, r.text
    conv = r.json()
    venc = date.today() + timedelta(days=10)
    for nome, valor, dias in (("Bruno Pagador", "300.00", 5), ("ana Pagadora", "100.00", 9), ("Carla Pagadora", "200.00", 1)):
        r = cliente.post("/api/boletos", headers=h, json={
            "convenio_id": conv["id"], "valor": valor, "data_vencimento": (venc + timedelta(days=dias)).isoformat(),
            "descricao": "Ordem", "pagador_nome": nome, "pagador_documento": "529.982.247-25", "pagador_endereco": "Av. Paulista, 1000",
            "pagador_bairro": "Bela Vista", "pagador_cep": "01310-100", "pagador_cidade": "São Paulo", "pagador_uf": "SP"})
        assert r.status_code == 201, r.text
    path, f = "/api/boletos", {"convenio_id": conv["id"]}
    assert _nomes(cliente, h, path, "valor", "valor", **f) == ["100.00", "200.00", "300.00"]
    assert _nomes(cliente, h, path, "-valor", "valor", **f) == ["300.00", "200.00", "100.00"]
    assert _nomes(cliente, h, path, "pagador_nome", "pagador_nome", **f) == ["ana Pagadora", "Bruno Pagador", "Carla Pagadora"]
    vencs = _nomes(cliente, h, path, "-data_vencimento", "data_vencimento", **f)
    assert vencs == sorted(vencs, reverse=True)
    # campo inválido: vale o padrão (mais novo primeiro)
    assert _nomes(cliente, h, path, "x;drop", "pagador_nome", **f) == ["Carla Pagadora", "ana Pagadora", "Bruno Pagador"]
    for campo in ("seu_numero", "-status"):
        assert len(_nomes(cliente, h, path, campo, "id", **f)) == 3


def test_auditoria_ordena_por_coluna(cliente):  # noqa: F811
    h = _login(cliente)
    path = "/api/auditoria"
    acoes = _nomes(cliente, h, path, "acao", "acao")
    assert acoes == sorted(acoes, key=str.lower) and len(set(acoes)) > 1
    desc = _nomes(cliente, h, path, "-acao", "acao")  # com mais de uma página, a 1ª decrescente não é a 1ª crescente ao contrário
    assert desc == sorted(desc, key=str.lower, reverse=True) and desc[0].lower() >= acoes[-1].lower()
    quando = _nomes(cliente, h, path, "criado_em", "criado_em")
    assert quando == sorted(quando)
    desc = _nomes(cliente, h, path, "-criado_em", "criado_em")
    assert desc == sorted(desc, reverse=True) and desc[0] >= quando[-1]
    padrao = _nomes(cliente, h, path, None, "id")
    assert padrao == sorted(padrao, reverse=True) and _nomes(cliente, h, path, "senha", "id") == padrao
    for campo in ("usuario_nome", "-descricao", "ip"):
        assert _nomes(cliente, h, path, campo, "id")


def test_contas_a_pagar_ordenam_sem_mudar_kpis(cliente):  # noqa: F811
    h = _login(cliente)
    F = "/api/financeiro"
    cat = next(x for x in cliente.get(f"{F}/categorias", headers=h).json() if x["tipo"] == "despesa")
    hoje = date.today()
    for fav, valor, dias in (("Ordcp Beta", "50.00", 3), ("ordcp Alfa", "70.00", 1), ("Ordcp Gama", "10.00", 2)):
        r = cliente.post(f"{F}/contas-pagar", headers=h, json={
            "favorecido": fav, "descricao": fav, "data_vencimento": (hoje + timedelta(days=dias)).isoformat(),
            "rateio": [{"categoria_id": cat["id"], "valor": valor}]})
        assert r.status_code == 201, r.text
    path, f = f"{F}/contas-pagar", {"q": "Ordcp"}

    def lista(ordem, campo="favorecido_nome", **extra):
        p = {**f, **extra, **({"ordem": ordem} if ordem else {})}
        r = cliente.get(path, headers=h, params=p)
        assert r.status_code == 200, r.text
        return [x[campo] for x in r.json()["itens"]], r.json()["kpis"]

    padrao, kpis = lista(None)
    assert padrao == ["ordcp Alfa", "Ordcp Gama", "Ordcp Beta"]  # vencimento
    assert lista("favorecido_nome")[0] == ["ordcp Alfa", "Ordcp Beta", "Ordcp Gama"]
    assert lista("-favorecido_nome")[0] == ["Ordcp Gama", "Ordcp Beta", "ordcp Alfa"]
    assert lista("-valor", "valor")[0] == ["70.00", "50.00", "10.00"]
    assert lista("valor", "valor", por_pagina=2)[1] == kpis  # KPIs somam o filtro inteiro, não a página
    assert lista("valor", "valor", por_pagina=2)[0] == ["10.00", "50.00"]
    assert lista("nada")[0] == padrao
    for campo in ("categoria_nome", "-status", "data_pagamento", "-data_vencimento"):
        assert len(lista(campo)[0]) == 3
