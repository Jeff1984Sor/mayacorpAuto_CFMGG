"""Marcadores dos modelos de e-mail e de recibo do RH ({nome}, {competencia}, {tabela_pagamentos}...).

A troca é simples e segura (sem executar template): `{chave}` ou `{{chave}}` viram o valor; marcador desconhecido fica
como está, para a pessoa ver o erro na prévia. No HTML os valores são escapados; só a tabela de pagamentos entra
como HTML pronto.
"""

import html
import re
from datetime import date
from decimal import Decimal

MESES = ["", "janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]

# (marcador, descrição, grupo): a tela de modelos mostra esta lista
MARCADORES: list[tuple[str, str, str]] = [
    ("nome", "Nome completo (ou o nome para documentos)", "Pessoa"),
    ("primeiro_nome", "Primeiro nome", "Pessoa"),
    ("trato", "Caro / Cara / Prezado(a), pelo sexo do cadastro", "Pessoa"),
    ("nacionalidade", "Nacionalidade", "Pessoa"),
    ("profissao", "Profissão", "Pessoa"),
    ("cpf", "CPF", "Pessoa"),
    ("rg", "RG", "Pessoa"),
    ("rg_orgao", "Órgão emissor do RG", "Pessoa"),
    ("oab", "OAB", "Pessoa"),
    ("data_nascimento", "Data de nascimento", "Pessoa"),
    ("estado_civil", "Estado civil", "Pessoa"),
    ("email", "E-mail", "Pessoa"),
    ("telefone", "Telefone", "Pessoa"),
    ("endereco", "Endereço em uma linha", "Pessoa"),
    ("cidade", "Cidade", "Pessoa"),
    ("uf", "UF", "Pessoa"),
    ("cargo", "Categoria do profissional (ou o cargo nos documentos)", "Contrato"),
    ("departamento", "Departamento", "Contrato"),
    ("tipo_contrato", "Tipo de contrato", "Contrato"),
    ("data_admissao", "Data de admissão", "Contrato"),
    ("data_demissao", "Data de desligamento", "Contrato"),
    ("salario", "Salário (R$)", "Contrato"),
    ("jornada", "Jornada", "Contrato"),
    ("pix", "Chave PIX", "Bancário"),
    ("banco", "Banco", "Bancário"),
    ("agencia", "Agência", "Bancário"),
    ("conta", "Conta", "Bancário"),
    ("competencia", "Competência por extenso (maio de 2026)", "Competência"),
    ("mes_ano", "Competência abreviada (05/2026)", "Competência"),
    ("mes", "Mês da competência (maio)", "Competência"),
    ("ano", "Ano da competência (2026)", "Competência"),
    ("data_hoje", "Data de hoje (dd/mm/aaaa)", "Competência"),
    ("data_extenso", "Data de hoje por extenso (05 de junho de 2026)", "Competência"),
    ("valor", "Total do mês (R$)", "Pagamento"),
    ("total_pagamentos", "Total do mês (R$), o mesmo que {valor}", "Pagamento"),
    ("total_extenso", "Total por extenso (três mil reais)", "Pagamento"),
    ("qtd_itens", "Quantidade de verbas", "Pagamento"),
    ("lista_pagamentos", "Verbas em linhas (descrição — R$ valor)", "Pagamento"),
    ("tabela_pagamentos", "Tabela das verbas com o TOTAL", "Pagamento"),
    ("escritorio", "Nome do escritório", "Escritório"),
]

_TOKEN = re.compile(r"\{\{\s*(\w+)\s*\}\}|\{(\w+)\}")


def brl(v) -> str:
    s = f"{Decimal(v or 0):,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def data_br(d: date | None) -> str:
    return d.strftime("%d/%m/%Y") if d else ""


def competencia_extenso(d: date) -> str:
    return f"{MESES[d.month]} de {d.year}"


def data_extenso(d: date) -> str:
    return f"{d.day:02d} de {MESES[d.month]} de {d.year}"


# ---------------------------------------------------------------- valor por extenso
_UNI = ["", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez", "onze", "doze", "treze",
        "quatorze", "quinze", "dezesseis", "dezessete", "dezoito", "dezenove"]
_DEZ = ["", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta", "noventa"]
_CEM = ["", "cento", "duzentos", "trezentos", "quatrocentos", "quinhentos", "seiscentos", "setecentos", "oitocentos",
        "novecentos"]


def _ate_999(n: int) -> str:
    if n == 100:
        return "cem"
    partes = []
    c, resto = divmod(n, 100)
    if c:
        partes.append(_CEM[c])
    if resto:
        if resto < 20:
            partes.append(_UNI[resto])
        else:
            d, u = divmod(resto, 10)
            partes.append(_DEZ[d] if not u else f"{_DEZ[d]} e {_UNI[u]}")
    return " e ".join(partes)


def _inteiro(n: int) -> str:
    if n == 0:
        return "zero"
    escalas = [("", ""), ("mil", "mil"), ("milhão", "milhões"), ("bilhão", "bilhões")]
    grupos, i = [], 0
    while n > 0:
        n, g = divmod(n, 1000)
        if g:
            grupos.append((g, i))
        i += 1
    grupos.reverse()
    textos = []
    for g, e in grupos:
        if e == 1:
            textos.append("mil" if g == 1 else f"{_ate_999(g)} mil")
        elif e >= 2:
            textos.append(f"{_ate_999(g)} {escalas[e][0] if g == 1 else escalas[e][1]}")
        else:
            textos.append(_ate_999(g))
    if len(textos) > 1 and (grupos[-1][0] < 100 or grupos[-1][0] % 100 == 0):
        return " ".join(textos[:-1]) + " e " + textos[-1]
    return " ".join(textos)


def valor_por_extenso(valor) -> str:
    v = Decimal(valor or 0).quantize(Decimal("0.01"))
    inteiro = int(v)
    centavos = int((v - inteiro) * 100)
    reais = f"{_inteiro(inteiro)} {'real' if inteiro == 1 else 'reais'}"
    if inteiro >= 1_000_000 and inteiro % 1_000_000 == 0:
        reais = f"{_inteiro(inteiro)} de reais"
    if not centavos:
        return reais
    cent = f"{_inteiro(centavos)} {'centavo' if centavos == 1 else 'centavos'}"
    return cent if not inteiro else f"{reais} e {cent}"


# ---------------------------------------------------------------- troca dos marcadores
def tabela_html(verbas: list[tuple[str, Decimal]], total: Decimal) -> str:
    """Grade simples, com estilo em cada célula (o Outlook ignora <style>)."""
    if not verbas:
        return '<p style="color:#888">Nenhuma verba no mês.</p>'
    cel = "border:1px solid #999;padding:6px 12px;"
    linhas = "".join(f'<tr><td style="{cel}">{html.escape(nome)}</td>'
                     f'<td style="{cel}text-align:right;white-space:nowrap">R$ {brl(v)}</td></tr>' for nome, v in verbas)
    linhas += (f'<tr><td style="{cel}font-weight:bold">TOTAL</td>'
               f'<td style="{cel}font-weight:bold;text-align:right;white-space:nowrap">R$ {brl(total)}</td></tr>')
    return ('<table cellpadding="0" cellspacing="0" style="border-collapse:collapse;font-family:Arial,Helvetica,sans-serif;'
            f'font-size:14px;margin:12px 0"><tbody>{linhas}</tbody></table>')


def tabela_texto(verbas: list[tuple[str, Decimal]], total: Decimal) -> str:
    if not verbas:
        return "Nenhuma verba no mês."
    return "\n".join(f"{nome}: R$ {brl(v)}" for nome, v in verbas) + f"\nTOTAL: R$ {brl(total)}"


def renderizar(texto: str | None, contexto: dict[str, str]) -> str:
    def troca(m: re.Match) -> str:
        chave = m.group(1) or m.group(2)
        return str(contexto[chave]) if chave in contexto else m.group(0)

    return _TOKEN.sub(troca, texto or "")


def renderizar_html(texto: str | None, contexto: dict[str, str], tabela: str) -> str:
    """Corpo em texto (com quebras de linha) → HTML: escapa tudo, troca os marcadores e põe a tabela pronta."""
    seguro = {k: html.escape(str(v)) for k, v in contexto.items()}
    seguro["tabela_pagamentos"] = tabela
    corpo = renderizar(html.escape(texto or "", quote=False), seguro)
    return corpo.replace("\r\n", "\n").replace("\n", "<br>")
