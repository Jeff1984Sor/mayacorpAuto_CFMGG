"""Termo de responsabilidade pelos equipamentos: a lista de cada pessoa, o texto, o PDF, o link de aceite e os e-mails."""

import hashlib
import html
import io
import re
import secrets
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import tenancy
from app.core.config import settings
from app.core.db import agora
from app.core.models import Identidade, Usuario
from app.modules.equipamentos import service
from app.modules.equipamentos.models import EqpFoto, EqpTermo, Equipamento

FUSO = ZoneInfo("America/Sao_Paulo")
TIPO_TOKEN = "termo_equip"
VALIDADE_LINK = timedelta(days=365)

MARCADORES = {
    "nome": "Nome da pessoa",
    "documento": "CPF da pessoa (\"CPF 000.000.000-00\")",
    "cargo": "Categoria do profissional",
    "empresa": "Razão social e CNPJ do escritório",
    "cidade": "Cidade do escritório",
    "data": "Data por extenso (\"30 de novembro de 2026\")",
}

# Texto de partida. Fica editável em Equipamentos › Configurações. Entre chaves, o que o sistema troca.
TEXTO_PADRAO = """Pelo presente termo, {nome}, {documento}, declara ter recebido de {empresa} os equipamentos relacionados acima, em perfeito estado de conservação e funcionamento, comprometendo-se a:

1. Usar os equipamentos exclusivamente nas atividades do escritório, zelando pela sua guarda e conservação.

2. Não emprestar, ceder, alugar ou transferir os equipamentos a terceiros, nem alterar a sua configuração, sem autorização do escritório.

3. Comunicar ao escritório, no mesmo dia, qualquer defeito, dano, perda, furto ou roubo. Em caso de furto ou roubo, apresentar o boletim de ocorrência.

4. Responder pelos danos causados por mau uso, negligência ou uso em desacordo com este termo, ressalvado o desgaste natural pelo uso normal.

5. Devolver os equipamentos, com os acessórios, quando o escritório solicitar ou no encerramento da relação com o escritório, no estado em que foram recebidos, ressalvado o desgaste natural.

6. Manter em sigilo as informações do escritório e dos clientes guardadas nos equipamentos e não instalar programas sem licença.

O aceite deste termo é feito eletronicamente, com registro de data, hora e endereço IP, e vale como assinatura.

{cidade}, {data}."""

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]


def local(quando: datetime | None) -> datetime | None:
    if quando is None:
        return None
    if quando.tzinfo is None:
        quando = quando.replace(tzinfo=UTC)
    return quando.astimezone(FUSO)


def brl(valor: Any) -> str:
    try:
        v = Decimal(str(valor))
    except (InvalidOperation, ValueError):
        return ""
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def cpf_formatado(cpf: str | None) -> str:
    d = re.sub(r"\D", "", cpf or "")
    return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}" if len(d) == 11 else d


def cnpj_formatado(cnpj: str | None) -> str:
    d = re.sub(r"\D", "", cnpj or "")
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}" if len(d) == 14 else d


# ------------------------------------------------------------------ a lista
def assinatura_dos_itens(equipamentos: list[Equipamento]) -> str:
    """Impressão digital da lista de itens de uma pessoa: muda quando entra, sai ou troca um item."""
    base = "|".join(f"{e.id}:{e.numero_item or ''}:{e.nome}:{e.modelo or ''}:{e.numero_serie or ''}"
                    for e in sorted(equipamentos, key=lambda e: e.id))
    return hashlib.sha256(base.encode()).hexdigest()


def retrato(equipamentos: list[Equipamento]) -> list[dict[str, Any]]:
    """A lista como está hoje, do jeito que fica guardada no termo."""
    return [{
        "id": e.id, "numero": e.numero_item or "", "nome": e.nome or "",
        "marca": e.marca.nome if e.marca else "", "modelo": e.modelo or "",
        "serie": e.numero_serie or "", "valor": str(e.valor_pago) if e.valor_pago is not None else "",
        "foto_id": e.fotos[0].id if e.fotos else None,
    } for e in equipamentos]


def total(itens: list[dict[str, Any]]) -> Decimal:
    soma = Decimal("0")
    for i in itens:
        try:
            soma += Decimal(str(i.get("valor") or 0))
        except InvalidOperation:
            pass
    return soma


def ultimo_termo(db: Session, tenant_id: int, uid: int) -> EqpTermo | None:
    """O termo que vale para a situação: o último que saiu do rascunho."""
    return db.scalar(select(EqpTermo).where(EqpTermo.tenant_id == tenant_id, EqpTermo.usuario_id == uid,
                                            EqpTermo.status != "rascunho").order_by(EqpTermo.id.desc()).limit(1))


def situacao(db: Session, tenant_id: int, uid: int, equipamentos: list[Equipamento] | None = None,
             termo: EqpTermo | None = None) -> tuple[str, str, EqpTermo | None]:
    """(código, texto, termo) que a tela mostra para cada pessoa.

    Códigos: vazio (sem equipamentos) | sem (sem termo) | mudou (a lista mudou depois do termo) | aceito | recusado |
    enviado (aguardando o aceite)."""
    equipamentos = service.itens_da_pessoa(db, tenant_id, uid) if equipamentos is None else equipamentos
    termo = termo or ultimo_termo(db, tenant_id, uid)
    if not equipamentos:
        return "vazio", "Sem equipamentos", termo
    if termo is None:
        return "sem", "Sem termo", None
    if termo.assinatura_itens != assinatura_dos_itens(equipamentos):
        return "mudou", "A lista mudou depois do termo", termo
    if termo.status == "aceito":
        return "aceito", f"Aceito em {local(termo.respondido_em):%d/%m/%Y}", termo
    if termo.status == "recusado":
        return "recusado", "A pessoa disse que a lista não confere", termo
    quando = local(termo.enviado_em)
    return "enviado", (f"Enviado em {quando:%d/%m/%Y}, aguardando o aceite" if quando else "Aguardando o aceite"), termo


# ------------------------------------------------------------------ o texto
def empresa(db: Session, tenant_id: int) -> tuple[str, str, str]:
    """(razão social, CNPJ formatado, cidade) do escritório: a empresa emissora ativa ou o nome da Identidade."""
    from app.modules.rpa_nfse.models import Emissora

    e = db.scalar(select(Emissora).where(Emissora.tenant_id == tenant_id).order_by(Emissora.ativa.desc(), Emissora.id)
                  .limit(1))
    if e is not None:
        return e.razao_social, cnpj_formatado(e.cnpj), e.cidade or ""
    ident = db.get(Identidade, tenant_id)
    return (ident.nome_exibicao if ident else "o escritório"), "", ""


def data_extenso(d: date) -> str:
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def texto_do_termo(db: Session, tenant_id: int, pessoa: Usuario, quando: date | None = None) -> str:
    quando = quando or datetime.now(FUSO).date()
    razao, cnpj, cidade = empresa(db, tenant_id)
    cpf = cpf_formatado(pessoa.cpf)
    valores = {
        "nome": pessoa.nome, "documento": f"CPF {cpf}" if cpf else "abaixo identificado(a)",
        "empresa": razao + (f", CNPJ {cnpj}" if cnpj else ""), "cidade": cidade or "",
        "data": data_extenso(quando), "cargo": pessoa.cargo.nome if pessoa.cargo else "",
    }
    texto = (service.config(db, tenant_id).texto_termo or "").strip() or TEXTO_PADRAO
    for chave, valor in valores.items():
        texto = texto.replace("{" + chave + "}", valor)
    return re.sub(r"^\s*,\s*", "", texto, flags=re.M)  # "{cidade}, {data}" sem cidade não começa com vírgula


def criar_termo(db: Session, tenant_id: int, pessoa: Usuario, criado_por_id: int | None) -> EqpTermo | None:
    """Termo novo (rascunho) com a lista de hoje. None quando a pessoa não tem equipamento.

    O rascunho anterior da pessoa (nunca enviado) é descartado: só existe um por vez."""
    equipamentos = service.itens_da_pessoa(db, tenant_id, pessoa.id)
    if not equipamentos:
        return None
    for velho in db.scalars(select(EqpTermo).where(EqpTermo.tenant_id == tenant_id, EqpTermo.usuario_id == pessoa.id,
                                                   EqpTermo.status == "rascunho")):
        db.delete(velho)
    t = EqpTermo(tenant_id=tenant_id, usuario_id=pessoa.id, status="rascunho", itens=retrato(equipamentos),
                 assinatura_itens=assinatura_dos_itens(equipamentos), texto=texto_do_termo(db, tenant_id, pessoa),
                 token=secrets.token_hex(16), criado_por_id=criado_por_id)
    db.add(t)
    db.flush()
    return t


# ------------------------------------------------------------------ link público (sem login)
def token_publico(termo: EqpTermo) -> str:
    """JWT que leva o termo e o escritório (`cli`, como o primeiro acesso): o link funciona sem login e o
    servidor sabe de qual banco é. Trocar o `token` do termo invalida o link."""
    agora_ = datetime.now(UTC)
    payload: dict[str, Any] = {"sub": termo.token, "typ": TIPO_TOKEN, "iat": agora_, "exp": agora_ + VALIDADE_LINK}
    if (esc := tenancy.atual()) is not None:
        payload["cli"] = esc.slug
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def termo_do_token(db: Session, token: str) -> EqpTermo | None:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    if payload.get("typ") != TIPO_TOKEN or not payload.get("sub"):
        return None
    if tenancy.multi() and payload.get("cli") and (esc := tenancy.atual()) is not None and esc.slug != payload["cli"]:
        return None
    return db.scalar(select(EqpTermo).where(EqpTermo.token == str(payload["sub"])))


def link_do_aceite(termo: EqpTermo) -> str:
    return f"{settings.frontend_url.rstrip('/')}/termo-equipamento/{token_publico(termo)}"


def registrar_resposta(termo: EqpTermo, *, aceitar: bool, via: str, ip: str | None, nome: str | None,
                       usuario_id: int | None, observacao: str | None) -> None:
    """Aceite ou recusa ("não confere"). Regras: rascunho não recebe resposta; termo aceito não muda mais."""
    if termo.status == "rascunho":
        raise service.RegraNegocio("Este termo ainda não foi enviado.")
    if termo.status == "aceito":
        raise service.RegraNegocio("Este termo já foi aceito.")
    obs = (observacao or "").strip() or None
    if not aceitar and not obs:
        raise service.RegraNegocio("Escreva o que não confere na lista.")
    termo.status = "aceito" if aceitar else "recusado"
    termo.respondido_em = agora()
    termo.aceito_via = via
    termo.aceito_ip = (ip or "")[:45] or None
    termo.aceito_nome = (nome or "").strip()[:150] or None
    termo.aceito_por_id = usuario_id
    termo.observacao = obs


# ------------------------------------------------------------------ PDF
def gerar_pdf(db: Session, termo: EqpTermo) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    pessoa = db.get(Usuario, termo.usuario_id)
    nome = pessoa.nome if pessoa else "—"
    e = html.escape
    saida = io.BytesIO()
    doc = SimpleDocTemplate(saida, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title=f"Termo de responsabilidade pelos equipamentos - {nome}")
    base = getSampleStyleSheet()
    navy, indigo = colors.HexColor("#1E2D6B"), colors.HexColor("#7C8FFF")
    normal = ParagraphStyle("n", parent=base["Normal"], fontSize=9.5, leading=13.5)
    pequeno = ParagraphStyle("p", parent=normal, fontSize=8, leading=10.5, textColor=colors.HexColor("#475069"))
    titulo = ParagraphStyle("t", parent=base["Title"], fontSize=13.5, leading=17, textColor=navy)
    fluxo: list[Any] = []

    ident = db.get(Identidade, termo.tenant_id)
    if ident and ident.logo_path and Path(ident.logo_path).exists() and not ident.logo_path.lower().endswith(".svg"):
        try:
            img = Image(ident.logo_path)
            proporcao = img.imageHeight / float(img.imageWidth or 1)
            img.drawWidth, img.drawHeight = 38 * mm, 38 * mm * proporcao
            img.hAlign = "LEFT"
            fluxo += [img, Spacer(1, 4 * mm)]
        except Exception:  # noqa: BLE001 — sem logo o termo sai igual
            pass

    razao, cnpj, _ = empresa(db, termo.tenant_id)
    cpf = cpf_formatado(pessoa.cpf) if pessoa else ""
    cargo = pessoa.cargo.nome if pessoa and pessoa.cargo else ""
    fluxo.append(Paragraph("TERMO DE RESPONSABILIDADE PELA GUARDA E USO DE EQUIPAMENTOS", titulo))
    fluxo.append(Paragraph(
        f"<b>Escritório:</b> {e(razao)}{' — CNPJ ' + cnpj if cnpj else ''}<br/>"
        f"<b>Responsável:</b> {e(nome)}{' — CPF ' + cpf if cpf else ''}{' — ' + e(cargo) if cargo else ''}<br/>"
        f"<b>Termo nº</b> {termo.id} · emitido em {local(termo.criado_em):%d/%m/%Y}", normal))
    fluxo.append(Spacer(1, 5 * mm))

    fotos = {f.id: f.caminho for f in db.scalars(select(EqpFoto).where(
        EqpFoto.id.in_([i.get("foto_id") for i in termo.itens if i.get("foto_id")])))}
    linhas: list[list[Any]] = [[Paragraph(f"<b>{t}</b>", pequeno) for t in
                                ("Foto", "Nº do item", "Equipamento", "Marca / modelo", "Nº de série", "Valor")]]
    for item in termo.itens:
        foto: Any = ""
        caminho = fotos.get(item.get("foto_id"))
        if caminho and Path(caminho).exists():
            try:
                foto = Image(caminho)
                maior = max(foto.imageWidth, foto.imageHeight) or 1
                foto.drawWidth, foto.drawHeight = 20 * mm * foto.imageWidth / maior, 20 * mm * foto.imageHeight / maior
            except Exception:  # noqa: BLE001 — foto apagada ou ilegível não derruba o termo
                foto = ""
        marca_modelo = " ".join(p for p in (item.get("marca"), item.get("modelo")) if p)
        linhas.append([foto, Paragraph(e(item.get("numero") or "—"), normal), Paragraph(e(item.get("nome") or "—"), normal),
                       Paragraph(e(marca_modelo or "—"), normal), Paragraph(e(item.get("serie") or "—"), normal),
                       Paragraph(brl(item["valor"]) if item.get("valor") else "—", normal)])
    n = len(termo.itens)
    linhas.append(["", "", Paragraph(f"<b>{n} {'item' if n == 1 else 'itens'}</b>", normal), "",
                   Paragraph("<b>Total</b>", normal), Paragraph(f"<b>{brl(total(termo.itens))}</b>", normal)])
    tabela = Table(linhas, colWidths=[23 * mm, 24 * mm, 46 * mm, 36 * mm, 24 * mm, 21 * mm], repeatRows=1)
    tabela.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF0FF")), ("LINEBELOW", (0, 0), (-1, 0), 1, indigo),
        ("LINEBELOW", (0, 1), (-1, -2), 0.4, colors.HexColor("#DDE1EE")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#F7F8FC")),
    ]))
    fluxo += [tabela, Spacer(1, 6 * mm)]

    for paragrafo in (termo.texto or "").split("\n"):
        if paragrafo.strip():
            fluxo += [Paragraph(e(paragrafo.strip()), normal), Spacer(1, 2.2 * mm)]
    fluxo.append(Spacer(1, 5 * mm))

    if termo.status == "aceito" and termo.respondido_em:
        quem = termo.aceito_nome or nome
        via = "pelo link enviado por e-mail" if termo.aceito_via == "link" else "no sistema, com login próprio"
        aceite = (f"<b>ACEITE ELETRÔNICO</b><br/>Aceito por {e(quem)} em {local(termo.respondido_em):%d/%m/%Y às %H:%M} "
                  f"{via}{', IP ' + e(termo.aceito_ip) if termo.aceito_ip else ''}.<br/>"
                  f"Código de conferência: {termo.token[:12].upper()}")
        cor = colors.HexColor("#E3F4EC")
    elif termo.status == "recusado":
        aceite = (f"<b>NÃO CONFERE</b><br/>{e(nome)} informou em {local(termo.respondido_em):%d/%m/%Y} que a lista não "
                  f"confere: {e(termo.observacao or '')}")
        cor = colors.HexColor("#FBE9E9")
    else:
        aceite = f"<b>AGUARDANDO O ACEITE</b><br/>Este termo vale depois do aceite eletrônico de {e(nome)}."
        cor = colors.HexColor("#FEF3DC")
    caixa = Table([[Paragraph(aceite, normal)]], colWidths=[174 * mm])
    caixa.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), cor), ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CCD2E3")),
                               ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 7),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    fluxo.append(caixa)
    doc.build(fluxo)
    return saida.getvalue()


# ------------------------------------------------------------------ e-mails
def _tabela_html(itens: list[dict[str, Any]], com_valor: bool = True) -> str:
    e = html.escape
    titulos = ["Nº do item", "Equipamento", "Marca / modelo", "Nº de série"] + (["Valor"] if com_valor else [])
    cab = "".join(f'<th style="text-align:left;padding:6px 10px;border-bottom:2px solid #7C8FFF;font-size:13px;">{t}</th>'
                  for t in titulos)
    corpo = ""
    for i in itens:
        celulas = [e(i.get("numero") or "—"), e(i.get("nome") or "—"),
                   e(" ".join(p for p in (i.get("marca"), i.get("modelo")) if p) or "—"), e(i.get("serie") or "—")]
        if com_valor:
            celulas.append(brl(i["valor"]) if i.get("valor") else "—")
        corpo += "<tr>" + "".join(f'<td style="padding:6px 10px;border-bottom:1px solid #eee;font-size:13px;">{c}</td>'
                                  for c in celulas) + "</tr>"
    return (f'<table style="border-collapse:collapse;width:100%;max-width:720px;"><thead><tr>{cab}</tr></thead>'
            f"<tbody>{corpo}</tbody></table>")


def texto_simples(corpo_html: str) -> str:
    """Versão em texto do e-mail (para quem não abre HTML)."""
    t = re.sub(r"<(br|/p|/tr|/li|/h\d)\s*/?>", "\n", corpo_html, flags=re.I)
    t = re.sub(r"</t[dh]>", "  ", t, flags=re.I)
    t = re.sub(r"<[^>]+>", "", t)
    return re.sub(r"\n{3,}", "\n\n", html.unescape(t)).strip()


def com_recado(corpo: str, recado: str | None) -> str:
    recado = (recado or "").strip()
    return ("<p>" + html.escape(recado).replace("\n", "<br>") + "</p>" + corpo) if recado else corpo


def email_do_termo(termo: EqpTermo, pessoa: Usuario, link: str) -> tuple[str, str]:
    """(assunto, corpo em HTML) do e-mail que leva o termo à pessoa."""
    primeiro = (pessoa.nome.split() or [""])[0].title()
    n = len(termo.itens)
    assunto = "Termo de uso dos equipamentos do escritório: confira e dê o seu aceite"
    corpo = (
        f"<p>Olá, {html.escape(primeiro)}.</p>"
        f"<p>Estamos atualizando o controle dos equipamentos do escritório. Hoje constam <strong>{n} "
        f"{'item' if n == 1 else 'itens'}</strong> com você:</p>"
        f"{_tabela_html(termo.itens, com_valor=False)}"
        "<p>Pedimos que você faça duas coisas:</p>"
        "<ol><li><strong>Confira a lista.</strong> Se faltar algo, sobrar ou houver algum dado errado, avise pelo próprio "
        "link, no botão “Não confere”.</li>"
        "<li><strong>Dê o seu aceite</strong> no termo de uso, que está em anexo e também no link abaixo. Leva menos de "
        "um minuto. Se você entra no sistema, o termo também aparece em Meu RH.</li></ol>"
        f'<p><a href="{html.escape(link)}" style="display:inline-block;background:#1E2D6B;color:#fff;padding:10px 18px;'
        'border-radius:8px;text-decoration:none;font-weight:bold;">Conferir e aceitar o termo</a></p>'
        "<p>O termo registra que os equipamentos estão sob a sua guarda, para uso nas atividades do escritório, e o que "
        "fazer em caso de defeito, perda ou devolução. Qualquer dúvida, é só responder a este e-mail.</p>"
        "<p>Obrigado.</p>")
    return assunto, corpo


def email_ao_financeiro(pessoa: Usuario, equipamentos: list[Equipamento], quem: str) -> tuple[str, str]:
    """(assunto, corpo em HTML) do aviso de que os equipamentos de uma pessoa foram atualizados."""
    itens = retrato(equipamentos)
    soma = total(itens)
    hoje = datetime.now(FUSO).date()
    nome = html.escape(pessoa.nome)
    n = len(itens)
    assunto = f"Equipamentos de {pessoa.nome}: cadastro atualizado em {hoje:%d/%m/%Y}"
    corpo = (
        "<p>Olá.</p>"
        f"<p>O cadastro dos equipamentos que estão com <strong>{nome}</strong> foi revisado e atualizado em "
        f"{hoje:%d/%m/%Y}. São <strong>{n} {'item' if n == 1 else 'itens'}</strong>"
        f"{', somando ' + brl(soma) if soma else ''}:</p>"
        f"{_tabela_html(itens)}"
        "<p>As fotos e os demais dados de cada item estão no sistema, em RH › Equipamentos › Por pessoa.</p>"
        f"<p>Enviado por {html.escape(quem)}.</p>")
    return assunto, corpo


def emails(texto: str | list[str] | None) -> list[str]:
    partes = texto if isinstance(texto, list) else re.split(r"[;,\s]+", texto or "")
    return list(dict.fromkeys(p.strip() for p in partes if p and "@" in p))
