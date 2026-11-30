"""Minha conta: o próprio usuário muda nome, e-mail, login, telefone e endereço (e-mail e login pedem a senha)."""

from tests.test_api_fluxo import _login, cliente  # noqa: F401  (fixture)


def _novo_usuario(c, email: str, login: str | None = None) -> dict:
    h = _login(c)
    r = c.post("/api/config/usuarios", headers=h, json={
        "nome": "Paula Teste", "email": email, "login": login, "senha": "Paula@2026x", "cpf": "52998224725", "oab": "SP123"})
    assert r.status_code == 200, r.text
    r = c.post("/api/auth/login", json={"email": email, "senha": "Paula@2026x"})
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def test_muda_os_proprios_dados(cliente):  # noqa: F811
    h = _novo_usuario(cliente, "paula.dados@cfme.com.br")
    d = cliente.get("/api/auth/me/dados", headers=h).json()
    assert d["cpf"] == "52998224725" and d["oab"] == "SP123"
    base = {k: d[k] for k in ("nome", "email", "login")}
    r = cliente.put("/api/auth/me/dados", headers=h, json={
        **base, "nome": "Paula Souza", "telefone": "(11) 98888-7777", "cep": "01310-100",
        "logradouro": "Av. Paulista", "numero_endereco": "1000", "cidade": "São Paulo", "uf": "sp"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["nome"] == "Paula Souza" and d["cep"] == "01310100" and d["uf"] == "SP"
    assert d["cpf"] == "52998224725"  # CPF e OAB não mudam por aqui
    assert cliente.get("/api/auth/me", headers=h).json()["nome"] == "Paula Souza"


def test_email_e_login_pedem_a_senha(cliente):  # noqa: F811
    h = _novo_usuario(cliente, "paula.email@cfme.com.br")
    base = {"nome": "Paula Teste", "email": "paula.nova@cfme.com.br"}
    assert cliente.put("/api/auth/me/dados", headers=h, json=base).status_code == 400
    r = cliente.put("/api/auth/me/dados", headers=h, json={**base, "senha_atual": "errada"})
    assert r.status_code == 400
    # e-mail de outro usuário: recusado
    r = cliente.put("/api/auth/me/dados", headers=h,
                    json={**base, "email": "admin@cfme.com.br", "senha_atual": "Paula@2026x"})
    assert r.status_code == 409
    r = cliente.put("/api/auth/me/dados", headers=h,
                    json={**base, "login": "paula.s", "senha_atual": "Paula@2026x"})
    assert r.status_code == 200, r.text
    assert r.json()["email"] == "paula.nova@cfme.com.br" and r.json()["login"] == "paula.s"
    # entra com o e-mail novo e com o login; o antigo não entra mais
    assert cliente.post("/api/auth/login", json={"email": "paula.nova@cfme.com.br", "senha": "Paula@2026x"}).status_code == 200
    assert cliente.post("/api/auth/login", json={"email": "paula.s", "senha": "Paula@2026x"}).status_code == 200
    assert cliente.post("/api/auth/login", json={"email": "paula.email@cfme.com.br", "senha": "Paula@2026x"}).status_code == 401
    # só mudar o nome não pede senha
    r = cliente.put("/api/auth/me/dados", headers=h,
                    json={"nome": "Paula S.", "email": "paula.nova@cfme.com.br", "login": "paula.s"})
    assert r.status_code == 200
