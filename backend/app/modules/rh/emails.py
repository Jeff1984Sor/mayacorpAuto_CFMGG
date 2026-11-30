"""E-mail de pagamento ao colaborador: prévia, envio (manual ou agendado) e histórico (`rh_email_enviado`).

O corpo do modelo é texto com marcadores; sai em texto puro e em HTML (com a tabela das verbas). A cópia configurada
no RH (`rh_config.email_copia`) vai em todo envio, manual ou agendado: o extrato é documento de pagamento e o
financeiro precisa do mesmo que foi mandado.
"""

import html
import logging
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import email as mail
from app.core.models import ConfigNotificacao, Usuario
from app.modules.rh import recibos, service, textos
from app.modules.rh.models import RhEmailEnviado, RhModeloEmail

log = logging.getLogger(__name__)

ASSUNTO_PADRAO = "Pagamento de {competencia}"
CORPO_PADRAO = (
    "{trato} {primeiro_nome},\n\nSegue o extrato do seu pagamento referente a {competencia}:\n\n{tabela_pagamentos}\n\n"
    "Qualquer dúvida, estamos à disposição.\n\nAtenciosamente,\n{escritorio}"
)


def modelo_padrao(db: Session, tenant_id: int) -> RhModeloEmail:
    m = db.scalar(select(RhModeloEmail).where(RhModeloEmail.tenant_id == tenant_id, RhModeloEmail.ativo).order_by(RhModeloEmail.id).limit(1))
    if not m:
        m = RhModeloEmail(tenant_id=tenant_id, nome="Extrato de pagamento", assunto=ASSUNTO_PADRAO, corpo=CORPO_PADRAO,
                        anexar_recibo=False, ativo=True)
        db.add(m)
        db.flush()
    return m


def montar(db: Session, u: Usuario, assunto: str, corpo: str, competencia: date) -> dict:
    """Assunto, texto e HTML prontos (marcadores trocados)."""
    ctx, verbas, total = service.contexto(db, u, competencia)
    tabela = textos.tabela_html(verbas, total)
    corpo_html = textos.renderizar_html(corpo, ctx, tabela)
    pagina = ('<!doctype html><html><body style="font-family:Arial,Helvetica,sans-serif;font-size:14px;color:#0f1729;'
              f'line-height:1.6">{corpo_html}</body></html>')
    return {"assunto": textos.renderizar(assunto, ctx).replace("\n", " ").strip(), "texto": textos.renderizar(corpo, ctx),
            "html": pagina, "html_corpo": corpo_html, "total": total, "qtd_verbas": len(verbas)}


def copia(db: Session, tenant_id: int, u: Usuario) -> list[str]:
    cfg = service.config(db, tenant_id)
    return [e for e in (cfg.email_copia or []) if e and e.lower() != (u.email or "").lower()]


def enviar(db: Session, u: Usuario, *, assunto: str, corpo: str, competencia: date, modelo: RhModeloEmail | None,
           autor: Usuario | None, anexar_recibo: bool = False, automatico: bool = False) -> RhEmailEnviado:
    """Envia e grava no histórico (com sucesso ou com o erro). Não levanta erro de envio: quem chama olha `sucesso`."""
    competencia = competencia.replace(day=1)
    pronto = montar(db, u, assunto, corpo, competencia)
    cc = copia(db, u.tenant_id, u)
    reg = RhEmailEnviado(tenant_id=u.tenant_id, usuario_id=u.id, modelo_id=modelo.id if modelo else None,
                       destinatario=u.email or "", copia=cc, assunto=pronto["assunto"][:255], corpo=pronto["texto"],
                       competencia=competencia, automatico=automatico, enviado_por_id=autor.id if autor else None)
    db.add(reg)
    if not (u.email or "").strip():
        reg.sucesso, reg.erro = False, "O colaborador não tem e-mail cadastrado."
        db.flush()
        return reg
    anexos = []
    try:
        if anexar_recibo:
            r = recibos.recibo_do_mes(db, u, competencia)
            if not r or not r.caminho:
                r = recibos.gerar(db, u, competencia, None, autor)
            anexos.append((recibos.nome_arquivo(u, r), Path(r.caminho).read_bytes(), "application/pdf"))
        notif = db.get(ConfigNotificacao, u.tenant_id)
        mail.enviar([u.email], pronto["assunto"], pronto["texto"], config=notif, cc=cc or None, html=pronto["html"],
                    anexos=anexos or None)
        reg.sucesso = True
    except Exception as e:  # noqa: BLE001 — o erro fica no histórico; a tela mostra
        log.warning("RH: falha ao enviar e-mail para %s: %s", u.email, e)
        reg.sucesso, reg.erro = False, f"Não foi possível enviar: {e}"
    db.flush()
    return reg


def previa(db: Session, u: Usuario, assunto: str, corpo: str, competencia: date) -> dict:
    pronto = montar(db, u, assunto, corpo, competencia.replace(day=1))
    return {"assunto": pronto["assunto"], "html": pronto["html_corpo"], "texto": pronto["texto"],
            "destinatario": u.email, "copia": copia(db, u.tenant_id, u), "total": pronto["total"],
            "qtd_verbas": pronto["qtd_verbas"]}


# ---------------------------------------------------------------- comemorações
MENSAGEM_ANIVERSARIO = (
    "Hoje celebramos mais do que um aniversário: celebramos a trajetória e a alegria de ter você no nosso time!\n"
    "Que este novo ciclo venha com saúde, conquistas e muitos motivos para sorrir.\n"
    "Feliz aniversário!"
)


def html_comemoracao(itens: list[dict], escritorio: str, mensagem: str | None) -> str:
    blocos = []
    aniversariantes = [i["usuario"] for i in itens if i["tipo"] == "nascimento"]
    if aniversariantes:
        nomes = ", ".join(f"<strong>{html.escape(u.nome)}</strong>" for u in aniversariantes)
        blocos.append(f'<p style="font-size:16px;margin:0 0 10px">🎂 Hoje é aniversário de {nomes}!</p>')
        blocos += [f'<p style="font-size:15px;margin:0 0 10px">{html.escape(t)}</p>'
                   for t in (mensagem or MENSAGEM_ANIVERSARIO).splitlines() if t.strip()]
    for i in itens:
        if i["tipo"] == "casa":
            anos = i["anos"]
            blocos.append(f'<p style="font-size:16px;margin:0 0 10px">🎉 <strong>{html.escape(i["usuario"].nome)}</strong> completa '
                          f'hoje <strong>{anos} ano{"s" if anos != 1 else ""} de {html.escape(escritorio)}</strong>! '
                          "Obrigado por fazer parte do time.</p>")
    return ('<div style="font-family:Arial,Helvetica,sans-serif;color:#0f1729;max-width:560px">'
            '<div style="background:#1E2D6B;color:#fff;border-radius:12px;padding:16px 20px;font-size:20px;font-weight:700;'
            f'margin-bottom:16px">Dia de comemorar 🥳</div>{"".join(blocos)}</div>')
