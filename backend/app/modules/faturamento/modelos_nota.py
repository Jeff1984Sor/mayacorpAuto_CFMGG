"""Modelos de nota (Configurações › Modelo de Notas): o desenho do PDF da fatura NH (honorários) e ND (despesas).

- Os dois padrões ("NH — Nota de Honorários" e "ND — Nota de Despesas") nascem sozinhos em todo escritório
  (`garantir_modelos`, na primeira leitura) e, com tudo ligado, desenham a nota exatamente como antes.
- Um padrão por tipo por escritório. Padrão do sistema se edita, não se exclui.
- O cliente (pagador da fatura) pode ter modelo próprio por tipo (`tomador.modelo_nh_id/modelo_nd_id`); vazio, ou
  modelo desativado, = o padrão do tipo (`modelo_da_fatura`).
- Quem desenha é `rpa_nfse.fatura.gerar_pdf`, lendo o modelo; aqui só há regra e dado.
"""

import re
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.faturamento.models import ModeloNota

TIPOS = {"honorarios": "NH", "despesas": "ND"}
MODOS_ITENS = {"detalhado": "Tabela de itens", "total": "Só a descrição da fatura e o valor"}
AGRUPAMENTOS = {"nenhum": "Sem agrupamento (lista corrida)", "contrato_caso": "Contrato › Caso › Data",
                "contrato_caso_profissional": "Contrato › Caso › Profissional › Data"}
IDIOMAS = {"pt": "Português", "en": "Inglês"}
VARIAVEIS = {"cliente": "nome do cliente", "documento": "CPF/CNPJ do cliente", "codigo": "número da nota (NH 00012)",
             "emissao": "data de emissão", "vencimento": "data de vencimento", "valor": "valor total"}
COLUNAS = ["col_data", "col_integrante", "col_categoria", "col_valor_hora", "col_horas", "col_valor", "col_descricao"]
LIGA_DESLIGA = ["mostrar_logo", "mostrar_emitente", "mostrar_endereco_cliente", "mostrar_contrato", "mostrar_casos",
                "mostrar_rps", "mostrar_campos_cliente", "mostrar_total_horas", "mostrar_tributos", "mostrar_pagamento",
                "mostrar_pix", "mostrar_instrucoes", *COLUNAS]
TEXTOS = ["titulo", "subtitulo", "observacao", "texto_final", "instrucoes_pagamento", "rodape", "cor_destaque"]

PADROES = {
    "honorarios": {"nome": "NH — Nota de Honorários", "titulo": "Nota de Honorários", "subtitulo": None},
    "despesas": {"nome": "ND — Nota de Despesas", "titulo": "Nota de Despesas",
                 "subtitulo": "Reembolso de despesas · documento não fiscal"},
}


def valores_padrao(tipo: str) -> dict:
    """Tudo ligado, sem textos extras: o desenho de sempre."""
    return {**PADROES[tipo], "tipo": tipo, "idioma": "pt", "itens_modo": "detalhado", "agrupamento": "nenhum",
            "observacao": None, "texto_final": None, "instrucoes_pagamento": None, "instrucoes": [], "rodape": None,
            "cor_destaque": None, **{c: True for c in LIGA_DESLIGA}}


def modelo_transiente(tipo: str, tenant_id: int | None = None) -> ModeloNota:
    """O padrão do tipo em memória (nunca vai para o banco): usado quando ainda não há modelo gravado."""
    return ModeloNota(tenant_id=tenant_id, sistema=True, padrao=True, ativo=True, **valores_padrao(tipo))


def garantir_modelos(db: Session, tenant_id: int) -> int:
    """Os dois padrões do escritório e um padrão ativo por tipo. Idempotente; devolve quantos modelos criou."""
    modelos = list(db.scalars(select(ModeloNota).where(ModeloNota.tenant_id == tenant_id)))
    if all(any(m.sistema and m.tipo == t for m in modelos) and sum(1 for m in modelos if m.tipo == t and m.padrao) == 1
           for t in TIPOS):
        return 0
    criados = 0
    try:
        with db.begin_nested():
            for tipo in TIPOS:
                do_tipo = [m for m in modelos if m.tipo == tipo]
                sistema = next((m for m in do_tipo if m.sistema), None)
                if sistema is None:
                    sistema = ModeloNota(tenant_id=tenant_id, sistema=True, ativo=True, padrao=False, **valores_padrao(tipo))
                    db.add(sistema)
                    do_tipo.append(sistema)
                    criados += 1
                padroes = [m for m in do_tipo if m.padrao]
                if len(padroes) != 1:  # nenhum (ou mais de um): fica o do sistema
                    for m in do_tipo:
                        m.padrao = m is sistema
                    sistema.ativo = True
            db.flush()
    except IntegrityError:  # outro pedido criou ao mesmo tempo
        return 0
    return criados


def padrao_do_tipo(db: Session, tenant_id: int, tipo: str) -> ModeloNota | None:
    return db.scalar(select(ModeloNota).where(ModeloNota.tenant_id == tenant_id, ModeloNota.tipo == tipo,
                                              ModeloNota.padrao).order_by(ModeloNota.id))


def tipo_da_fatura(fat) -> str:
    from app.modules.rpa_nfse.models import TipoFatura

    return "despesas" if fat.tipo == TipoFatura.despesas else "honorarios"


def modelo_do_cliente(db: Session, tomador, tipo: str) -> ModeloNota | None:
    """O modelo próprio do cliente para o tipo (só se existir, for do escritório, do tipo e estiver ativo)."""
    if tomador is None:
        return None
    mid = tomador.modelo_nd_id if tipo == "despesas" else tomador.modelo_nh_id
    if not mid:
        return None
    m = db.get(ModeloNota, mid)
    return m if m and m.tenant_id == tomador.tenant_id and m.tipo == tipo and m.ativo else None


def modelo_da_fatura(db: Session | None, fat) -> ModeloNota:
    """O do cliente (pagador) para o tipo da fatura; senão o padrão do tipo; sem nada gravado, o padrão em memória.
    Não grava nada (o PDF é gerado dentro de outras operações)."""
    tipo = tipo_da_fatura(fat)
    if db is not None:
        m = modelo_do_cliente(db, fat.tomador, tipo) or padrao_do_tipo(db, fat.tenant_id, tipo)
        if m is not None:
            return m
    return modelo_transiente(tipo, getattr(fat, "tenant_id", None))


def em_uso(db: Session, modelo_id: int) -> int:
    """Quantos clientes escolheram o modelo."""
    from app.modules.rpa_nfse.models import Tomador

    return db.scalar(select(func.count()).select_from(Tomador).where(
        (Tomador.modelo_nh_id == modelo_id) | (Tomador.modelo_nd_id == modelo_id))) or 0


def usos(db: Session, tenant_id: int) -> dict[int, int]:
    """Clientes por modelo (para a lista)."""
    from app.modules.rpa_nfse.models import Tomador

    out: dict[int, int] = {}
    for col in (Tomador.modelo_nh_id, Tomador.modelo_nd_id):
        for mid, n in db.execute(select(col, func.count()).where(Tomador.tenant_id == tenant_id, col.is_not(None))
                                 .group_by(col)):
            out[mid] = out.get(mid, 0) + n
    return out


def validar_do_cliente(db: Session, tenant_id: int, modelo_nh_id: int | None, modelo_nd_id: int | None) -> None:
    """Ao gravar o cliente: o modelo escolhido existe, é do escritório e do tipo certo."""
    from fastapi import HTTPException

    for mid, tipo, rot in ((modelo_nh_id, "honorarios", "Modelo da NH"), (modelo_nd_id, "despesas", "Modelo da ND")):
        if mid:
            m = db.get(ModeloNota, mid)
            if not m or m.tenant_id != tenant_id or m.tipo != tipo:
                raise HTTPException(400, f"{rot}: escolha um modelo de nota {TIPOS[tipo]} da lista.")


# ------------------------------------------------------------------------------------------------- textos
_VAR = re.compile(r"\{(\w+)\}")


def _brl(v) -> str:
    return "R$ " + f"{Decimal(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def variaveis_da_fatura(fat, cliente: dict) -> dict[str, str]:
    from app.core.documentos import formatar_documento

    def d(x):
        return x.strftime("%d/%m/%Y") if x else ""

    return {"cliente": cliente.get("nome") or "", "documento": formatar_documento(cliente.get("cpf_cnpj")) or "",
            "codigo": fat.codigo, "emissao": d(fat.data_emissao), "vencimento": d(fat.data_vencimento),
            "valor": _brl(fat.total)}


def preencher(texto: str | None, valores: dict[str, str]) -> str:
    """Troca {variavel} pelo valor; o que não é variável conhecida fica como está."""
    if not texto:
        return ""
    return _VAR.sub(lambda m: valores.get(m.group(1).lower(), m.group(0)), texto)


# ------------------------------------------------------------------------------------------------- prévia
def fatura_para_previa(db: Session, tenant_id: int, tipo: str):
    """Fatura para a prévia: a mais recente do tipo no escritório; sem nenhuma, uma fictícia montada em memória
    (nada vai para o banco)."""
    from app.modules.faturamento.models import FaturaItem
    from app.modules.rpa_nfse.models import Emissora, Fatura, StatusFatura, TipoFatura, Tomador

    tf = TipoFatura.despesas if tipo == "despesas" else TipoFatura.honorarios
    real = db.scalar(select(Fatura).where(Fatura.tenant_id == tenant_id, Fatura.tipo == tf)
                     .order_by(Fatura.data_emissao.desc(), Fatura.id.desc()).limit(1))
    if real is not None:
        return real
    e = db.scalar(select(Emissora).where(Emissora.tenant_id == tenant_id).order_by(Emissora.id)) or Emissora(
        razao_social="ESCRITORIO EXEMPLO ADVOGADOS", cnpj="00000000000191", ccm="00000000", logradouro="AV. PAULISTA",
        numero="1000", bairro="BELA VISTA", cidade="SAO PAULO", uf="SP", cep="01310100")
    hoje = date.today()
    cliente = Tomador(tenant_id=tenant_id, tipo="PJ", nome="CLIENTE EXEMPLO LTDA", cpf_cnpj="00000000000272",
                      logradouro="RUA EXEMPLO", numero="100", bairro="CENTRO", cidade="SAO PAULO", uf="SP")
    fat = Fatura(tenant_id=tenant_id, tipo=tf, origem="faturamento", numero=1, ano=hoje.year, data_emissao=hoje,
                 data_vencimento=hoje + timedelta(days=10), status=StatusFatura.aberta, desconto=Decimal(0),
                 juros=Decimal(0), descricao="Despesas do processo (exemplo)" if tipo == "despesas"
                 else "Honorários advocatícios (exemplo)")
    fat.emissora, fat.tomador = e, cliente
    if tipo == "despesas":
        linhas = [("despesa", hoje - timedelta(days=5), "Custas iniciais (exemplo)", None, None, None, Decimal("350.00")),
                  ("despesa", hoje - timedelta(days=3), "Cópias e autenticações (exemplo)", None, None, None, Decimal("48.90"))]
    else:
        linhas = [("hora", hoje - timedelta(days=6), "Análise do contrato e reunião com o cliente (exemplo)",
                   "Advogada Exemplo", Decimal("2.5"), Decimal("400.00"), Decimal("1000.00")),
                  ("hora", hoje - timedelta(days=2), "Elaboração de parecer (exemplo)", "Advogado Exemplo",
                   Decimal("1.5"), Decimal("300.00"), Decimal("450.00"))]
    itens = [FaturaItem(id=-n, tipo=t, data=dt, descricao=ds, profissional=pr, quantidade=q, valor_unitario=vu, valor=v)
             for n, (t, dt, ds, pr, q, vu, v) in enumerate(linhas, start=1)]
    fat.itens = itens
    fat.valor = sum((i.valor for i in itens), Decimal(0))
    return fat
