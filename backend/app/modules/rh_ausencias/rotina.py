"""Rotina diária do pacote (o worker chama uma vez por dia por escritório).

- Todo dia: cria os períodos aquisitivos que nasceram (aniversário de admissão) e refaz o saldo.
- Toda segunda (como no RCA): aprovadores do RH (+ e-mails de cópia) recebem as férias vencendo/vencidas; quem decide
  pedidos pendentes há mais de 2 dias recebe o lembrete; cada responsável recebe os itens de onboarding atrasados.
- Todo dia: o responsável recebe os itens de onboarding que vencem hoje.
Nada aqui grava aviso enviado: o envio é por dia da semana, então rodar duas vezes no mesmo dia repete o e-mail.
"""

import logging
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import Usuario
from app.modules.rh_ausencias import comum, ferias, onboarding
from app.modules.rh_ausencias.feriados import Calendario
from app.modules.rh_ausencias.models import PENDENTE, Ausencia, ItemOnboarding, PeriodoAquisitivo, ProcessoOnboarding

log = logging.getLogger(__name__)


def _ferias_em_risco(db: Session, tenant_id: int, hoje: date) -> list[tuple[Usuario, PeriodoAquisitivo, str]]:
    alerta = comum.config(db, tenant_id).dias_alerta_vencimento
    risco = []
    for u in comum.colaboradores(db, tenant_id):
        for p in db.scalars(select(PeriodoAquisitivo).where(PeriodoAquisitivo.usuario_id == u.id)
                            .order_by(PeriodoAquisitivo.inicio)):
            st = ferias.status_periodo(p, hoje, alerta)
            if st in ("vencendo", "vencido"):
                risco.append((u, p, st))
    return risco


def rotina_diaria(db: Session, tenant_id: int, hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    ferias.garantir_tipos(db, tenant_id)
    cal = Calendario(db, tenant_id)
    for u in comum.colaboradores(db, tenant_id):
        if u.data_admissao:
            ferias.recalcular(db, tenant_id, u, hoje, cal)
    db.flush()
    cfg = comum.config(db, tenant_id)
    out = {"periodos_em_risco": 0, "avisos_ferias": 0, "lembretes_pedidos": 0, "avisos_onboarding": 0}

    risco = _ferias_em_risco(db, tenant_id, hoje)
    out["periodos_em_risco"] = len(risco)
    segunda = hoje.weekday() == 0
    if segunda and risco:
        linhas = [f"- {u.nome}: {p.saldo} dia(s), tirar até {ferias.limite_concessivo(p):%d/%m/%Y} "
                  f"({ferias.STATUS_PERIODO[st]})" for u, p, st in risco]
        destinos = comum.emails_de(db, cfg.aprovadores_ids or []) + list(cfg.emails_avisos or [])
        destinos += comum.emails_de(db, {comum.gestor_id(db, u.id) for u, _, _ in risco})
        if not destinos:
            destinos = comum.emails_de(db, [u.id for u in comum.colaboradores(db, tenant_id)
                                            if u.acesso_sistema and u.pode("rh_ausencias.aprovar")])
        if comum.avisar(db, tenant_id, destinos, f"{len(risco)} período(s) de férias vencendo ou vencidos",
                        "Férias vencendo ou vencidas (cada período deve ser tirado nos 12 meses seguintes):\n\n"
                        + "\n".join(linhas) + f"\n\nVeja em RH › Férias e ausências: {comum.link('/rh/ferias')}"):
            out["avisos_ferias"] = 1

    if segunda:
        limite = hoje - timedelta(days=2)
        pendentes = [a for a in db.scalars(select(Ausencia).where(Ausencia.tenant_id == tenant_id, Ausencia.status == PENDENTE))
                     if a.criado_em and a.criado_em.date() <= limite]
        por_pessoa: dict[int, list[Ausencia]] = {}
        for a in pendentes:
            for uid in ferias.destinatarios(db, tenant_id, a):
                por_pessoa.setdefault(uid, []).append(a)
        nomes = comum.nomes(db, {a.usuario_id for a in pendentes})
        for uid, lista in por_pessoa.items():
            linhas = "\n".join(f"- {nomes.get(a.usuario_id, '')}: {a.tipo.nome} de {a.data_inicio:%d/%m/%Y} a "
                               f"{a.data_fim:%d/%m/%Y}" for a in lista)
            if comum.avisar(db, tenant_id, comum.emails_de(db, [uid]), f"{len(lista)} pedido(s) esperando a sua decisão",
                            f"Pedidos de ausência pendentes há mais de 2 dias:\n\n{linhas}\n\n"
                            f"Decida em Meu RH: {comum.link('/meu-rh')}"):
                out["lembretes_pedidos"] += 1

    itens = list(db.scalars(select(ItemOnboarding).join(ProcessoOnboarding, ProcessoOnboarding.id == ItemOnboarding.processo_id).where(
        ProcessoOnboarding.tenant_id == tenant_id, ProcessoOnboarding.status == "andamento", ItemOnboarding.status == "pendente",
        ItemOnboarding.responsavel_id.is_not(None), ItemOnboarding.prazo <= hoje)))
    avisar_itens = [i for i in itens if i.prazo == hoje or (segunda and i.prazo < hoje)]
    por_resp: dict[int, list[ItemOnboarding]] = {}
    for i in avisar_itens:
        por_resp.setdefault(i.responsavel_id, []).append(i)
    nomes = comum.nomes(db, {i.processo.usuario_id for i in avisar_itens})
    for rid, lista in por_resp.items():
        linhas = "\n".join(f"- {i.titulo} ({onboarding.ROTULO_TIPO[i.processo.tipo].split(' (')[0]} de "
                           f"{nomes.get(i.processo.usuario_id, '')}, prazo {i.prazo:%d/%m/%Y})" for i in lista)
        if comum.avisar(db, tenant_id, comum.emails_de(db, [rid]), f"{len(lista)} item(ns) de onboarding/desligamento para você",
                        f"Itens que vencem hoje ou estão atrasados:\n\n{linhas}\n\nMarque como feito em Meu RH: "
                        f"{comum.link('/meu-rh')}"):
            out["avisos_onboarding"] += 1
    db.commit()
    return out
