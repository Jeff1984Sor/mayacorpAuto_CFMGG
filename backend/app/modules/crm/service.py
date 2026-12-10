"""Regras do Comercial: seeds do funil, conversão do prospect, movimentos da oportunidade, próxima ação como Tarefa
e os indicadores por período (calculados na leitura, nunca gravados)."""

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from statistics import median

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import agora
from app.modules.crm.models import ORIGENS, CrmEtapa, CrmEvento, CrmMotivoPerda, CrmOportunidade
from app.modules.rpa_nfse.models import Tomador

ETAPAS_PADRAO = [("Contato inicial", 10, "#7C8FFF"), ("Reunião / diagnóstico", 30, "#1E2D6B"),
                 ("Proposta enviada", 60, "#F5A623"), ("Negociação", 80, "#1A8F5E")]
MOTIVOS_PADRAO = ["Preço", "Escolheu outro escritório", "Desistiu", "Sem retorno", "Conflito de interesses", "Outro"]
DIAS_PARADA = 15  # oportunidade aberta sem movimento há mais que isso aparece em "Hoje" como parada
ZERO = Decimal("0")


class RegraCrm(Exception):
    """Regra do comercial violada: a rota responde 400 com a mensagem."""


# ------------------------------------------------------------------------------------------------ funil
def garantir_seeds(db: Session, tenant_id: int) -> None:
    """Funil e motivos de perda padrão de escritório de advocacia, na primeira leitura (idempotente)."""
    if not db.scalar(select(CrmEtapa.id).where(CrmEtapa.tenant_id == tenant_id).limit(1)):
        for i, (nome, prob, cor) in enumerate(ETAPAS_PADRAO):
            db.add(CrmEtapa(tenant_id=tenant_id, nome=nome, ordem=i, probabilidade=prob, cor=cor))
    if not db.scalar(select(CrmMotivoPerda.id).where(CrmMotivoPerda.tenant_id == tenant_id).limit(1)):
        for i, nome in enumerate(MOTIVOS_PADRAO):
            db.add(CrmMotivoPerda(tenant_id=tenant_id, nome=nome, ordem=i))
    db.flush()


def etapas(db: Session, tenant_id: int, so_ativas: bool = True) -> list[CrmEtapa]:
    garantir_seeds(db, tenant_id)
    sel = select(CrmEtapa).where(CrmEtapa.tenant_id == tenant_id)
    if so_ativas:
        sel = sel.where(CrmEtapa.ativo.is_(True))
    return list(db.scalars(sel.order_by(CrmEtapa.ordem, CrmEtapa.id)))


def validar_funil(lista: list[dict]) -> None:
    """≥ 2 etapas ativas, nomes únicos, probabilidade 0–100. Ganha/Perdida são resultados, não etapas."""
    ativas = [e for e in lista if e.get("ativo", True)]
    if len(ativas) < 2:
        raise RegraCrm("O funil precisa de pelo menos 2 etapas ativas.")
    nomes = [e["nome"].strip().lower() for e in lista]
    if len(set(nomes)) != len(nomes):
        raise RegraCrm("Há etapas com o mesmo nome.")
    if any(n in ("ganha", "ganho", "perdida", "perdido") for n in nomes):
        raise RegraCrm("\"Ganha\" e \"Perdida\" são resultados da oportunidade, não etapas do funil.")
    if any(not 0 <= int(e["probabilidade"]) <= 100 for e in lista):
        raise RegraCrm("A probabilidade vai de 0 a 100%.")


# ------------------------------------------------------------------------------------------------ eventos
def evento(db: Session, tenant_id: int, tomador_id: int, tipo: str, texto: str, usuario_id: int | None,
           oportunidade_id: int | None = None) -> None:
    db.add(CrmEvento(tenant_id=tenant_id, tomador_id=tomador_id, oportunidade_id=oportunidade_id, tipo=tipo, texto=texto,
                     usuario_id=usuario_id, quando=agora()))


# ------------------------------------------------------------------------------------------------ prospect ↔ cliente
def converter(db: Session, t: Tomador, usuario_id: int | None, quando: date | None = None, como: str = "") -> None:
    """O prospect vira cliente: some do Comercial › Prospects (fica em "Convertidos") e passa a aparecer em tudo de
    cliente. Grava quando e quem (base do indicador "convertidos no período")."""
    if not t.eh_prospect:
        raise RegraCrm(f"{t.nome} já é cliente.")
    t.eh_prospect = False
    t.convertido_em = quando or date.today()
    t.convertido_por_id = usuario_id
    t.ativo = True
    evento(db, t.tenant_id, t.id, "convertido", f"Convertido em cliente{como}.", usuario_id)


def converter_automatico(db: Session, t: Tomador | None, como: str) -> None:
    """Prospect que recebeu o que só cliente recebe por um caminho sem tela (importação de sistema anterior, NFS-e
    emitida no lote, cadastro do admin): a conversão é registrada com o motivo, sem duplicar o cadastro."""
    if t is not None and t.eh_prospect:
        converter(db, t, None, como=f" ({como})")


def voltar_a_prospect(db: Session, t: Tomador, usuario_id: int) -> None:
    """Só o administrador, e só se nada foi faturado ou contratado para o cliente."""
    from app.modules.faturamento.models import Contrato
    from app.modules.rpa_nfse.models import Fatura, Nfse

    if t.eh_prospect:
        raise RegraCrm(f"{t.nome} já é prospect.")
    for modelo, rotulo in ((Contrato, "contrato"), (Fatura, "fatura"), (Nfse, "nota fiscal")):
        if db.scalar(select(modelo.id).where(modelo.tomador_id == t.id).limit(1)):
            raise RegraCrm(f"{t.nome} já tem {rotulo}: um cliente com faturamento não volta a ser prospect.")
    t.eh_prospect = True
    t.convertido_em = None
    t.convertido_por_id = None
    t.prospect_desde = t.prospect_desde or date.today()
    evento(db, t.tenant_id, t.id, "reaberto", "Voltou a ser prospect (administrador).", usuario_id)


# ------------------------------------------------------------------------------------------------ oportunidade
def _movimentou(op: CrmOportunidade, quando: date | None = None) -> None:
    op.ultima_movimentacao = quando or date.today()


def mover(db: Session, op: CrmOportunidade, etapa: CrmEtapa, usuario_id: int | None) -> bool:
    if op.situacao != "aberta":
        raise RegraCrm("A oportunidade está encerrada: reabra antes de mudar a etapa.")
    if etapa.tenant_id != op.tenant_id or not etapa.ativo:
        raise RegraCrm("Etapa não encontrada.")
    if op.etapa_id == etapa.id:
        return False
    op.etapa_id = etapa.id
    op.entrou_etapa_em = date.today()
    _movimentou(op)
    evento(db, op.tenant_id, op.tomador_id, "etapa", f"Etapa: {etapa.nome} ({etapa.probabilidade}%).", usuario_id, op.id)
    return True


def ganhar(db: Session, op: CrmOportunidade, usuario_id: int | None, valor: Decimal | None, quando: date | None) -> None:
    if op.situacao != "aberta":
        raise RegraCrm("A oportunidade já está encerrada.")
    op.situacao = "ganha"
    op.fechada_em = quando or date.today()
    op.valor_fechado = valor if valor is not None else op.valor_estimado
    op.motivo_perda_id = None
    _movimentou(op, op.fechada_em)
    concluir_tarefa(db, op)
    evento(db, op.tenant_id, op.tomador_id, "ganha", f"Ganha: R$ {op.valor_fechado:,.2f}.".replace(",", "X").replace(".", ",")
           .replace("X", "."), usuario_id, op.id)


def perder(db: Session, op: CrmOportunidade, usuario_id: int | None, motivo: CrmMotivoPerda | None, observacao: str | None,
           quando: date | None) -> None:
    if op.situacao != "aberta":
        raise RegraCrm("A oportunidade já está encerrada.")
    if motivo is None or motivo.tenant_id != op.tenant_id:
        raise RegraCrm("Informe o motivo da perda.")
    op.situacao = "perdida"
    op.fechada_em = quando or date.today()
    op.motivo_perda_id = motivo.id
    op.perda_observacao = observacao
    op.valor_fechado = None
    _movimentou(op, op.fechada_em)
    concluir_tarefa(db, op)
    evento(db, op.tenant_id, op.tomador_id, "perdida", f"Perdida: {motivo.nome}." + (f" {observacao}" if observacao else ""),
           usuario_id, op.id)


def reabrir(db: Session, op: CrmOportunidade, usuario_id: int | None) -> None:
    if op.situacao == "aberta":
        raise RegraCrm("A oportunidade já está aberta.")
    anterior = op.situacao
    op.situacao = "aberta"
    op.fechada_em = None
    op.valor_fechado = None
    op.motivo_perda_id = None
    op.perda_observacao = None
    _movimentou(op)
    evento(db, op.tenant_id, op.tomador_id, "reaberta", f"Reaberta (estava {anterior}).", usuario_id, op.id)


# ------------------------------------------------------------------------------------------------ próxima ação → Tarefa
def sincronizar_tarefa(db: Session, op: CrmOportunidade, nome_prospect: str, usuario_id: int | None) -> None:
    """A próxima ação da oportunidade aberta é uma Tarefa do responsável (Cadastros › Tarefas, etiqueta "Comercial"):
    assim ela entra na agenda e no contador de tarefas de quem vai fazer. Sem próxima ação, a tarefa é cancelada."""
    from app.modules.faturamento.models import StatusTarefa, Tarefa, TipoTarefa

    tarefa = db.get(Tarefa, op.tarefa_id) if op.tarefa_id else None
    if op.situacao != "aberta" or not (op.proxima_acao or "").strip():
        if tarefa is not None and tarefa.status in (StatusTarefa.a_fazer, StatusTarefa.em_andamento):
            tarefa.status = StatusTarefa.cancelada
        return
    titulo = f"Comercial · {nome_prospect}: {op.proxima_acao}"[:200]
    if tarefa is None or tarefa.status in (StatusTarefa.concluida, StatusTarefa.cancelada):
        tarefa = Tarefa(tenant_id=op.tenant_id, caso_id=None, titulo=titulo, tipo=TipoTarefa.outro, etiquetas=["Comercial"],
                        criado_por_id=usuario_id)
        db.add(tarefa)
    tarefa.titulo = titulo
    tarefa.descricao = f"Oportunidade: {op.titulo}"
    tarefa.prazo = op.proxima_acao_data
    tarefa.responsavel_id = op.responsavel_id
    db.flush()
    op.tarefa_id = tarefa.id


def concluir_tarefa(db: Session, op: CrmOportunidade) -> None:
    from app.modules.faturamento.models import StatusTarefa, Tarefa

    tarefa = db.get(Tarefa, op.tarefa_id) if op.tarefa_id else None
    if tarefa is not None and tarefa.status in (StatusTarefa.a_fazer, StatusTarefa.em_andamento):
        tarefa.status = StatusTarefa.concluida
        tarefa.concluida_em = date.today()


# ------------------------------------------------------------------------------------------------ períodos
PRESETS = ("mes", "mes_anterior", "trimestre", "semestre", "ano", "12m", "personalizado")


def _fim_mes(d: date) -> date:
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def _somar_meses(d: date, n: int) -> date:
    m = d.month - 1 + n
    ano, mes = d.year + m // 12, m % 12 + 1
    return date(ano, mes, min(d.day, calendar.monthrange(ano, mes)[1]))


def periodo(preset: str | None, de: date | None, ate: date | None, hoje: date | None = None) -> tuple[date, date]:
    """Este mês · Mês anterior · Trimestre · Semestre · Este ano · Últimos 12 meses · Personalizado (de/até)."""
    h = hoje or date.today()
    p = preset or "mes"
    if p == "personalizado" or (de and ate and not preset):
        if not de or not ate:
            raise RegraCrm("Informe o início e o fim do período.")
        if ate < de:
            raise RegraCrm("O fim do período deve ser igual ou posterior ao início.")
        return de, ate
    if p == "mes":
        return h.replace(day=1), _fim_mes(h)
    if p == "mes_anterior":
        ini = _somar_meses(h.replace(day=1), -1)
        return ini, _fim_mes(ini)
    if p == "trimestre":
        ini = date(h.year, 3 * ((h.month - 1) // 3) + 1, 1)
        return ini, _fim_mes(_somar_meses(ini, 2))
    if p == "semestre":
        ini = date(h.year, 1 if h.month <= 6 else 7, 1)
        return ini, _fim_mes(_somar_meses(ini, 5))
    if p == "ano":
        return date(h.year, 1, 1), date(h.year, 12, 31)
    if p == "12m":
        return _somar_meses(h.replace(day=1), -11), _fim_mes(h)
    raise RegraCrm("Período desconhecido.")


def anterior(de: date, ate: date) -> tuple[date, date]:
    """O período anterior equivalente: meses inteiros recuam o mesmo nº de meses; senão, o mesmo nº de dias."""
    if de.day == 1 and ate == _fim_mes(ate):
        meses = (ate.year - de.year) * 12 + ate.month - de.month + 1
        ini = _somar_meses(de, -meses)
        return ini, _fim_mes(_somar_meses(ini, meses - 1))
    dias = (ate - de).days + 1
    return de - timedelta(days=dias), de - timedelta(days=1)


def meses_do_periodo(de: date, ate: date) -> list[str]:
    out, d = [], de.replace(day=1)
    while d <= ate:
        out.append(f"{d.year:04d}-{d.month:02d}")
        d = _somar_meses(d, 1)
    return out


# ------------------------------------------------------------------------------------------------ indicadores
@dataclass
class Filtros:
    responsavel_id: int | None = None
    area_id: int | None = None
    origem: str | None = None


def _ops(db: Session, tenant_id: int, f: Filtros) -> list[CrmOportunidade]:
    sel = select(CrmOportunidade).where(CrmOportunidade.tenant_id == tenant_id)
    if f.responsavel_id:
        sel = sel.where(CrmOportunidade.responsavel_id == f.responsavel_id)
    if f.area_id:
        sel = sel.where(CrmOportunidade.area_id == f.area_id)
    if f.origem:
        sel = sel.where(CrmOportunidade.origem == f.origem)
    return list(db.scalars(sel))


def _prospects(db: Session, tenant_id: int, f: Filtros) -> list[Tomador]:
    """Todo cadastro que passou pelo comercial: prospect hoje ou convertido (com data)."""
    sel = select(Tomador).where(Tomador.tenant_id == tenant_id,
                                (Tomador.eh_prospect.is_(True)) | (Tomador.convertido_em.is_not(None)))
    if f.responsavel_id:
        sel = sel.where(Tomador.prospect_responsavel_id == f.responsavel_id)
    if f.origem:
        sel = sel.where(Tomador.prospect_origem == f.origem)
    return list(db.scalars(sel))


def _dentro(d: date | None, de: date, ate: date) -> bool:
    return d is not None and de <= d <= ate


def _pct(a: Decimal | int, b: Decimal | int) -> Decimal | None:
    return (Decimal(a) * 100 / Decimal(b)).quantize(Decimal("0.1")) if b else None


def _ini_prospect(t: Tomador) -> date | None:
    return t.prospect_desde or (t.criado_em.date() if t.criado_em else None)


def _numeros(ops: list[CrmOportunidade], prospects: list[Tomador], prob: dict[int, int], de: date, ate: date) -> dict:
    novos = [t for t in prospects if _dentro(_ini_prospect(t), de, ate)]
    convertidos = [t for t in prospects if _dentro(t.convertido_em, de, ate)]
    criadas = [o for o in ops if _dentro(o.aberta_em, de, ate)]
    ganhas = [o for o in ops if o.situacao == "ganha" and _dentro(o.fechada_em, de, ate)]
    perdidas = [o for o in ops if o.situacao == "perdida" and _dentro(o.fechada_em, de, ate)]
    abertas = [o for o in ops if o.situacao == "aberta"]
    v_ganho = sum((o.valor_fechado or ZERO for o in ganhas), ZERO)
    ciclos = [(o.fechada_em - o.aberta_em).days for o in ganhas if o.fechada_em and o.aberta_em]
    ciclo_conv = [(t.convertido_em - _ini_prospect(t)).days for t in convertidos if _ini_prospect(t)]
    # taxa de conversão: convertidos ÷ (convertidos + prospects novos do período que não converteram até o fim dele)
    ainda = [t for t in novos if t.convertido_em is None or t.convertido_em > ate]
    return {
        "prospects_novos": len(novos),
        "convertidos": len(convertidos),
        "taxa_conversao_prospects": _pct(len(convertidos), len(convertidos) + len(ainda)),
        "tempo_medio_conversao": round(sum(ciclo_conv) / len(ciclo_conv), 1) if ciclo_conv else None,
        "oportunidades_criadas": len(criadas),
        "ganhas": len(ganhas),
        "valor_ganho": v_ganho,
        "perdidas": len(perdidas),
        "valor_perdido": sum((o.valor_estimado or ZERO for o in perdidas), ZERO),
        "abertas": len(abertas),
        "valor_aberto": sum((o.valor_estimado or ZERO for o in abertas), ZERO),
        "ponderado": sum(((o.valor_estimado or ZERO) * prob.get(o.etapa_id or 0, 0) / 100 for o in abertas), ZERO)
        .quantize(Decimal("0.01")),
        "taxa_ganho": _pct(len(ganhas), len(ganhas) + len(perdidas)),
        "ticket_medio": (v_ganho / len(ganhas)).quantize(Decimal("0.01")) if ganhas else None,
        "ciclo_medio": round(sum(ciclos) / len(ciclos), 1) if ciclos else None,
        "ciclo_mediano": median(ciclos) if ciclos else None,
    }


FORMULAS = {
    "prospects_novos": "Prospects cadastrados no período (data de entrada no comercial).",
    "convertidos": "Prospects convertidos em cliente no período (pela data de conversão).",
    "taxa_conversao_prospects": "Convertidos ÷ (convertidos + prospects novos do período não convertidos até o fim dele) × 100.",
    "tempo_medio_conversao": "Média de dias entre a entrada no comercial e a conversão, dos convertidos no período.",
    "oportunidades_criadas": "Oportunidades abertas no período.",
    "ganhas": "Oportunidades ganhas no período (data de fechamento). Valor = Σ valor fechado.",
    "perdidas": "Oportunidades perdidas no período (data de fechamento). Valor = Σ valor estimado.",
    "abertas": "Oportunidades em aberto hoje. Ponderado = Σ valor estimado × probabilidade da etapa.",
    "taxa_ganho": "Ganhas ÷ (ganhas + perdidas) no período × 100.",
    "ticket_medio": "Σ valor fechado das ganhas ÷ nº de ganhas no período.",
    "ciclo": "Dias entre a abertura e o ganho, das ganhas no período (média e mediana).",
}


def _variacao(atual, anterior_) -> Decimal | None:
    if atual is None or anterior_ in (None, 0):
        return None
    return ((Decimal(str(atual)) - Decimal(str(anterior_))) * 100 / abs(Decimal(str(anterior_)))).quantize(Decimal("0.1"))


def indicadores(db: Session, tenant_id: int, de: date, ate: date, f: Filtros | None = None) -> dict:
    f = f or Filtros()
    lista_etapas = etapas(db, tenant_id, so_ativas=False)
    prob = {e.id: e.probabilidade for e in lista_etapas}
    ops = _ops(db, tenant_id, f)
    prospects = _prospects(db, tenant_id, f)
    a_de, a_ate = anterior(de, ate)
    atual = _numeros(ops, prospects, prob, de, ate)
    antes = _numeros(ops, prospects, prob, a_de, a_ate)
    variacao = {k: _variacao(v, antes.get(k)) for k, v in atual.items()
                if k not in ("abertas", "valor_aberto", "ponderado")}  # em aberto é "hoje": não compara

    nomes_t = {t.id: t.nome for t in db.scalars(select(Tomador).where(Tomador.id.in_({o.tomador_id for o in ops})))} if ops else {}
    motivos = {m.id: m.nome for m in db.scalars(select(CrmMotivoPerda).where(CrmMotivoPerda.tenant_id == tenant_id))}
    from app.core.models import Usuario
    from app.modules.faturamento.models import AreaAtuacao

    usuarios = {u.id: u.nome for u in db.scalars(select(Usuario).where(Usuario.tenant_id == tenant_id))}
    areas = {a.id: a.nome for a in db.scalars(select(AreaAtuacao).where(AreaAtuacao.tenant_id == tenant_id))}

    # evolução mensal no período
    meses = meses_do_periodo(de, ate)
    serie = {m: {"mes": m, "novos": 0, "convertidos": 0, "ganhas": 0, "perdidas": 0, "valor_ganho": ZERO} for m in meses}

    def mes(d: date | None) -> str | None:
        return f"{d.year:04d}-{d.month:02d}" if d else None

    for t in prospects:
        if _dentro(_ini_prospect(t), de, ate) and mes(_ini_prospect(t)) in serie:
            serie[mes(_ini_prospect(t))]["novos"] += 1
        if _dentro(t.convertido_em, de, ate) and mes(t.convertido_em) in serie:
            serie[mes(t.convertido_em)]["convertidos"] += 1
    for o in ops:
        if o.situacao in ("ganha", "perdida") and _dentro(o.fechada_em, de, ate) and mes(o.fechada_em) in serie:
            s = serie[mes(o.fechada_em)]
            s["ganhas" if o.situacao == "ganha" else "perdidas"] += 1
            if o.situacao == "ganha":
                s["valor_ganho"] += o.valor_fechado or ZERO

    perdas: dict[str, dict] = {}
    for o in ops:
        if o.situacao == "perdida" and _dentro(o.fechada_em, de, ate):
            nome = motivos.get(o.motivo_perda_id or 0, "Sem motivo")
            p = perdas.setdefault(nome, {"nome": nome, "qtd": 0, "valor": ZERO})
            p["qtd"] += 1
            p["valor"] += o.valor_estimado or ZERO

    por_origem: dict[str, dict] = {}
    for t in prospects:
        if _dentro(_ini_prospect(t), de, ate) or _dentro(t.convertido_em, de, ate):
            k = t.prospect_origem or "nao_informada"
            x = por_origem.setdefault(k, {"origem": k, "nome": ORIGENS.get(k, "Não informada"), "prospects": 0, "convertidos": 0})
            x["prospects"] += 1 if _dentro(_ini_prospect(t), de, ate) else 0
            x["convertidos"] += 1 if _dentro(t.convertido_em, de, ate) else 0

    por_etapa = []
    for e in [e for e in lista_etapas if e.ativo]:
        abertas = [o for o in ops if o.situacao == "aberta" and o.etapa_id == e.id]
        valor = sum((o.valor_estimado or ZERO for o in abertas), ZERO)
        por_etapa.append({"etapa_id": e.id, "nome": e.nome, "cor": e.cor, "probabilidade": e.probabilidade, "qtd": len(abertas),
                          "valor": valor, "ponderado": (valor * e.probabilidade / 100).quantize(Decimal("0.01"))})

    por_resp: dict[int, dict] = {}
    for o in ops:
        if o.situacao == "aberta":
            k = o.responsavel_id or 0
            r = por_resp.setdefault(k, {"responsavel_id": o.responsavel_id, "nome": usuarios.get(k, "Sem responsável"),
                                        "qtd": 0, "valor": ZERO, "ponderado": ZERO})
            r["qtd"] += 1
            r["valor"] += o.valor_estimado or ZERO
            r["ponderado"] += ((o.valor_estimado or ZERO) * prob.get(o.etapa_id or 0, 0) / 100).quantize(Decimal("0.01"))

    por_area: dict[int, dict] = {}
    for o in ops:
        if o.situacao == "ganha" and _dentro(o.fechada_em, de, ate):
            k = o.area_id or 0
            a = por_area.setdefault(k, {"area_id": o.area_id, "nome": areas.get(k, "Sem área"), "qtd": 0, "valor": ZERO})
            a["qtd"] += 1
            a["valor"] += o.valor_fechado or ZERO

    convertidos_lista = sorted(
        [{"id": t.id, "nome": t.nome, "convertido_em": t.convertido_em, "origem": t.prospect_origem,
          "responsavel": usuarios.get(t.prospect_responsavel_id or 0)} for t in prospects if _dentro(t.convertido_em, de, ate)],
        key=lambda x: x["convertido_em"], reverse=True)
    ganhas_lista = sorted(
        [{"id": o.id, "tomador_id": o.tomador_id, "titulo": o.titulo, "cliente": nomes_t.get(o.tomador_id),
          "fechada_em": o.fechada_em, "valor_fechado": o.valor_fechado or ZERO, "responsavel": usuarios.get(o.responsavel_id or 0)}
         for o in ops if o.situacao == "ganha" and _dentro(o.fechada_em, de, ate)],
        key=lambda x: x["fechada_em"], reverse=True)

    return {
        "de": de, "ate": ate, "anterior_de": a_de, "anterior_ate": a_ate,
        "atual": atual, "anterior": antes, "variacao": variacao, "formulas": FORMULAS,
        "serie": list(serie.values()),
        "perdas_por_motivo": sorted(perdas.values(), key=lambda x: (-x["qtd"], x["nome"])),
        "por_origem": sorted(por_origem.values(), key=lambda x: -(x["prospects"] + x["convertidos"])),
        "por_etapa": por_etapa,
        "por_responsavel": sorted(por_resp.values(), key=lambda x: -x["ponderado"]),
        "ganhas_por_area": sorted(por_area.values(), key=lambda x: -x["valor"]),
        "convertidos_lista": convertidos_lista,
        "ganhas_lista": ganhas_lista,
    }


# ------------------------------------------------------------------------------------------------ estágio do prospect
def estagio(abertas: list[CrmOportunidade], fechadas: list[CrmOportunidade], ordem: dict[int, int], t: Tomador) -> str:
    """Coluna do prospect no kanban, derivada das oportunidades (não há um campo próprio, para não ter duas verdades):
    convertido · etapa da oportunidade aberta mais avançada · perdido (só perdidas) · sem oportunidade."""
    if not t.eh_prospect:
        return "convertido"
    if abertas:
        principal = max(abertas, key=lambda o: (ordem.get(o.etapa_id or 0, -1), o.valor_estimado or ZERO, -o.id))
        return f"etapa:{principal.etapa_id}" if principal.etapa_id else "sem_oportunidade"
    if fechadas and all(o.situacao == "perdida" for o in fechadas):
        return "perdido"
    return "sem_oportunidade"


def principal(abertas: list[CrmOportunidade], ordem: dict[int, int]) -> CrmOportunidade | None:
    return max(abertas, key=lambda o: (ordem.get(o.etapa_id or 0, -1), o.valor_estimado or ZERO, -o.id)) if abertas else None


def contar_por_tomador(db: Session, tenant_id: int) -> dict[int, int]:
    return dict(db.execute(select(CrmOportunidade.tomador_id, func.count()).where(CrmOportunidade.tenant_id == tenant_id)
                           .group_by(CrmOportunidade.tomador_id)).all())
