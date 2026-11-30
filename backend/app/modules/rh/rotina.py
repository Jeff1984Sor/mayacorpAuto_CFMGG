"""Rotina diária do RH (chamada pelo worker para cada escritório): e-mail de pagamento agendado e avisos de comemoração.

- E-mail de pagamento: ligado em Configurações do RH, sai no dia e hora marcados para todo colaborador ativo com
  e-mail e verba no mês (a competência é o mês anterior). Se o worker não rodou no dia, sai no primeiro dia seguinte.
  `rh_config.email_ultima_competencia` impede que o mesmo extrato saia duas vezes.
- Comemorações: aniversário de vida e de casa da equipe ativa, num e-mail para a equipe. `rh_aviso_comemoracao`
  (UNIQUE pessoa × tipo × dia) garante um aviso só, mesmo que a rotina rode várias vezes.
"""

import logging
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import email as mail
from app.core.models import ConfigNotificacao, Identidade
from app.modules.rh import emails, service
from app.modules.rh.models import AvisoComemoracao, RhModeloEmail

log = logging.getLogger(__name__)


def faz_hoje(dia: date | None, hoje: date) -> bool:
    """Mesmo dia e mês. Quem nasceu em 29/02 comemora em 28/02 nos anos sem 29."""
    if dia is None:
        return False
    if (dia.month, dia.day) == (hoje.month, hoje.day):
        return True
    bissexto = hoje.year % 4 == 0 and (hoje.year % 100 != 0 or hoje.year % 400 == 0)
    return (dia.month, dia.day) == (2, 29) and not bissexto and (hoje.month, hoje.day) == (2, 28)


def comemoracoes(db: Session, tenant_id: int, hoje: date, *, nascimento: bool = True, casa: bool = True) -> list[dict]:
    fichas = service.fichas(db, tenant_id)
    out = []
    for u in service.colaboradores(db, tenant_id):
        if not u.ativo:
            continue
        f = fichas.get(u.id)
        if nascimento and f and faz_hoje(f.data_nascimento, hoje):
            out.append({"usuario": u, "tipo": "nascimento", "anos": hoje.year - f.data_nascimento.year})
        if casa and u.data_admissao and hoje.year > u.data_admissao.year and faz_hoje(u.data_admissao, hoje):
            out.append({"usuario": u, "tipo": "casa", "anos": hoje.year - u.data_admissao.year})
    return out


def proximas(db: Session, tenant_id: int, hoje: date, dias: int = 30) -> list[dict]:
    """Para a tela: aniversários de vida e de casa dos próximos dias (inclui hoje), em ordem de data."""
    fichas = service.fichas(db, tenant_id)
    out = []
    for u in service.colaboradores(db, tenant_id):
        if not u.ativo:
            continue
        f = fichas.get(u.id)
        for tipo, base in (("nascimento", f.data_nascimento if f else None), ("casa", u.data_admissao)):
            if base is None:
                continue
            for ano in (hoje.year, hoje.year + 1):
                try:
                    dia = base.replace(year=ano)
                except ValueError:  # 29/02 em ano sem 29
                    dia = date(ano, 2, 28)
                if hoje <= dia <= hoje + timedelta(days=dias):
                    anos = ano - base.year
                    if not (tipo == "casa" and anos < 1):
                        out.append({"usuario": u, "tipo": tipo, "dia": dia, "anos": anos})
                    break
    return sorted(out, key=lambda i: (i["dia"], i["usuario"].nome))


def avisar_comemoracoes(db: Session, tenant_id: int, hoje: date) -> int:
    cfg = service.config(db, tenant_id)
    if not (cfg.aviso_aniversario or cfg.aviso_tempo_casa):
        return 0
    novos = []
    for i in comemoracoes(db, tenant_id, hoje, nascimento=cfg.aviso_aniversario, casa=cfg.aviso_tempo_casa):
        ja = db.scalar(select(AvisoComemoracao.id).where(AvisoComemoracao.usuario_id == i["usuario"].id,
                                                         AvisoComemoracao.tipo == i["tipo"], AvisoComemoracao.data == hoje))
        if not ja:
            novos.append(i)
    if not novos:
        return 0
    destinos = sorted({u.email.strip() for u in service.colaboradores(db, tenant_id) if u.ativo and (u.email or "").strip()})
    if not destinos:
        return 0
    ident = db.get(Identidade, tenant_id)
    escritorio = ident.nome_exibicao if ident else "nossa equipe"
    nomes = ", ".join(i["usuario"].nome.split(" ")[0] for i in novos)
    assunto = (f"🎂 Hoje é dia de parabéns: {nomes}" if all(i["tipo"] == "nascimento" for i in novos)
               else f"🎉 Dia de comemorar: {nomes}")
    corpo_html = emails.html_comemoracao(novos, escritorio, cfg.aviso_mensagem)
    texto = "\n".join(f"{i['usuario'].nome}: {'aniversário' if i['tipo'] == 'nascimento' else str(i['anos']) + ' ano(s) de casa'}"
                      for i in novos)
    try:
        with db.begin_nested():
            for i in novos:
                db.add(AvisoComemoracao(tenant_id=tenant_id, usuario_id=i["usuario"].id, tipo=i["tipo"], data=hoje))
            db.flush()
    except IntegrityError:  # outra rodada gravou ao mesmo tempo: ela avisa
        return 0
    # cópia oculta: a equipe recebe sem expor a lista inteira
    mail.enviar([destinos[0]], assunto, texto, config=db.get(ConfigNotificacao, tenant_id), cco=destinos[1:] or None,
                html=f"<!doctype html><html><body>{corpo_html}</body></html>")
    return len(novos)


def enviar_extratos(db: Session, tenant_id: int, agora: datetime, forcar: bool = False) -> dict:
    """Envia o e-mail de pagamento da competência (mês anterior) a quem tem verba e e-mail. Devolve o resumo."""
    cfg = service.config(db, tenant_id)
    hoje = agora.date()
    competencia = service.competencia_anterior(hoje)
    if not forcar:
        if not cfg.email_ativo:
            return {"situacao": "desligado"}
        if hoje.day < cfg.email_dia or (hoje.day == cfg.email_dia and agora.hour < cfg.email_hora):
            return {"situacao": "fora do dia"}
        if cfg.email_ultima_competencia == competencia:
            return {"situacao": "já enviado"}
    modelo = db.get(RhModeloEmail, cfg.email_modelo_id) if cfg.email_modelo_id else None
    modelo = modelo or emails.modelo_padrao(db, tenant_id)
    enviados = falhas = 0
    desligados = {f.usuario_id for f in service.fichas(db, tenant_id).values() if f.data_demissao and f.data_demissao < competencia}
    for u in service.colaboradores(db, tenant_id):
        if not u.ativo or u.id in desligados or not (u.email or "").strip():
            continue
        if not service.verbas_do_mes(db, u.id, competencia)[0]:
            continue
        reg = emails.enviar(db, u, assunto=modelo.assunto, corpo=modelo.corpo, competencia=competencia, modelo=modelo,
                            autor=None, anexar_recibo=modelo.anexar_recibo, automatico=True)
        enviados += bool(reg.sucesso)
        falhas += not reg.sucesso
    cfg.email_ultima_competencia = competencia
    db.flush()
    return {"situacao": "enviado", "competencia": competencia.isoformat(), "enviados": enviados, "falhas": falhas}


def rotina_diaria(db: Session, tenant_id: int, agora: datetime | None = None) -> dict:
    """Ponto de entrada do worker. Grava o que fez (commit) e devolve o resumo."""
    agora = agora or datetime.now()
    resumo: dict = {}
    try:
        resumo["email_pagamento"] = enviar_extratos(db, tenant_id, agora)
        db.commit()
    except Exception:
        db.rollback()
        log.exception("RH: falha no e-mail de pagamento agendado (escritório %s)", tenant_id)
        resumo["email_pagamento"] = {"situacao": "erro"}
    try:
        resumo["comemoracoes"] = avisar_comemoracoes(db, tenant_id, agora.date())
        db.commit()
    except Exception:
        db.rollback()
        log.exception("RH: falha no aviso de comemorações (escritório %s)", tenant_id)
        resumo["comemoracoes"] = "erro"
    return resumo

