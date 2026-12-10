"""Despesa do caso encaminhada para Contas a pagar.

A despesa continua exatamente como era no faturamento (Itens a faturar → ND do cliente, reembolsável ou não): a conta a
pagar é só o lado do pagamento. Uma despesa tem no máximo uma conta (`Despesa.conta_pagar_id`); a conta acha as despesas
pelo mesmo campo (só o reembolso agrupado, reembolsos.py, põe várias despesas numa conta).

Sincronização:
- editar valor, data ou descrição da despesa com a conta em aberto leva a mudança para a conta só se o usuário confirmar
  (`atualizar_conta`); o vencimento acompanha a data só se ainda era a data da despesa; conta paga ou agrupada nunca
  muda (aviso);
- excluir a despesa: conta em aberto é excluída junto só se o usuário pedir, senão fica no Financeiro, desvinculada;
  conta paga fica (o dinheiro saiu), desvinculada e com a observação; conta agrupada em aberto perde o valor da despesa;
- excluir a conta a pagar no Financeiro só desvincula a despesa (`soltar_contas`, chamado por `financas.service.excluir_conta`);
- editar ou pagar a conta no Financeiro não muda a despesa (nem o que vai para a ND).
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.models import Usuario
from app.modules.faturamento.models import Despesa
from app.modules.financas import service as fin
from app.modules.financas.models import (
    CategoriaFinanceira,
    ContaBancaria,
    ContaPagar,
    GrupoDre,
    Subcategoria,
    TipoCategoria,
)

# A despesa reembolsável é custo direto do caso que volta como "Reembolso de despesas" (outras receitas) quando a ND é
# paga: fica em Custos, ao lado de "Custas e despesas de processos", e a DRE mostra o gasto e o reembolso, sem compensar.
CATEGORIA_REEMBOLSAVEL = "Despesas de clientes (reembolsáveis)"
CATEGORIA_NAO_REEMBOLSAVEL = "Custas e despesas de processos"


class DespesaConta(ValueError):
    pass


def categoria_sugerida(db: Session, tenant_id: int, reembolsavel: bool) -> CategoriaFinanceira:
    """A categoria padrão da conta (criada em Custos se o escritório ainda não tiver)."""
    fin.garantir_categorias_padrao(db, tenant_id)
    nome = CATEGORIA_REEMBOLSAVEL if reembolsavel else CATEGORIA_NAO_REEMBOLSAVEL
    cat, _ = fin.categoria_por_nome(db, tenant_id, nome, TipoCategoria.despesa)
    if cat.grupo_dre is None:
        cat.grupo_dre = GrupoDre.custos
    return cat


def _cliente(despesa: Despesa) -> str:
    contrato = despesa.caso.contrato if despesa.caso else None
    return contrato.tomador.nome if contrato and contrato.tomador else ""


def descricao(despesa: Despesa, texto: str | None = None) -> str:
    cliente = _cliente(despesa)
    return (f"Caso #{despesa.caso.numero} — {texto or despesa.descricao}" + (f" (cliente {cliente})" if cliente else ""))[:255]


def conta_da(db: Session, despesa: Despesa) -> ContaPagar | None:
    return db.get(ContaPagar, despesa.conta_pagar_id) if despesa.conta_pagar_id else None


def encaminhar(db: Session, tenant_id: int, usuario: Usuario, despesa: Despesa, cfg: dict, de_reembolso: bool = False) -> ContaPagar:
    """Cria a conta a pagar da despesa (e dá a baixa, se `ja_paga`). Os ids de `cfg` já foram conferidos na rota."""
    if despesa.conta_pagar_id and conta_da(db, despesa):
        raise DespesaConta(f"Esta despesa já está no Contas a pagar (conta #{despesa.conta_pagar_id}).")
    if despesa.reembolso_status and not de_reembolso:
        raise DespesaConta("É um pedido de reembolso: a conta a pagar nasce quando o pedido é aprovado, em Financeiro › Reembolsos.")
    if cfg.get("categoria_id"):
        cat = db.get(CategoriaFinanceira, cfg["categoria_id"])
        if not cat or cat.tenant_id != tenant_id:
            raise DespesaConta("Categoria não encontrada.")
        sub_id = cfg.get("subcategoria_id")
    else:
        cat, sub_id = categoria_sugerida(db, tenant_id, despesa.reembolsavel), None
    if sub_id and ((sub := db.get(Subcategoria, sub_id)) is None or sub.categoria_id != cat.id):
        raise DespesaConta("A subcategoria não pertence à categoria escolhida.")
    funcionario_id = despesa.lancado_por_id if cfg.get("reembolsar_quem_lancou") else cfg.get("funcionario_id")
    dados = {
        "descricao": descricao(despesa), "fornecedor_id": cfg.get("fornecedor_id"), "funcionario_id": funcionario_id,
        "favorecido": (cfg.get("favorecido") or "").strip() or None,
        "data_vencimento": cfg.get("data_vencimento") or despesa.data, "data_competencia": despesa.data,
        "forma_pagamento": cfg.get("forma_pagamento"), "documento": cfg.get("documento") or None,
        "observacao": cfg.get("observacao") or None, "conta_bancaria_id": cfg.get("conta_bancaria_id"),
    }
    try:
        conta = fin.criar_contas(db, tenant_id, usuario, dados, [{"categoria_id": cat.id, "subcategoria_id": sub_id,
                                                                  "valor": despesa.valor}])[0]
    except fin.RegraFinanceiro as e:
        raise DespesaConta(str(e)) from e
    conta.anexo_path = despesa.comprovante_path  # o mesmo arquivo, sem cópia
    despesa.conta_pagar_id = conta.id
    db.flush()
    if cfg.get("ja_paga"):
        banco = db.get(ContaBancaria, cfg.get("conta_pagamento_id") or cfg.get("conta_bancaria_id") or 0)
        try:
            fin.pagar(db, conta, usuario, data=cfg.get("data_pagamento") or despesa.data, conta_bancaria=banco)
        except fin.RegraFinanceiro as e:
            raise DespesaConta(str(e)) from e
    return conta


def _qtd_despesas(db: Session, conta_id: int) -> int:
    return len(list(db.scalars(select(Despesa.id).where(Despesa.conta_pagar_id == conta_id))))


def _ajustar_valor(conta: ContaPagar, novo: Decimal) -> None:
    """Muda o valor da conta mantendo a proporção do rateio (a última linha leva o arredondamento)."""
    total, linhas = Decimal(0), list(conta.rateio)
    for i, r in enumerate(linhas):
        r.valor = novo - total if i == len(linhas) - 1 else _q2(r.valor * novo / conta.valor)
        total += r.valor
    conta.valor = novo


def _q2(v) -> Decimal:
    return Decimal(v).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def ao_alterar(db: Session, despesa: Despesa, antes: dict, atualizar: bool) -> str | None:
    """Depois de editar a despesa: leva valor/data/descrição para a conta em aberto (se pedido). Devolve o aviso."""
    conta = conta_da(db, despesa)
    if not conta or all(antes[k] == getattr(despesa, k) for k in ("valor", "data", "descricao")):
        return None
    if conta.data_pagamento:
        return f"A conta a pagar #{conta.id} já foi paga e não mudou."
    if _qtd_despesas(db, conta.id) > 1:
        return f"A conta a pagar #{conta.id} agrupa outras despesas e não mudou."
    if not atualizar:
        return f"A conta a pagar #{conta.id} continua com os valores de antes."
    if conta.descricao == descricao(despesa, antes["descricao"]):  # só a descrição automática acompanha
        conta.descricao = descricao(despesa)
    if conta.data_vencimento == antes["data"]:
        conta.data_vencimento = despesa.data
    if conta.data_competencia == antes["data"]:
        conta.data_competencia = despesa.data
    if conta.valor != despesa.valor:
        _ajustar_valor(conta, despesa.valor)
    db.flush()
    return f"Conta a pagar #{conta.id} atualizada."


def _observar(conta: ContaPagar, texto: str) -> None:
    conta.observacao = ((conta.observacao + "\n") if conta.observacao else "") + texto


def ao_excluir(db: Session, despesa: Despesa, excluir_conta: bool) -> str:
    """Antes de excluir a despesa: decide o destino da conta. Devolve o complemento da mensagem."""
    conta = conta_da(db, despesa)
    despesa.conta_pagar_id = None
    db.flush()
    if not conta:
        return ""
    aviso = f"A despesa do caso #{despesa.caso.numero} ({despesa.descricao}: {despesa.valor}) foi excluída em {date.today():%d/%m/%Y}."
    if not conta.data_pagamento and _qtd_despesas(db, conta.id) > 0:  # conta agrupada: sai só o valor desta despesa
        _ajustar_valor(conta, conta.valor - despesa.valor)
        _observar(conta, aviso)
        return f" O valor saiu da conta a pagar #{conta.id}, que continua com as outras despesas."
    if conta.data_pagamento:
        _observar(conta, f"A despesa do caso #{despesa.caso.numero} foi excluída em {date.today():%d/%m/%Y}.")
        return f" A conta a pagar #{conta.id} já estava paga e continua no Financeiro."
    if excluir_conta:
        fin.excluir_conta(db, conta, "ocorrencia")
        return f" A conta a pagar #{conta.id} também foi excluída."
    _observar(conta, f"A despesa do caso #{despesa.caso.numero} foi excluída em {date.today():%d/%m/%Y}.")
    return f" A conta a pagar #{conta.id} continua em aberto no Financeiro."


def soltar_contas(db: Session, conta_ids: list[int]) -> list[int]:
    """A conta a pagar foi excluída no Financeiro: a despesa fica (para o faturamento), sem a ligação. Devolve as despesas."""
    if not conta_ids:
        return []
    ids = list(db.scalars(select(Despesa.id).where(Despesa.conta_pagar_id.in_(conta_ids))))
    if ids:
        db.execute(update(Despesa).where(Despesa.id.in_(ids)).values(conta_pagar_id=None))
    return ids


def despesas_da_conta(db: Session, conta_id: int) -> list[dict]:
    """Para a conta a pagar: "Despesa do caso #N" (várias no reembolso agrupado)."""
    return [{"despesa_id": d.id, "caso_id": d.caso_id, "caso_numero": d.caso.numero, "caso_titulo": d.caso.titulo,
             "cliente": _cliente(d) or None, "faturada": d.fatura_item_id is not None, "reembolso": bool(d.reembolso_status)}
            for d in db.scalars(select(Despesa).where(Despesa.conta_pagar_id == conta_id).order_by(Despesa.data, Despesa.id))]
