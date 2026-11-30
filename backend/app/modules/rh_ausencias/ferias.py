"""Férias e ausências: pedido, aprovação, períodos aquisitivos e saldo (regras do RCA, reescritas para o MayaJus).

- Cada 12 meses de casa (a partir de `usuario.data_admissao`) formam um período aquisitivo com direito a
  `dias_por_periodo` dias (regra no tipo que desconta das férias: 30 corridos, como na CLT, ou dias úteis).
- O período deve ser gozado em até 12 meses depois do fim (limite concessivo). Faltando `dias_alerta_vencimento`
  dias (padrão 60) ele fica "vencendo"; passou do limite com saldo, "vencido".
- O saldo de hoje conta só os períodos já completos, menos o que está pendente. Para datas de um período ainda não
  completado existe a "Reserva de férias" (não confere saldo; ao ser aprovada, vira Férias).
- `recalcular` refaz o saldo do zero (idempotente): cada férias aprovada abate do período mais antigo com saldo que já
  tinha começado quando ela começou.
"""

from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import tenancy
from app.core.db import agora
from app.core.models import Usuario
from app.modules.rh_ausencias import comum
from app.modules.rh_ausencias.comum import RegraRH
from app.modules.rh_ausencias.feriados import Calendario
from app.modules.rh_ausencias.models import (
    ABERTAS,
    APROVADA,
    CANCELADA,
    PENDENTE,
    RECUSADA,
    AndamentoAusencia,
    Ausencia,
    PeriodoAquisitivo,
    TipoAusencia,
)

ANEXO_MAX = 15 * 1024 * 1024
EXTENSOES = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".doc", ".docx", ".heic"}

# nome, código, desconta férias, exige anexo, exige aprovação, cor, reserva
TIPOS_PADRAO = [
    ("Férias", "ferias", True, False, True, "#1A8F5E", False),
    ("Reserva de férias", "reserva_ferias", False, False, True, "#7C8FFF", True),
    ("Atestado médico", "atestado", False, True, False, "#C94343", False),
    ("Folga / compensação", "folga", False, False, True, "#1E2D6B", False),
    ("Day off", "day_off", False, False, True, "#0EA5E9", False),
    ("Home office", "home_office", False, False, True, "#6A1B9A", False),
    ("Licença (maternidade, paternidade, casamento, luto)", "licenca", False, True, True, "#00838F", False),
    ("Falta justificada", "falta_justificada", False, False, True, "#F5A623", False),
    ("Falta não justificada", "falta", False, False, False, "#616161", False),
]

STATUS_PERIODO = {"em_aquisicao": "Em aquisição", "disponivel": "Disponível", "vencendo": "Vencendo",
                  "vencido": "Vencido", "quitado": "Quitado"}
ROTULO_STATUS = {PENDENTE: "pendente", APROVADA: "aprovada", RECUSADA: "recusada", CANCELADA: "cancelada"}


# ------------------------------------------------------------------ tipos
def garantir_tipos(db: Session, tenant_id: int) -> None:
    """Na primeira leitura cria os tipos do RCA (o escritório edita à vontade)."""
    if db.scalar(select(TipoAusencia.id).where(TipoAusencia.tenant_id == tenant_id).limit(1)):
        return
    for nome, codigo, desconta, anexo, aprov, cor, reserva in TIPOS_PADRAO:
        db.add(TipoAusencia(tenant_id=tenant_id, nome=nome, codigo=codigo, desconta_ferias=desconta, exige_anexo=anexo,
                            exige_aprovacao=aprov, cor=cor, reserva_de_ferias=reserva, dias_por_periodo=30,
                            contagem="corridos", aprovadores_ids=[], ativo=True, sistema=True))
    db.flush()


def tipo_ferias(db: Session, tenant_id: int) -> TipoAusencia | None:
    """O tipo que desconta do saldo: guarda a regra do direito (dias por período e contagem)."""
    garantir_tipos(db, tenant_id)
    return db.scalar(select(TipoAusencia).where(TipoAusencia.tenant_id == tenant_id, TipoAusencia.desconta_ferias,
                                                TipoAusencia.ativo).order_by(TipoAusencia.id).limit(1))


def _regra(db: Session, tenant_id: int) -> tuple[int, str]:
    t = tipo_ferias(db, tenant_id)
    return (t.dias_por_periodo, t.contagem) if t else (30, "corridos")


# ------------------------------------------------------------------ períodos aquisitivos
def mais_um_ano(d: date) -> date:
    try:
        return d.replace(year=d.year + 1)
    except ValueError:  # 29/02
        return d.replace(year=d.year + 1, day=28)


def limite_concessivo(p: PeriodoAquisitivo) -> date:
    """Até quando as férias do período devem ser tiradas: 12 meses depois do fim."""
    return mais_um_ano(p.fim)


def status_periodo(p: PeriodoAquisitivo, hoje: date, alerta: int = 60) -> str:
    if p.saldo == 0:
        return "quitado"
    if hoje <= p.fim:
        return "em_aquisicao"
    lim = limite_concessivo(p)
    if hoje > lim:
        return "vencido"
    if (lim - hoje).days <= alerta:
        return "vencendo"
    return "disponivel"


def garantir_periodos(db: Session, tenant_id: int, u: Usuario, hoje: date | None = None) -> list[PeriodoAquisitivo]:
    """Cria os períodos que faltam desde a admissão até hoje (ou a demissão). Idempotente."""
    hoje = hoje or date.today()
    if not u.data_admissao:
        return []
    direito, _ = _regra(db, tenant_id)
    existentes = {p.inicio: p for p in db.scalars(select(PeriodoAquisitivo).where(PeriodoAquisitivo.usuario_id == u.id))}
    fim_vinculo = comum.data_demissao(db, u.id) or hoje
    inicio, esperados = u.data_admissao, set()
    while inicio <= fim_vinculo:
        fim = mais_um_ano(inicio) - timedelta(days=1)
        esperados.add(inicio)
        if inicio not in existentes:
            p = PeriodoAquisitivo(tenant_id=tenant_id, usuario_id=u.id, inicio=inicio, fim=fim, dias_direito=direito,
                                  dias_usados=0)
            db.add(p)
            existentes[inicio] = p
        inicio = fim + timedelta(days=1)
    # admissão corrigida na ficha: períodos fora da nova contagem não valem mais (o saldo é refeito em seguida)
    for ini in [i for i in existentes if i not in esperados]:
        p = existentes.pop(ini)
        if p.id:
            db.delete(p)
    db.flush()
    return sorted(existentes.values(), key=lambda p: p.inicio)


def dias_que_contam(a: Ausencia, contagem: str) -> int:
    return a.dias_uteis if contagem == "uteis" else a.dias_corridos


def calcular_dias(a: Ausencia, cal: Calendario) -> None:
    a.dias_corridos = max((a.data_fim - a.data_inicio).days + 1, 1)
    a.dias_uteis = cal.dias_uteis(a.data_inicio, a.data_fim)


def recalcular(db: Session, tenant_id: int, u: Usuario, hoje: date | None = None, cal: Calendario | None = None) -> int:
    """Refaz o saldo de férias do colaborador do zero. Devolve os dias que não couberam em período nenhum."""
    cal = cal or Calendario(db, tenant_id)
    periodos = garantir_periodos(db, tenant_id, u, hoje)
    direito, contagem = _regra(db, tenant_id)
    for p in periodos:
        p.dias_direito, p.dias_usados = direito, 0
    sobra = 0
    ferias = db.scalars(select(Ausencia).join(TipoAusencia, TipoAusencia.id == Ausencia.tipo_id).where(
        Ausencia.usuario_id == u.id, Ausencia.status == APROVADA, TipoAusencia.desconta_ferias)
        .order_by(Ausencia.data_inicio, Ausencia.id))
    for a in ferias:
        calcular_dias(a, cal)
        restante, primeiro = dias_que_contam(a, contagem), None
        for p in periodos:
            if restante <= 0 or p.inicio > a.data_inicio:
                break
            usar = min(p.dias_direito - p.dias_usados, restante)
            if usar > 0:
                p.dias_usados += usar
                restante -= usar
                primeiro = primeiro or p
        sobra += restante
        a.periodo_id = primeiro.id if primeiro else None
    db.flush()
    return sobra


def saldo_disponivel(db: Session, tenant_id: int, u: Usuario, *, excluir_id: int | None = None,
                     hoje: date | None = None) -> int:
    """Saldo de hoje: só os períodos já completos, menos os outros pedidos de férias pendentes."""
    hoje = hoje or date.today()
    _, contagem = _regra(db, tenant_id)
    periodos = garantir_periodos(db, tenant_id, u, hoje)
    saldo = sum(p.saldo for p in periodos if p.fim < hoje)
    pend = db.scalars(select(Ausencia).join(TipoAusencia, TipoAusencia.id == Ausencia.tipo_id).where(
        Ausencia.usuario_id == u.id, Ausencia.status == PENDENTE, TipoAusencia.desconta_ferias))
    return max(saldo - sum(dias_que_contam(a, contagem) for a in pend if a.id != excluir_id), 0)


def resumo_pessoa(db: Session, tenant_id: int, u: Usuario, hoje: date | None = None) -> dict:
    """Saldo, períodos e alertas de uma pessoa (ficha, Meu RH, tela de saldos)."""
    hoje = hoje or date.today()
    alerta = comum.config(db, tenant_id).dias_alerta_vencimento
    recalcular(db, tenant_id, u, hoje)
    periodos = sorted(db.scalars(select(PeriodoAquisitivo).where(PeriodoAquisitivo.usuario_id == u.id)),
                      key=lambda p: p.inicio)
    linhas = []
    for p in periodos:
        st = status_periodo(p, hoje, alerta)
        linhas.append({"id": p.id, "inicio": p.inicio, "fim": p.fim, "dias_direito": p.dias_direito,
                       "dias_usados": p.dias_usados, "saldo": p.saldo, "limite": limite_concessivo(p), "status": st,
                       "status_rotulo": STATUS_PERIODO[st]})
    adquiridos = [x for x in linhas if x["status"] != "em_aquisicao"]
    pendentes = [x for x in adquiridos if x["saldo"] > 0]
    direito, contagem = _regra(db, tenant_id)
    return {
        "usuario_id": u.id, "nome": u.nome, "data_admissao": u.data_admissao,
        "saldo": sum(x["saldo"] for x in adquiridos),
        "disponivel_para_pedir": saldo_disponivel(db, tenant_id, u, hoje=hoje),
        "proximo_vencimento": pendentes[0]["limite"] if pendentes else None,
        "em_aquisicao": next((x for x in linhas if x["status"] == "em_aquisicao"), None),
        "alerta": any(x["status"] in ("vencendo", "vencido") for x in linhas),
        "vencido": any(x["status"] == "vencido" for x in linhas),
        "dias_por_periodo": direito, "contagem": contagem, "periodos": linhas,
    }


# ------------------------------------------------------------------ pedido
def _conflito(db: Session, a: Ausencia) -> Ausencia | None:
    return db.scalar(select(Ausencia).where(
        Ausencia.usuario_id == a.usuario_id, Ausencia.status.in_(ABERTAS), Ausencia.data_inicio <= a.data_fim,
        Ausencia.data_fim >= a.data_inicio, Ausencia.id != (a.id or 0)).limit(1))


def validar(db: Session, tenant_id: int, a: Ausencia, *, tem_anexo: bool, cal: Calendario, hoje: date | None = None) -> None:
    hoje = hoje or date.today()
    if a.data_fim < a.data_inicio:
        raise RegraRH("O fim não pode ser antes do início.")
    if a.meio_periodo and a.data_fim != a.data_inicio:
        raise RegraRH("Meio período vale para um dia só.")
    tipo = a.tipo
    if not tipo.ativo:
        raise RegraRH(f"O tipo {tipo.nome} está desativado.")
    if tipo.exige_anexo and not tem_anexo:
        raise RegraRH(f"{tipo.nome} exige anexo (ex.: o atestado).")
    if c := _conflito(db, a):
        raise RegraRH(f"Já existe {c.tipo.nome} {ROTULO_STATUS[c.status]} de {c.data_inicio:%d/%m/%Y} a "
                      f"{c.data_fim:%d/%m/%Y}.")
    calcular_dias(a, cal)
    if tipo.desconta_ferias:
        _, contagem = _regra(db, tenant_id)
        u = db.get(Usuario, a.usuario_id)
        if not u.data_admissao:
            raise RegraRH("Sem data de admissão na ficha: o RH precisa preencher antes de pedir férias.")
        saldo = saldo_disponivel(db, tenant_id, u, excluir_id=a.id, hoje=hoje)
        pedido = dias_que_contam(a, contagem)
        if pedido > saldo:
            unidade = "dia(s) útil(eis)" if contagem == "uteis" else "dia(s)"
            proximo = db.scalar(select(PeriodoAquisitivo).where(PeriodoAquisitivo.usuario_id == u.id,
                                                                PeriodoAquisitivo.fim >= hoje)
                                .order_by(PeriodoAquisitivo.inicio).limit(1))
            dica = (f" O próximo período fecha em {proximo.fim:%d/%m/%Y} e libera mais {proximo.dias_direito} dias."
                    if proximo else "")
            if db.scalar(select(TipoAusencia.id).where(TipoAusencia.tenant_id == tenant_id, TipoAusencia.reserva_de_ferias,
                                                       TipoAusencia.ativo).limit(1)):
                dica += (" Para datas de um período que você ainda não completou, peça uma \"Reserva de férias\": "
                         "o RH confere com a equipe e aprova.")
            raise RegraRH(f"Saldo de férias insuficiente: {saldo} {unidade} disponível(is) hoje, pedido de {pedido} "
                          f"{unidade}.{dica}")


def salvar_anexo(a: Ausencia, nome: str, conteudo: bytes) -> tuple[str, str]:
    ext = Path(nome or "").suffix.lower()
    if ext not in EXTENSOES:
        raise RegraRH("Envie PDF, imagem ou documento do Word.")
    if len(conteudo) > ANEXO_MAX:
        raise RegraRH("Anexo grande demais (máximo 15 MB).")
    pasta = tenancy.pasta_base() / "rh" / "ausencias" / str(a.id)
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"{agora():%Y%m%d%H%M%S%f}{ext}"
    destino.write_bytes(conteudo)
    return str(destino), (Path(nome).name or destino.name)[:255]


def registrar(db: Session, a: Ausencia, tipo: str, autor_id: int | None, texto: str | None = None,
              anexo: tuple[str, bytes] | None = None) -> AndamentoAusencia:
    an = AndamentoAusencia(tipo=tipo, autor_id=autor_id, texto=(texto or "").strip() or None)
    if anexo:
        an.anexo_path, an.anexo_nome = salvar_anexo(a, *anexo)
    a.andamentos.append(an)
    db.flush()
    return an


def destinatarios(db: Session, tenant_id: int, a: Ausencia) -> list[int]:
    """Quem recebe (e decide) o pedido: aprovadores do tipo › aprovadores do RH › gestor da ficha › quem tem a permissão."""
    ids = list(a.tipo.aprovadores_ids or []) or list(comum.config(db, tenant_id).aprovadores_ids or [])
    if not ids and (g := comum.gestor_id(db, a.usuario_id)):
        ids = [g]
    if not ids:
        ids = [u.id for u in comum.colaboradores(db, tenant_id) if u.acesso_sistema and u.pode("rh_ausencias.aprovar")]
    return [i for i in dict.fromkeys(ids) if i != a.usuario_id]


def pode_decidir(db: Session, tenant_id: int, user: Usuario, a: Ausencia) -> bool:
    """Ninguém decide o próprio pedido (salvo o administrador). Tipo com aprovadores próprios: só eles. Nos demais:
    quem tem a permissão de aprovar, os aprovadores do RH (Configurações) e o gestor direto da ficha."""
    if a.usuario_id == user.id and not user.administrador:
        return False
    if a.tipo.aprovadores_ids:
        return user.id in a.tipo.aprovadores_ids or user.administrador
    return (user.pode("rh_ausencias.aprovar") or user.id in (comum.config(db, tenant_id).aprovadores_ids or [])
            or comum.gestor_id(db, a.usuario_id) == user.id)


def pendentes_para(db: Session, tenant_id: int, user: Usuario) -> list[Ausencia]:
    """Pedidos pendentes que esta pessoa decide."""
    lista = db.scalars(select(Ausencia).where(Ausencia.tenant_id == tenant_id, Ausencia.status == PENDENTE)
                       .order_by(Ausencia.data_inicio))
    return [a for a in lista if pode_decidir(db, tenant_id, user, a)]


def _periodo_txt(a: Ausencia) -> str:
    if a.data_inicio == a.data_fim:
        return f"{a.data_inicio:%d/%m/%Y}" + (" (meio período)" if a.meio_periodo else "")
    return f"{a.data_inicio:%d/%m/%Y} a {a.data_fim:%d/%m/%Y}"


def _dias_txt(a: Ausencia) -> str:
    return f"{a.dias_uteis} dia(s) útil(eis), {a.dias_corridos} corrido(s)"


def criar_pedido(db: Session, tenant_id: int, autor: Usuario, *, usuario_id: int, tipo_id: int, inicio: date, fim: date,
                 meio_periodo: bool = False, observacao: str | None = None, anexo: tuple[str, bytes] | None = None,
                 substituto_id: int | None = None, hoje: date | None = None) -> Ausencia:
    garantir_tipos(db, tenant_id)
    u = comum.usuario(db, tenant_id, usuario_id)
    if not u:
        raise RegraRH("Colaborador não encontrado.")
    tipo = db.get(TipoAusencia, tipo_id)
    if not tipo or tipo.tenant_id != tenant_id:
        raise RegraRH("Tipo de ausência não encontrado.")
    if substituto_id and not comum.usuario(db, tenant_id, substituto_id):
        raise RegraRH("Substituto não encontrado.")
    cal = Calendario(db, tenant_id)
    a = Ausencia(tenant_id=tenant_id, usuario_id=u.id, tipo=tipo, tipo_id=tipo.id, data_inicio=inicio, data_fim=fim,
                 meio_periodo=meio_periodo, observacao=(observacao or "").strip() or None, status=PENDENTE,
                 solicitado_por_id=autor.id, substituto_id=substituto_id)
    validar(db, tenant_id, a, tem_anexo=bool(anexo), cal=cal, hoje=hoje)
    db.add(a)
    db.flush()
    texto = f"{tipo.nome} de {_periodo_txt(a)}: {_dias_txt(a)}."
    if autor.id != u.id:
        texto = f"Registrado por {autor.nome} em nome de {u.nome}. " + texto
    if a.observacao:
        texto += f"\nObservação: {a.observacao}"
    registrar(db, a, "pedido", autor.id, texto, anexo)
    if not tipo.exige_aprovacao:
        aprovar(db, tenant_id, autor, a, "Aprovação automática (o tipo não exige aprovação).", avisar=False, hoje=hoje)
    else:
        para = comum.emails_de(db, destinatarios(db, tenant_id, a))
        comum.avisar(db, tenant_id, para, f"pedido de {tipo.nome} de {u.nome}",
                     f"{u.nome} pediu {tipo.nome} de {_periodo_txt(a)} ({_dias_txt(a)}).\n\n"
                     f"Observação: {a.observacao or '-'}\n\nAprove ou recuse em: {comum.link('/rh/ferias?pedido=' + str(a.id))}")
    return a


def aprovar(db: Session, tenant_id: int, user: Usuario, a: Ausencia, motivo: str | None = None, *,
            substituto_id: int | None = None, avisar: bool = True, hoje: date | None = None) -> Ausencia:
    if a.status != PENDENTE:
        raise RegraRH("Este pedido já foi decidido.")
    if substituto_id:
        if not comum.usuario(db, tenant_id, substituto_id) or substituto_id == a.usuario_id:
            raise RegraRH("Substituto inválido.")
        a.substituto_id = substituto_id
    if a.tipo.reserva_de_ferias and (ferias := tipo_ferias(db, tenant_id)):
        nota = f"Reserva de férias aprovada em {date.today():%d/%m/%Y}."
        a.observacao = f"{a.observacao}\n{nota}" if a.observacao else nota
        a.tipo, a.tipo_id = ferias, ferias.id
    a.status, a.decidido_por_id, a.decidido_em = APROVADA, user.id, agora()
    a.motivo_decisao = (motivo or "").strip()[:255] or None
    calcular_dias(a, Calendario(db, tenant_id))
    db.flush()
    if a.tipo.desconta_ferias:
        recalcular(db, tenant_id, db.get(Usuario, a.usuario_id), hoje)
    registrar(db, a, "aprovado", user.id, motivo)
    if avisar:
        _avisar_colaborador(db, tenant_id, a, motivo)
    return a


def recusar(db: Session, tenant_id: int, user: Usuario, a: Ausencia, motivo: str) -> Ausencia:
    if a.status != PENDENTE:
        raise RegraRH("Este pedido já foi decidido.")
    if not (motivo or "").strip():
        raise RegraRH("Informe o motivo da recusa.")
    a.status, a.decidido_por_id, a.decidido_em, a.motivo_decisao = RECUSADA, user.id, agora(), motivo.strip()[:255]
    registrar(db, a, "recusado", user.id, motivo)
    _avisar_colaborador(db, tenant_id, a, motivo)
    return a


def cancelar(db: Session, tenant_id: int, user: Usuario, a: Ausencia, motivo: str | None, *, eh_rh: bool,
             hoje: date | None = None) -> Ausencia:
    hoje = hoje or date.today()
    if a.status not in ABERTAS:
        raise RegraRH("Este pedido não está aberto.")
    if not eh_rh and a.usuario_id != user.id:
        raise RegraRH("Só o próprio colaborador ou o RH cancela o pedido.")
    if a.status == APROVADA and a.data_inicio <= hoje and not eh_rh:
        raise RegraRH("Ausência já iniciada só pode ser cancelada pelo RH.")
    devolve = a.status == APROVADA and a.tipo.desconta_ferias
    a.status = CANCELADA
    registrar(db, a, "cancelado", user.id, motivo)
    if devolve:
        recalcular(db, tenant_id, db.get(Usuario, a.usuario_id), hoje)
    if a.usuario_id != user.id:
        _avisar_colaborador(db, tenant_id, a, motivo)
    return a


def mensagem(db: Session, tenant_id: int, user: Usuario, a: Ausencia, texto: str | None,
             anexo: tuple[str, bytes] | None) -> AndamentoAusencia:
    if not (texto or "").strip() and not anexo:
        raise RegraRH("Escreva a mensagem ou anexe um arquivo.")
    an = registrar(db, a, "mensagem", user.id, texto, anexo)
    u = db.get(Usuario, a.usuario_id)
    ids = destinatarios(db, tenant_id, a) if user.id == a.usuario_id else [a.usuario_id]
    comum.avisar(db, tenant_id, comum.emails_de(db, ids), f"nova mensagem no pedido de {a.tipo.nome} de {u.nome}",
                 f"{user.nome} escreveu no pedido de {a.tipo.nome} ({_periodo_txt(a)}):\n\n{(texto or '(anexo)').strip()}\n\n"
                 f"Responda em: {comum.link('/meu-rh' if user.id != a.usuario_id else '/rh/ferias?pedido=' + str(a.id))}")
    return an


def _avisar_colaborador(db: Session, tenant_id: int, a: Ausencia, motivo: str | None) -> None:
    comum.avisar(db, tenant_id, comum.emails_de(db, [a.usuario_id]), f"seu pedido de {a.tipo.nome} foi {ROTULO_STATUS[a.status]}",
                 f"Pedido de {a.tipo.nome} de {_periodo_txt(a)}: {ROTULO_STATUS[a.status]}."
                 + (f"\nMotivo: {motivo.strip()}" if motivo and motivo.strip() else "")
                 + f"\n\nHistórico do pedido em Meu RH: {comum.link('/meu-rh')}")


def lancar_ja_tiradas(db: Session, tenant_id: int, user: Usuario, uid: int, linhas: list[dict]) -> dict:
    """Férias tiradas antes do sistema: entram aprovadas, sem e-mail, e abatem do período mais antigo."""
    u = comum.usuario(db, tenant_id, uid)
    if not u:
        raise RegraRH("Colaborador não encontrado.")
    tipo = tipo_ferias(db, tenant_id)
    if not tipo:
        raise RegraRH("Não há tipo de ausência ativo que desconte das férias.")
    cal = Calendario(db, tenant_id)
    criadas, erros = 0, []
    for n, lin in enumerate(linhas, 1):
        ini, fim = lin.get("inicio"), lin.get("fim")
        if not ini or not fim or fim < ini:
            erros.append(f"Linha {n}: datas inválidas.")
            continue
        a = Ausencia(tenant_id=tenant_id, usuario_id=u.id, tipo=tipo, tipo_id=tipo.id, data_inicio=ini, data_fim=fim,
                     status=APROVADA, solicitado_por_id=user.id, decidido_por_id=user.id, decidido_em=agora(),
                     observacao=(lin.get("observacao") or "").strip() or "Férias já tiradas, lançadas pelo RH.")
        if c := _conflito(db, a):
            erros.append(f"Linha {n}: já existe {c.tipo.nome} de {c.data_inicio:%d/%m/%Y} a {c.data_fim:%d/%m/%Y}.")
            continue
        calcular_dias(a, cal)
        db.add(a)
        db.flush()
        registrar(db, a, "aprovado", user.id, "Férias já tiradas, lançadas pelo RH (antes do sistema).")
        criadas += 1
    if not u.data_admissao:
        erros.append("Sem data de admissão: preencha na ficha para o sistema abater dos períodos.")
    sobra = recalcular(db, tenant_id, u, cal=cal)
    return {"criadas": criadas, "erros": erros, "sobra": sobra}


# ------------------------------------------------------------------ quem está fora / calendário
def fora_em(db: Session, tenant_id: int, dia: date) -> list[Ausencia]:
    return list(db.scalars(select(Ausencia).where(Ausencia.tenant_id == tenant_id, Ausencia.status == APROVADA,
                                                  Ausencia.data_inicio <= dia, Ausencia.data_fim >= dia)
                           .order_by(Ausencia.data_inicio)))


def no_intervalo(db: Session, tenant_id: int, de: date, ate: date, *, com_pendentes: bool = True) -> list[Ausencia]:
    status = [APROVADA, PENDENTE] if com_pendentes else [APROVADA]
    lista = db.scalars(select(Ausencia).where(Ausencia.tenant_id == tenant_id, Ausencia.status.in_(status),
                                              Ausencia.data_inicio <= ate, Ausencia.data_fim >= de)
                       .order_by(Ausencia.data_inicio))
    # reserva de férias só entra no calendário depois de aprovada (aí já virou Férias)
    return [a for a in lista if not (a.status == PENDENTE and a.tipo.reserva_de_ferias)]


def aniversarios(db: Session, tenant_id: int, de: date, ate: date) -> list[dict]:
    out = []
    for u in comum.colaboradores(db, tenant_id):
        nasc = comum.nascimento(db, u.id)
        if not nasc:
            continue
        for ano in range(de.year, ate.year + 1):
            try:
                d = nasc.replace(year=ano)
            except ValueError:
                d = date(ano, 2, 28)
            if de <= d <= ate:
                out.append({"data": d, "usuario_id": u.id, "nome": u.nome})
    return out
