"""Cobrança do contrato: vencimento da fatura, forma de pagamento, revisor e pagadores.

Um ponto só para as três telas que mexem nisso:
- o formulário do contrato e a alteração em lote (aba Contratos do cliente);
- a fatura gerada (`service.criar_faturas`), que segue o contrato ou o que foi mudado só naquela revisão;
- o Fluxo de Faturamento (Alterar), que muda só aquela revisão/fatura ou também o contrato (e o caso, no revisor).

Ordem de precedência: revisão (só nesta fatura) > caso (revisor) > contrato > padrão do escritório.
"""

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.faturamento.models import Caso, Contrato, ContratoPagador, ContratoRevisor, Revisao

FORMAS = {"boleto": "Boleto", "pix": "PIX", "transferencia": "Transferência / depósito", "cartao": "Cartão", "outro": "Outro"}
# no contrato: vazio = o padrão do escritório. "padrao" e "data" só existem na revisão/fatura (Fluxo › Alterar).
MODOS_CONTRATO = ("emissao", "dias", "dia_mes")
MODOS_FATURA = ("padrao", "emissao", "dias", "dia_mes", "data")


class CobrancaInvalida(ValueError):
    pass


def validar_vencimento(modo: str | None, dia: int | None, *, fatura: bool = False, data: date | None = None) -> None:
    if not modo:
        return
    if modo not in (MODOS_FATURA if fatura else MODOS_CONTRATO):
        raise CobrancaInvalida("Regra de vencimento desconhecida.")
    if modo == "dias" and (dia is None or not 0 <= dia <= 365):
        raise CobrancaInvalida("Informe de 0 a 365 dias após a emissão.")
    if modo == "dia_mes" and (dia is None or not 1 <= dia <= 31):
        raise CobrancaInvalida("Informe o dia do mês (1 a 31).")
    if modo == "data" and not data:
        raise CobrancaInvalida("Informe a data de vencimento.")


def validar_forma(forma: str | None) -> None:
    if forma and forma not in FORMAS:
        raise CobrancaInvalida("Forma de pagamento desconhecida.")


def _dia_do_mes(base: date, dia: int) -> date:
    """O próximo dia N depois da emissão (no mês da emissão se ainda não passou; senão, no seguinte).
    Mês sem o dia (31 em fevereiro) vence no último dia."""
    ano, mes = base.year, base.month
    if dia <= base.day:
        ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
    return date(ano, mes, min(dia, calendar.monthrange(ano, mes)[1]))


def calcular(base: date, modo: str | None, dia: int | None, data: date | None, *, padrao_dias: int,
             padrao_emissao: bool) -> date:
    """Vencimento a partir da data de emissão. Modo vazio ou "padrao" = o padrão do escritório."""
    if modo == "data" and data:
        return data
    if modo == "emissao":
        return base
    if modo == "dias" and dia is not None:
        return base + timedelta(days=dia)
    if modo == "dia_mes" and dia:
        return _dia_do_mes(base, dia)
    return base if padrao_emissao else base + timedelta(days=padrao_dias)


def regra(contrato: Contrato, revisao: Revisao | None = None) -> tuple[str | None, int | None, date | None]:
    """(modo, dia, data) que vale: a da revisão, se mudada só nela; senão a do contrato."""
    if revisao is not None and revisao.vencimento_modo:
        return revisao.vencimento_modo, revisao.vencimento_dia, revisao.vencimento_data
    return contrato.vencimento_modo, contrato.vencimento_dia, None


def forma(contrato: Contrato, revisao: Revisao | None = None) -> str | None:
    return (revisao.forma_pagamento if revisao is not None else None) or contrato.forma_pagamento


def cotas(contrato: Contrato, revisao: Revisao | None = None) -> list[tuple[int, Decimal]]:
    """Quem paga e quanto: os pagadores mudados só nesta revisão, senão os do contrato."""
    if revisao is not None and revisao.pagadores:
        return [(int(p["tomador_id"]), Decimal(str(p["percentual"]))) for p in revisao.pagadores]
    return contrato.cotas()


def revisor(db: Session, contrato: Contrato, caso_ids: set[int], padrao: int | None) -> int | None:
    """Responsável da revisão nova: o revisor do caso (se todos os casos com revisor concordam), senão o do contrato,
    senão quem enviou para revisão."""
    if caso_ids:
        dos_casos = {r for r in db.scalars(select(Caso.revisor_id).where(Caso.id.in_(caso_ids))) if r}
        if len(dos_casos) == 1:
            return dos_casos.pop()
    return contrato.revisor_id or padrao


def definir_revisores(contrato: Contrato, outros: list[int] | None = None) -> None:
    """Os demais revisores (`None` = os que já estão). O principal (`revisor_id`) nunca se repete entre eles; sem
    principal, o primeiro dos demais assume."""
    atuais = {x.usuario_id: x for x in contrato.outros_revisores}
    ids = list(dict.fromkeys(atuais if outros is None else outros))
    if not contrato.revisor_id and ids and outros is not None:
        contrato.revisor_id = ids[0]
    ids = [i for i in ids if i != contrato.revisor_id]
    novos = []
    for ordem, uid in enumerate(ids):
        x = atuais.get(uid) or ContratoRevisor(usuario_id=uid)
        x.ordem = ordem
        novos.append(x)
    contrato.outros_revisores = novos


# ---------------------------------------------------------------- pagadores
@dataclass
class Pagador:
    tomador_id: int
    percentual: Decimal


def validar_pagadores(db: Session, tenant_id: int, lista: list) -> list[Pagador]:
    """As mesmas regras do formulário do contrato: sem repetir, cliente do escritório e somando 100%."""
    from app.modules.rpa_nfse.models import Tomador

    pags = [Pagador(int(p.tomador_id), Decimal(str(p.percentual))) for p in lista]
    ids = [p.tomador_id for p in pags]
    if len(set(ids)) != len(ids):
        raise CobrancaInvalida("O mesmo pagador aparece duas vezes.")
    for p in pags:
        t = db.get(Tomador, p.tomador_id)
        if not t or t.tenant_id != tenant_id:
            raise CobrancaInvalida("Pagador não encontrado.")
        if p.percentual <= 0:
            raise CobrancaInvalida("O percentual de cada pagador precisa ser maior que zero.")
    if pags and sum((p.percentual for p in pags), Decimal(0)) != 100:
        raise CobrancaInvalida("A divisão entre os pagadores precisa somar 100%.")
    return pags


def salvar_pagadores(c: Contrato, pags: list[Pagador]) -> None:
    """Igual ao formulário: só o próprio cliente com 100% é o padrão (lista vazia)."""
    if len(pags) == 1 and pags[0].tomador_id == c.tomador_id:
        pags = []
    atuais = {p.tomador_id: p for p in c.pagadores}
    novos = []
    for ordem, p in enumerate(pags):
        pag = atuais.get(p.tomador_id) or ContratoPagador(tomador_id=p.tomador_id)
        pag.percentual, pag.ordem = p.percentual, ordem
        novos.append(pag)
    c.pagadores = novos


def pagadores_txt(db: Session, lista: list[tuple[int, Decimal]]) -> str:
    from app.modules.rpa_nfse.models import Tomador

    nomes = {t.id: t.nome for t in db.scalars(select(Tomador).where(Tomador.id.in_([t for t, _ in lista])))} if lista else {}
    return " · ".join(f"{nomes.get(t, '?')} {Decimal(p).normalize():f}%" for t, p in lista) or "o próprio cliente"


def vencimento_txt(modo: str | None, dia: int | None, data: date | None = None) -> str:
    if modo == "emissao":
        return "na emissão"
    if modo == "dias":
        return f"{dia} dia(s) após a emissão"
    if modo == "dia_mes":
        return f"todo dia {dia}"
    if modo == "data" and data:
        return data.strftime("%d/%m/%Y")
    return "padrão do escritório"
