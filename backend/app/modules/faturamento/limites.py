"""Limites da regra por hora (como no sistema antigo): mínimo/máximo por faturamento, banco de horas, crédito do
cliente e limite (teto ou estimativa) da regra inteira. Tudo é opcional e desligado por padrão: regra sem limites cobra
exatamente como antes.

"Faturamento" = as horas DESTA regra que entram juntas numa revisão / fatura (o que o usuário escolheu em Itens a
faturar, ou o que está ativo na revisão), já com as faixas aplicadas. O cálculo é um só (`calcular`) e roda nos três
lugares: Itens a faturar (sobre tudo o que está pendente da regra no período), a revisão (refeito a cada alteração) e a
fatura (refeito na hora de aprovar / faturar direto, com os saldos daquele momento).

Ordem do cálculo (v = valor das horas da regra neste faturamento):
1. Máximo excedido (v > máximo):
   - banco de horas: o excedente não é cobrado (linha negativa) e entra no banco da regra; com "limite de crédito do
     banco", o banco não passa desse valor e o que sobrar é desconto perdido;
   - desconto: "total" (linha de desconto), "zero" (as horas que passaram do teto saem com valor zero) ou "oculto"
     (as horas excedentes não aparecem na NH, mas ficam faturadas e nunca voltam a Itens a faturar).
   Abaixo do máximo, com banco: o saldo do banco é cobrado até completar o máximo ("Banco de horas — valores de
   faturamentos anteriores").
2. Mínimo não atingido: item "Complemento do valor mínimo". Com crédito, o complemento vira crédito do cliente;
   acima do mínimo, o crédito é abatido ("Crédito de faturamentos anteriores") sem descer do mínimo.
3. Limite da regra (soma de todas as faturas não canceladas da regra): "limitar" corta o que passar (zero, oculto ou
   desconto); "estimativa" não limita nada, só acompanha (faturado × estimado, aviso a partir de 80%).

Saldos (banco e crédito) são o extrato `RegraSaldoMov` (nunca um saldo gravado): os movimentos nascem quando a fatura
é gerada e cancelar a fatura lança o estorno. A revisão só mostra o cálculo.

Nada é cobrado duas vezes: as linhas novas são do tipo "limite", com chave `lim:<regra>:<tipo>` (na fatura,
`chave_cobranca` = `lim:<regra>:<tipo>:<fatura>`, UNIQUE); as horas zeradas ou ocultas têm o próprio item na fatura
(o lançamento fica ligado a ele). O gross up (retenção) continua sendo aplicado depois, sobre o total da fatura.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.modules.faturamento.models import (
    FaturaItem,
    RegraCobranca,
    RegraSaldoMov,
    Revisao,
    RevisaoItem,
    StatusRevisao,
    Timesheet,
    TipoRegra,
)
from app.modules.rpa_nfse.models import Fatura, StatusFatura

CENT = Decimal("0.01")
ZERO = Decimal(0)

# tipos das linhas automáticas
BANCO = "banco"  # excedente do máximo que vai para o banco (negativa)
BANCO_USO = "bancouso"  # banco cobrado num faturamento abaixo do máximo (positiva)
DESCONTO = "desconto"  # excedente do máximo dado como desconto sobre o total (negativa)
COMPLEMENTO = "complem"  # complemento do mínimo (positiva)
CREDITO_USO = "creduso"  # crédito do cliente abatido (negativa)
TETO = "teto"  # limite da regra: desconto do que passou (negativa)

ROTULOS = {"banco": "Banco de horas", "credito": "Crédito do cliente"}


def _q(v: Decimal) -> Decimal:
    return v.quantize(CENT, rounding=ROUND_HALF_UP)


def _brl(v: Decimal) -> str:
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _pct(v: Decimal) -> str:
    return f"{v:.0f}%"


def chave(regra_id: int, kind: str) -> str:
    return f"lim:{regra_id}:{kind}"


def eh_linha(chave_item: str | None) -> bool:
    return (chave_item or "").startswith("lim:")


def tem_limites(r: RegraCobranca | None) -> bool:
    return r is not None and r.tipo == TipoRegra.hora and bool(
        (r.limite_faturamento and (r.limite_minimo is not None or r.limite_maximo is not None))
        or (r.limite_regra and r.limite_regra_valor is not None))


def limita_teto(r: RegraCobranca) -> bool:
    return bool(r.limite_regra and r.limite_regra_valor is not None and r.limite_regra_modo != "estimativa")


# ---------------------------------------------------------------- saldos e faturado
def saldo(db: Session, regra_id: int, tipo: str) -> Decimal:
    """Saldo do banco de horas ou do crédito do cliente: entradas − saídas do extrato."""
    v = db.scalar(select(func.sum(case((RegraSaldoMov.sentido == "entrada", RegraSaldoMov.valor),
                                       else_=-RegraSaldoMov.valor)))
                  .where(RegraSaldoMov.regra_id == regra_id, RegraSaldoMov.tipo == tipo))
    return _q(Decimal(v or 0))


def faturado(db: Session, regra_id: int) -> Decimal:
    """Tudo o que a regra já faturou (itens de faturas não canceladas, com os descontos e complementos)."""
    v = db.scalar(select(func.sum(FaturaItem.valor)).join(Fatura, FaturaItem.fatura_id == Fatura.id)
                  .where(FaturaItem.regra_id == regra_id, Fatura.status != StatusFatura.cancelada))
    return _q(Decimal(v or 0))


def resumo(db: Session, r: RegraCobranca, neste: Decimal | None = None) -> dict | None:
    """O que a tela mostra da regra: saldos, faturado × limite/estimativa (com o % e o aviso)."""
    if not tem_limites(r) and not db.scalar(select(func.count()).select_from(RegraSaldoMov)
                                            .where(RegraSaldoMov.regra_id == r.id)):
        return None
    out: dict = {"regra_id": r.id, "descricao": r.descricao, "banco": saldo(db, r.id, "banco"),
                 "credito": saldo(db, r.id, "credito"), "banco_limite": r.limite_banco_valor if r.limite_banco else None,
                 "teto": None, "teto_modo": None, "faturado": None, "pct": None, "neste": neste, "pct_com_este": None,
                 "alerta": None, "texto": None}
    if r.limite_regra and r.limite_regra_valor is not None:
        teto, ja = r.limite_regra_valor, faturado(db, r.id)
        out.update(teto=teto, teto_modo=r.limite_regra_modo or "limitar", faturado=ja)
        if teto > 0:
            out["pct"] = _q(ja * 100 / teto)
            com = ja + (neste or ZERO)
            if neste is not None:
                out["pct_com_este"] = _q(com * 100 / teto)
            ref = com * 100 / teto
            out["alerta"] = "excedido" if ref > 100 else "atencao" if ref >= 80 else None
            nome = "estimados" if out["teto_modo"] == "estimativa" else "de limite"
            out["texto"] = f"Faturado {_brl(ja)} de {_brl(teto)} {nome} ({_pct(out['pct'])})" + (
                f"; com este faturamento, {_pct(out['pct_com_este'])}" if neste is not None else "")
    return out


# ---------------------------------------------------------------- cálculo
@dataclass
class Hora:
    chave: str
    data: date
    base: Decimal  # valor das horas (depois das faixas), antes dos limites
    valor: Decimal = ZERO
    oculto: bool = False
    textos: list[str] = field(default_factory=list)


@dataclass
class Linha:
    kind: str
    valor: Decimal
    descricao: str
    texto: str
    mov: dict | None = None  # {"tipo": banco|credito, "sentido": entrada|saida, "valor": "123.45"}


def _cortar(horas: list[Hora], corte: Decimal, modo: str, motivo: str) -> Decimal:
    """Tira `corte` das horas mais recentes (as que passaram do limite): zera (ou esconde) as que passaram inteiras e
    reduz a que cruzou o limite. Devolve o que não deu para tirar das horas."""
    for h in sorted(horas, key=lambda h: (h.data, h.chave), reverse=True):
        if corte <= 0:
            break
        if h.valor <= 0:
            if modo == "oculto" and not h.oculto:
                h.oculto = True
                h.textos.append(f"Não demonstrada na nota: {motivo}.")
            continue
        tira = min(h.valor, corte)
        h.valor -= tira
        corte -= tira
        if h.valor == 0:
            h.oculto = modo == "oculto"
            h.textos.append(f"{'Não demonstrada na nota' if h.oculto else 'Valor zerado'}: {motivo} "
                            f"(seria {_brl(h.base)}).")
        else:
            h.textos.append(f"Valor reduzido em {_brl(tira)}: {motivo}.")
    return corte


def calcular(db: Session, r: RegraCobranca, horas: list[Hora]) -> tuple[list[Linha], Decimal]:
    """Aplica os limites da regra às horas de UM faturamento (mexe em `horas`) e devolve as linhas automáticas e o
    valor final da regra neste faturamento."""
    for h in horas:
        h.valor, h.oculto, h.textos = h.base, False, []
    v = sum((h.base for h in horas), ZERO)
    linhas: list[Linha] = []
    nome = r.descricao.split("\n")[0][:120]
    if r.limite_faturamento:
        mx, mn = r.limite_maximo, r.limite_minimo
        if mx is not None and v > mx:
            exc = v - mx
            base = f"Teto de {_brl(mx)} no faturamento (trabalhado {_brl(v)})"
            if (r.limite_excedente or "banco") == "banco":
                banco = saldo(db, r.id, "banco")
                cabe, cap = exc, r.limite_banco_valor if r.limite_banco else None
                if cap is not None:
                    cabe = max(min(exc, cap - banco), ZERO)
                perdido = exc - cabe
                partes = []
                if cabe:
                    partes.append(f"{_brl(cabe)} excedentes foram para o banco de horas (saldo passa a {_brl(banco + cabe)})")
                if perdido:
                    partes.append(f"{_brl(perdido)} viraram desconto: o banco chegou ao limite de crédito de "
                                  f"{_brl(cap or ZERO)}")
                linhas.append(Linha(BANCO, -exc, f"{nome} — excedente do teto do faturamento"
                                    + (" (banco de horas)" if cabe else " (desconto)"),
                                    f"{base}: {'; '.join(partes)}.",
                                    {"tipo": "banco", "sentido": "entrada", "valor": str(cabe)} if cabe else None))
            else:
                modo = r.limite_desconto or "total"
                if modo == "total":
                    linhas.append(Linha(DESCONTO, -exc, f"{nome} — desconto (teto de {_brl(mx)} no faturamento)",
                                        f"{base}: {_brl(exc)} concedidos como desconto sobre o valor total."))
                else:
                    resto = _cortar(horas, exc, modo, f"passou do teto de {_brl(mx)} do faturamento")
                    if resto > 0:
                        linhas.append(Linha(DESCONTO, -resto, f"{nome} — desconto (teto de {_brl(mx)} no faturamento)",
                                            f"{base}: {_brl(resto)} concedidos como desconto."))
            v = mx
        elif mx is not None and (r.limite_excedente or "banco") == "banco" and v < mx:
            banco = saldo(db, r.id, "banco")
            if banco > 0:
                usa = min(banco, mx - v)
                linhas.append(Linha(BANCO_USO, usa, f"{nome} — banco de horas (valores de faturamentos anteriores)",
                                    f"Faturamento abaixo do teto de {_brl(mx)}: {_brl(usa)} do banco de horas cobrados "
                                    f"agora (saldo passa a {_brl(banco - usa)}).",
                                    {"tipo": "banco", "sentido": "saida", "valor": str(usa)}))
                v += usa
        if mn is not None and v < mn:
            comp = mn - v
            credito = (r.limite_complemento or "credito") == "credito"
            linhas.append(Linha(COMPLEMENTO, comp, f"{nome} — complemento do valor mínimo",
                                f"Mínimo de {_brl(mn)} no faturamento: trabalhado {_brl(v)}, complemento de {_brl(comp)}"
                                + ("; o complemento vira crédito do cliente para os próximos faturamentos." if credito
                                   else " (sem crédito para o cliente)."),
                                {"tipo": "credito", "sentido": "entrada", "valor": str(comp)} if credito else None))
            v = mn
        elif mn is not None and v > mn:
            cred = saldo(db, r.id, "credito")
            if cred > 0:
                usa = min(cred, v - mn)
                linhas.append(Linha(CREDITO_USO, -usa, f"{nome} — crédito de faturamentos anteriores",
                                    f"Crédito do cliente (complementos do mínimo já cobrados): {_brl(usa)} abatidos, sem "
                                    f"descer do mínimo de {_brl(mn)} (saldo passa a {_brl(cred - usa)}).",
                                    {"tipo": "credito", "sentido": "saida", "valor": str(usa)}))
                v -= usa
    if limita_teto(r):
        teto, ja = r.limite_regra_valor or ZERO, faturado(db, r.id)
        livre = max(teto - ja, ZERO)
        if v > livre:
            corte = v - livre
            forma = r.limite_regra_forma or "desconto"
            motivo = f"passou do limite da regra de {_brl(teto)} (já faturado {_brl(ja)})"
            resto = _cortar(horas, corte, forma, motivo) if forma in ("zero", "oculto") else corte
            if resto > 0:
                linhas.append(Linha(TETO, -resto, f"{nome} — desconto (limite da regra de {_brl(teto)})",
                                    f"Limite da regra de {_brl(teto)}: já faturado {_brl(ja)}, cabiam {_brl(livre)}; "
                                    f"{_brl(resto)} concedidos como desconto."))
            v = livre
    return linhas, _q(v)


def _base(limite: dict | None, valor: Decimal) -> Decimal:
    try:
        return Decimal(str((limite or {})["base"]))
    except (KeyError, ArithmeticError, ValueError, TypeError):
        return valor


def _info(regra_id: int, h: Hora) -> dict:
    return {"regra": regra_id, "base": str(h.base), "texto": " ".join(h.textos) or None, "oculto": h.oculto}


def _regras(db: Session, ids) -> dict[int, RegraCobranca]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return {r.id: r for r in db.scalars(select(RegraCobranca).where(RegraCobranca.id.in_(ids))) if tem_limites(r)}


# ---------------------------------------------------------------- Itens a faturar / faturar direto
def aplicar(db: Session, itens: list) -> tuple[list, list[dict]]:
    """Itens (service.Pendente) de UM faturamento de um contrato → os mesmos itens com os limites aplicados, mais as
    linhas automáticas. Devolve também o resumo de cada regra com limites (saldos, faturado × limite)."""
    from app.modules.faturamento.service import Pendente

    saida = [p for p in itens if not eh_linha(p.chave)]
    regras = _regras(db, {p.regra_id for p in saida if p.tipo == "hora"})
    resumos = []
    for rid, r in regras.items():
        da_regra = [p for p in saida if p.tipo == "hora" and p.regra_id == rid]
        if not da_regra:
            continue
        horas = [Hora(p.chave, p.data, _base(p.limite, p.valor)) for p in da_regra]
        linhas, total = calcular(db, r, horas)
        for p, h in zip(da_regra, horas, strict=True):
            p.valor, p.limite = h.valor, _info(rid, h)
        quando = max(p.data for p in da_regra)
        for li in linhas:
            saida.append(Pendente(chave=chave(rid, li.kind), tipo="limite", contrato_id=r.contrato_id, caso_id=r.caso_id,
                                  data=quando, descricao=li.descricao, valor=_q(li.valor), regra_id=rid,
                                  limite={"regra": rid, "kind": li.kind, "texto": li.texto, "mov": li.mov,
                                          "desc": li.descricao}))
        if (res := resumo(db, r, total)) is not None:
            resumos.append(res)
    return saida, resumos


# ---------------------------------------------------------------- revisão
def recalcular_revisao(db: Session, rev: Revisao) -> list[dict]:
    """Refaz as linhas automáticas e os valores das horas da revisão (só mostra: o que vale é gravado ao virar fatura).
    Linha automática editada à mão mantém o valor digitado; excluída continua excluída."""
    if rev.aba != "honorarios" or rev.status != StatusRevisao.em_revisao:
        return []
    db.flush()
    itens = list(rev.itens)
    regras = _regras(db, {i.regra_id for i in itens if i.tipo in ("hora", "limite")})
    existentes = {i.chave: i for i in itens if i.tipo == "limite"}
    novas: set[str] = set()
    resumos = []
    for i in itens:  # hora excluída volta ao valor sem limite (se for reincluída, o cálculo refaz)
        if i.tipo == "hora" and i.excluido and i.limite:
            i.valor = _base(i.limite, i.valor)
            i.limite = {**i.limite, "texto": None, "oculto": False}
    for rid, r in regras.items():
        ativos = [i for i in itens if i.tipo == "hora" and i.regra_id == rid and not i.excluido]
        if not ativos:
            continue
        horas = [Hora(i.chave, i.data, _base(i.limite, i.valor)) for i in ativos]
        linhas, total = calcular(db, r, horas)
        for i, h in zip(ativos, horas, strict=True):
            i.valor, i.limite = h.valor, _info(rid, h)
        quando = max(i.data for i in ativos)
        for li in linhas:
            ch = chave(rid, li.kind)
            novas.add(ch)
            info = {"regra": rid, "kind": li.kind, "texto": li.texto, "mov": li.mov, "desc": li.descricao}
            valor = _q(li.valor)
            cur = existentes.get(ch)
            if cur is None:
                rev.itens.append(RevisaoItem(chave=ch, tipo="limite", regra_id=rid, caso_id=r.caso_id, data=quando,
                                             descricao=li.descricao, valor=valor, valor_original=valor, limite=info))
                continue
            if cur.valor == cur.valor_original:  # não foi editada à mão: segue o cálculo
                cur.valor = valor
            if cur.descricao == (cur.limite or {}).get("desc"):
                cur.descricao = li.descricao
            cur.valor_original, cur.limite, cur.data = valor, info, quando
        resumos.append(resumo(db, r, total))
    for ch, cur in existentes.items():
        if ch not in novas:
            rev.itens.remove(cur)
    db.flush()
    return [r for r in resumos if r]


def resumos_da_revisao(db: Session, rev: Revisao) -> list[dict]:
    """Resumo de cada regra com limites da revisão (para a tela), sem mexer nos itens."""
    regras = _regras(db, {i.regra_id for i in rev.itens if i.tipo in ("hora", "limite") and not i.excluido})
    saida = []
    for rid, r in regras.items():
        total = sum((i.valor for i in rev.itens if i.regra_id == rid and not i.excluido
                     and i.tipo in ("hora", "limite")), ZERO)
        if (res := resumo(db, r, total if rev.status == StatusRevisao.em_revisao else None)) is not None:
            saida.append(res)
    return saida


def mov_aprovado(i: RevisaoItem) -> dict | None:
    """O movimento de saldo de uma linha automática da revisão: linha editada à mão move no máximo o valor digitado."""
    mov = (i.limite or {}).get("mov")
    if not mov or i.excluido:
        return None
    valor = Decimal(str(mov["valor"]))
    if i.valor != i.valor_original:
        valor = min(valor, abs(i.valor))
    return {**mov, "valor": str(valor)} if valor > 0 else None


# ---------------------------------------------------------------- fatura: movimentos e estorno
def registrar_movimentos(db: Session, fat: Fatura, itens: list, revisao_id: int | None = None) -> int:
    """Grava o extrato (banco/crédito) das linhas automáticas da fatura que acabou de ser gerada."""
    n = 0
    for p in itens:
        lim = p.limite or {}
        mov = lim.get("mov")
        if p.tipo != "limite" or not mov or not p.regra_id:
            continue
        valor = _q(Decimal(str(mov["valor"])))
        if valor <= 0:
            continue
        db.add(RegraSaldoMov(tenant_id=fat.tenant_id, regra_id=p.regra_id, tipo=mov["tipo"], sentido=mov["sentido"],
                             valor=valor, data=fat.data_emissao or date.today(), fatura_id=fat.id, revisao_id=revisao_id,
                             descricao=f"{fat.codigo}: {lim.get('texto') or p.descricao}"[:2000]))
        n += 1
    return n


def estornar(db: Session, fat: Fatura, motivo: str | None = None) -> int:
    """Cancelamento da fatura: lança o estorno de cada movimento dela (o extrato fica completo)."""
    movs = list(db.scalars(select(RegraSaldoMov).where(RegraSaldoMov.fatura_id == fat.id,
                                                       RegraSaldoMov.estorno_de_id.is_(None))))
    ja = set(db.scalars(select(RegraSaldoMov.estorno_de_id).where(RegraSaldoMov.estorno_de_id.in_([m.id for m in movs] or [0]))))
    n = 0
    for m in movs:
        if m.id in ja:
            continue
        db.add(RegraSaldoMov(tenant_id=m.tenant_id, regra_id=m.regra_id, tipo=m.tipo,
                             sentido="saida" if m.sentido == "entrada" else "entrada", valor=m.valor, data=date.today(),
                             fatura_id=fat.id, estorno_de_id=m.id,
                             descricao=f"Estorno — {fat.codigo} cancelada" + (f": {motivo}" if motivo else "")))
        n += 1
    return n


def absorver(db: Session, itens: list) -> int:
    """Limite da regra já esgotado (o grupo ficou com valor zero): as horas ficam ligadas ao último item faturado da
    regra, para não sobrarem em Itens a faturar sem gerar fatura de valor zero. Cancelar aquela fatura solta as horas."""
    n = 0
    for p in itens:
        if p.tipo != "hora" or not p.origem_id or not p.limite:
            continue
        r = db.get(RegraCobranca, p.limite.get("regra"))
        if not r or not limita_teto(r):
            continue
        item = db.scalar(select(FaturaItem).join(Fatura, FaturaItem.fatura_id == Fatura.id)
                         .where(FaturaItem.regra_id == r.id, Fatura.status != StatusFatura.cancelada)
                         .order_by(FaturaItem.id.desc()).limit(1))
        ts = db.get(Timesheet, p.origem_id)
        if item and ts and not ts.fatura_item_id:
            ts.fatura_item_id = item.id
            n += 1
    return n


def extrato(db: Session, regra_id: int) -> list[RegraSaldoMov]:
    return list(db.scalars(select(RegraSaldoMov).where(RegraSaldoMov.regra_id == regra_id)
                           .order_by(RegraSaldoMov.data, RegraSaldoMov.id)))
