"""Onboarding (admissão) e desligamento: modelos de checklist e o checklist de cada colaborador.

Como no RCA: o modelo tem itens com responsável (RH, gestor direto, TI, o próprio colaborador ou outra pessoa) e
prazo em dias a partir da data de referência (admissão ou desligamento; negativo = antes). Ao iniciar, os itens são
copiados para o processo com a pessoa e a data já resolvidas, e cada responsável recebe um e-mail com o que é dele.
O processo só é concluído sem itens obrigatórios pendentes.
"""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import agora
from app.core.models import Usuario
from app.modules.rh_ausencias import comum
from app.modules.rh_ausencias.comum import RegraRH
from app.modules.rh_ausencias.models import ItemModeloChecklist, ItemOnboarding, ModeloChecklist, ProcessoOnboarding

ROTULO_TIPO = {"onboarding": "Onboarding (admissão)", "desligamento": "Desligamento"}
ROTULO_RESP = {"rh": "RH", "gestor": "Gestor direto", "ti": "TI", "colaborador": "O próprio colaborador",
               "outro": "Outra pessoa"}

MODELOS_PADRAO = {
    ("Admissão padrão", "onboarding"): [
        ("Receber documentos de admissão", "rh", -5),
        ("Criar acesso ao sistema e e-mail", "ti", -1),
        ("Separar equipamento e entregar com o termo", "ti", 0),
        ("Apresentar a equipe e o escritório", "gestor", 0),
        ("Ler o manual do escritório", "colaborador", 7),
        ("Conversa de acompanhamento (30 dias)", "gestor", 30),
    ],
    ("Desligamento padrão", "desligamento"): [
        ("Recolher equipamento e documentos", "ti", 0),
        ("Bloquear acessos (sistema, e-mail, tribunais)", "ti", 0),
        ("Transferir casos e tarefas", "gestor", -2),
        ("Calcular e pagar verbas", "rh", 5),
    ],
}


def garantir_modelos(db: Session, tenant_id: int) -> None:
    if db.scalar(select(ModeloChecklist.id).where(ModeloChecklist.tenant_id == tenant_id).limit(1)):
        return
    for (nome, tipo), itens in MODELOS_PADRAO.items():
        m = ModeloChecklist(tenant_id=tenant_id, nome=nome, tipo=tipo, ativo=True)
        m.itens = [ItemModeloChecklist(ordem=i, titulo=t, responsavel_tipo=r, prazo_dias=p, obrigatorio=True)
                   for i, (t, r, p) in enumerate(itens, 1)]
        db.add(m)
    db.flush()


def progresso(p: ProcessoOnboarding) -> int:
    if not p.itens:
        return 0
    return int(sum(1 for i in p.itens if i.status != "pendente") * 100 / len(p.itens))


def pode_concluir(p: ProcessoOnboarding) -> bool:
    return not any(i.obrigatorio and i.status == "pendente" for i in p.itens)


def resolver_responsavel(db: Session, tenant_id: int, im: ItemModeloChecklist, colaborador: Usuario, quem_iniciou: Usuario) -> int:
    cfg = comum.config(db, tenant_id)
    rh = cfg.responsavel_rh_id or quem_iniciou.id
    if im.responsavel_tipo == "colaborador":
        return colaborador.id
    if im.responsavel_tipo == "gestor":
        return comum.gestor_id(db, colaborador.id) or rh
    if im.responsavel_tipo == "ti":
        return cfg.responsavel_ti_id or rh
    if im.responsavel_tipo == "outro":
        return im.responsavel_id or rh
    return rh


def iniciar(db: Session, tenant_id: int, user: Usuario, *, usuario_id: int, modelo_id: int,
            data_referencia: date | None) -> ProcessoOnboarding:
    colab = comum.usuario(db, tenant_id, usuario_id)
    if not colab:
        raise RegraRH("Colaborador não encontrado.")
    m = db.get(ModeloChecklist, modelo_id)
    if not m or m.tenant_id != tenant_id:
        raise RegraRH("Modelo não encontrado.")
    if not m.itens:
        raise RegraRH("O modelo não tem itens. Cadastre os itens antes de iniciar.")
    if db.scalar(select(ProcessoOnboarding.id).where(ProcessoOnboarding.usuario_id == colab.id, ProcessoOnboarding.tipo == m.tipo,
                                           ProcessoOnboarding.status == "andamento").limit(1)):
        raise RegraRH(f"{colab.nome} já tem um {ROTULO_TIPO[m.tipo].lower()} em andamento.")
    ref = data_referencia or (colab.data_admissao if m.tipo == "onboarding" else None) or date.today()
    p = ProcessoOnboarding(tenant_id=tenant_id, usuario_id=colab.id, tipo=m.tipo, modelo_id=m.id, nome=m.nome, data_referencia=ref,
                 status="andamento", iniciado_por_id=user.id)
    p.itens = [ItemOnboarding(ordem=im.ordem, titulo=im.titulo, descricao=im.descricao, obrigatorio=im.obrigatorio,
                            responsavel_id=resolver_responsavel(db, tenant_id, im, colab, user),
                            prazo=ref + timedelta(days=im.prazo_dias), status="pendente") for im in m.itens]
    db.add(p)
    db.flush()
    por_resp: dict[int, list[ItemOnboarding]] = {}
    for i in p.itens:
        if i.responsavel_id:
            por_resp.setdefault(i.responsavel_id, []).append(i)
    for rid, itens in por_resp.items():
        linhas = "\n".join(f"- {i.titulo} (até {i.prazo:%d/%m/%Y})" for i in itens)
        comum.avisar(db, tenant_id, comum.emails_de(db, [rid]),
                     f"itens do {ROTULO_TIPO[p.tipo].split(' (')[0].lower()} de {colab.nome} para você",
                     f"Você é responsável por:\n{linhas}\n\nVeja e marque como feito em Meu RH: {comum.link('/meu-rh')}")
    return p


def marcar_item(db: Session, user: Usuario, it: ItemOnboarding, acao: str, observacao: str | None = None) -> ItemOnboarding:
    if it.processo.status != "andamento":
        raise RegraRH("Este checklist já foi encerrado.")
    if acao == "reabrir":
        it.status, it.concluido_por_id, it.concluido_em = "pendente", None, None
    elif acao in ("concluir", "nao_aplica"):
        if acao == "nao_aplica" and it.obrigatorio and not (observacao or "").strip():
            raise RegraRH("Diga por que o item obrigatório não se aplica.")
        it.status = "concluido" if acao == "concluir" else "nao_aplica"
        it.concluido_por_id, it.concluido_em = user.id, agora()
    else:
        raise RegraRH("Ação inválida.")
    if observacao is not None:
        it.observacao = observacao.strip()[:255] or None
    db.flush()
    return it


def concluir(db: Session, tenant_id: int, p: ProcessoOnboarding) -> ProcessoOnboarding:
    if p.status != "andamento":
        raise RegraRH("Este checklist já foi encerrado.")
    if not pode_concluir(p):
        raise RegraRH("Ainda há itens obrigatórios pendentes.")
    p.status, p.concluido_em = "concluido", agora()
    colab = db.get(Usuario, p.usuario_id)
    if p.tipo == "onboarding":
        comum.avisar(db, tenant_id, comum.emails_de(db, [colab.id]), "sua integração foi concluída",
                     f"Olá, {colab.nome}. Seu processo de integração foi concluído. Boas-vindas!")
    return p


def atrasados(db: Session, tenant_id: int, hoje: date | None = None) -> list[ItemOnboarding]:
    hoje = hoje or date.today()
    return list(db.scalars(select(ItemOnboarding).join(ProcessoOnboarding, ProcessoOnboarding.id == ItemOnboarding.processo_id).where(
        ProcessoOnboarding.tenant_id == tenant_id, ProcessoOnboarding.status == "andamento", ItemOnboarding.status == "pendente",
        ItemOnboarding.prazo < hoje).order_by(ItemOnboarding.prazo)))
