"""Regra de retenção de impostos federais (PIS, COFINS, INSS, IR, CSLL) da fatura de honorários e da NFS-e dela.

Configurações › Faturamento escolhe a regra do escritório; a ficha do cliente pode trocar só para ele.

- ``com`` (padrão, o comportamento de sempre): o valor lançado é o bruto da nota; o cliente paga bruto − retenções.
- ``sem``: a nota sai sem tributos federais retidos (zerados na fatura e no XML), mesmo que os Parâmetros fiscais
  tenham alíquotas: o cliente paga o bruto.
- ``gross_up``: o valor lançado (horas, parcelas, avulsos) é o LÍQUIDO que o escritório quer receber. Ao gerar a NH,
  o bruto = líquido ÷ (1 − soma das alíquotas retidas daquele cliente), em centavos e ajustado para que
  bruto − retenções = líquido exato. A nota sai com o bruto e as retenções normais.

Como o gross up aparece na fatura: os itens ficam com os valores lançados (o líquido, por caso, que é o que a
comissão e os relatórios por caso usam) e a fatura guarda o acréscimo em ``Fatura.gross_up``, já somado em
``Fatura.valor`` (o bruto). O PDF mostra "Valores lançados (líquido)", a linha "Tributos retidos (gross up)",
o total de honorários (bruto), os tributos e o valor a pagar (= o líquido lançado).

A regra fica gravada na fatura (``Fatura.regra_retencao``) ao nascer: mudar a configuração depois não mexe em
fatura já criada. Fatura sem regra (antigas e as que vêm do arquivo da Lello) segue "com retenção".
"""

from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.documentos import so_digitos
from app.modules.rpa_nfse.models import Emissora, Fatura, TipoFatura, Tomador

SEM, COM, GROSS_UP = "sem", "com", "gross_up"
PADRAO = COM
ROTULOS = {SEM: "Sem retenção", COM: "Com retenção", GROSS_UP: "Gross up"}
CENTAVO = Decimal("0.01")


def regra_do_escritorio(db: Session, tenant_id: int) -> str:
    from app.modules.faturamento.models import ConfigFaturamento

    cfg = db.get(ConfigFaturamento, tenant_id)
    return (cfg.regra_retencao if cfg and cfg.regra_retencao in ROTULOS else None) or PADRAO


def regra_do_cliente(db: Session, tenant_id: int, *clientes: Tomador | None) -> str:
    """A do primeiro cliente que tem regra própria (pagador, depois o titular do contrato); senão a do escritório."""
    for t in clientes:
        if t is not None and t.regra_retencao in ROTULOS:
            return t.regra_retencao
    return regra_do_escritorio(db, tenant_id)


def aliquotas(db: Session, emissora_id: int | None, tomador: Tomador | None) -> dict:
    """Parâmetros fiscais que valem para este cliente (mesma resolução da nota). Só CNPJ retém: senão, vazio."""
    from app.modules.rpa_nfse import service, validator

    if not emissora_id or tomador is None or len(so_digitos(tomador.cpf_cnpj)) != 14:
        return {}
    emissora = db.get(Emissora, emissora_id)
    return validator.resolver_parametros(service.parametros_da_emissora(db, emissora_id),
                                         (emissora.cod_servico_padrao if emissora else "") or "", tomador.id)


def _retido(valor: Decimal, params: dict, doc: str) -> Decimal:
    from app.modules.rpa_nfse import validator

    return sum(validator.calcular_retencoes(valor, params, doc).values(), Decimal(0))


def bruto_para_liquido(liquido: Decimal, params: dict, doc: str) -> Decimal:
    """Menor bruto (em centavos) que, depois das retenções da nota, deixa exatamente `liquido`.

    Cada tributo é arredondado sozinho, então às vezes nenhum bruto fecha no centavo: aí vale o menor bruto cujo
    líquido passa do pedido pelo mínimo (o escritório nunca recebe menos do que lançou).
    """
    from app.modules.rpa_nfse import validator

    liquido = Decimal(liquido).quantize(CENTAVO)
    doc = so_digitos(doc)
    taxa = sum((Decimal(params.get(c) or 0) for c in validator.CAMPOS_RETENCAO), Decimal(0)) if len(doc) == 14 else 0
    if taxa <= 0 or liquido <= 0:
        return liquido
    if taxa >= 1:
        raise ValueError("A soma das alíquotas retidas chega a 100%: não há gross up possível.")
    estimativa = (liquido / (1 - taxa)).quantize(CENTAVO, rounding=ROUND_HALF_UP)
    candidatos = [estimativa + k * CENTAVO for k in range(-10, 11)]
    liq = {b: b - _retido(b, params, doc) for b in candidatos}
    exatos = [b for b in candidatos if liq[b] == liquido]
    if exatos:
        return min(exatos)
    acima = [b for b in candidatos if liq[b] > liquido]
    return min(acima, key=lambda b: (liq[b] - liquido, b)) if acima else estimativa


def calcular(regra: str, valor_lancado: Decimal, params: dict, doc: str) -> dict:
    """Bruto (vai para a fatura e a nota), retenções por tributo e líquido (o que o cliente paga)."""
    from app.modules.rpa_nfse import validator

    valor_lancado = Decimal(valor_lancado)
    doc = so_digitos(doc)
    bruto = bruto_para_liquido(valor_lancado, params, doc) if regra == GROSS_UP else valor_lancado
    ret = {} if regra == SEM else {k: v for k, v in validator.calcular_retencoes(bruto, params, doc).items() if v}
    retido = sum(ret.values(), Decimal(0))
    return {"regra": regra, "regra_rotulo": ROTULOS[regra], "lancado": valor_lancado, "bruto": bruto,
            "gross_up": bruto - valor_lancado, "retencoes": ret, "retencoes_total": retido, "liquido": bruto - retido}


def aplicar(db: Session, fat: Fatura, cliente_id: int | None = None) -> None:
    """Ao criar a NH em Itens a faturar / Revisão: grava a regra e, no gross up, sobe o valor para o bruto.
    `cliente_id` é o titular do contrato (vale a regra dele quando o pagador não tem uma própria)."""
    if fat.tipo != TipoFatura.honorarios:
        return
    pagador = db.get(Tomador, fat.tomador_id) if fat.tomador_id else None
    titular = db.get(Tomador, cliente_id) if cliente_id and cliente_id != fat.tomador_id else None
    regra = regra_do_cliente(db, fat.tenant_id, pagador, titular)
    fat.regra_retencao = regra
    fat.gross_up = None
    if regra != GROSS_UP:
        return
    params = aliquotas(db, fat.emissora_id, pagador)
    try:
        bruto = bruto_para_liquido(fat.valor, params, pagador.cpf_cnpj if pagador else "")
    except ValueError as e:
        from app.modules.faturamento.service import RegraFaturamento

        raise RegraFaturamento(str(e)) from e
    if bruto != fat.valor:
        fat.gross_up = bruto - fat.valor
        fat.valor = bruto


def resumo_da_revisao(db: Session, rev) -> dict | None:
    """O que a fatura da revisão vai ser (bruto, retenções e líquido), somando os pagadores. ND não tem."""
    from app.modules.faturamento.service import _dividir

    if rev.aba == "despesas":
        return None
    lancado = sum((i.valor for i in rev.itens if not i.excluido), Decimal(0))
    contrato = rev.contrato
    from app.modules.faturamento import contrato_cobranca

    cotas = contrato_cobranca.cotas(contrato, rev)  # os pagadores desta revisão (vazio = os do contrato)
    emissora_id = contrato.emissora_id or db.scalar(
        select(Emissora.id).where(Emissora.tenant_id == rev.tenant_id, Emissora.ativa)
        .order_by(Emissora.id))
    titular = contrato.tomador
    total = {"bruto": Decimal(0), "gross_up": Decimal(0), "retencoes_total": Decimal(0), "liquido": Decimal(0)}
    ret: dict[str, Decimal] = {}
    regras = set()
    for (tid, _), parte in zip(cotas, _dividir(lancado, [pct for _, pct in cotas]), strict=True):
        pagador = db.get(Tomador, tid)
        regra = regra_do_cliente(db, rev.tenant_id, pagador, titular)
        regras.add(regra)
        c = calcular(regra, parte, aliquotas(db, emissora_id, pagador), pagador.cpf_cnpj if pagador else "")
        for k in total:
            total[k] += c[k]
        for k, v in c["retencoes"].items():
            ret[k] = ret.get(k, Decimal(0)) + v
    regra = regras.pop() if len(regras) == 1 else "varias"
    from app.modules.rpa_nfse.fatura import ROTULO_RETENCAO

    return {"regra": regra, "regra_rotulo": ROTULOS.get(regra, "Regras diferentes por pagador"), "lancado": lancado,
            **total, "retencoes": {ROTULO_RETENCAO[k]: ret[k] for k in ROTULO_RETENCAO if ret.get(k)}}
