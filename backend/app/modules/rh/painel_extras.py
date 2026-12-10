"""Painel de RH: indicadores dos outros módulos (férias, ponto, desempenho, recrutamento, treinamentos, equipamentos).

`GET /rh/painel/extras` devolve cartões prontos (grupo, link e números), só dos módulos que a pessoa pode ver e que
estão no plano do escritório. Cada
módulo calcula os seus em `<pacote>/painel.py: indicadores`; um módulo com erro não derruba o painel.
"""

import logging
from collections.abc import Callable
from decimal import Decimal
from typing import Any

from fastapi import APIRouter

from app.core import tenancy
from app.core.deps import Ctx

log = logging.getLogger("rh.painel")
router = APIRouter(prefix="/rh/painel", tags=["RH · colaboradores"])


def _horas(minutos: int) -> str:
    sinal = "-" if minutos < 0 else ""
    m = abs(int(minutos))
    return f"{sinal}{m // 60}h{m % 60:02d}"


def _item(rotulo: str, valor: Any, formato: str = "numero", alerta: bool = False) -> dict:
    if isinstance(valor, Decimal):
        valor = str(valor)
    return {"rotulo": rotulo, "valor": valor, "formato": formato, "alerta": alerta}


def _ferias(d: dict) -> list[dict]:
    return [
        {"grupo": "Férias e ausências", "href": "/rh/ferias", "itens": [
            _item("Fora hoje", d["fora_hoje"]),
            _item("Pedidos pendentes", d["pedidos_pendentes"], alerta=d["pedidos_pendentes"] > 0),
            _item("Férias vencendo", d["ferias_vencendo"], alerta=d["ferias_vencendo"] > 0),
            _item("Férias vencidas", d["ferias_vencidas"], alerta=d["ferias_vencidas"] > 0),
            _item("Absenteísmo (mês)", d["absenteismo_percentual"], "percentual"),
        ], "lista": [{"nome": x["nome"], "detalhe": f"{x['tipo']} até {x['ate']}", "cor": x.get("cor")} for x in d["fora_hoje_lista"]]},
    ]


def _beneficios(d: dict) -> list[dict]:
    return [{"grupo": "Benefícios", "href": "/rh/beneficios", "itens": [
        _item("Custo mensal", d["custo_beneficios_mensal"], "moeda"), _item("Beneficiados", d["beneficiados"])]}]


def _onboarding(d: dict) -> list[dict]:
    return [{"grupo": "Onboarding", "href": "/rh/onboarding", "itens": [
        _item("Admissões em andamento", d["onboarding_em_andamento"]),
        _item("Desligamentos em andamento", d["desligamentos_em_andamento"]),
        _item("Itens atrasados", d["itens_onboarding_atrasados"], alerta=d["itens_onboarding_atrasados"] > 0)]}]


def _ponto(d: dict) -> list[dict]:
    p = d["ponto"]
    return [{"grupo": "Ponto", "href": "/rh/ponto", "itens": [
        _item("Bateram hoje", f"{p['bateram_hoje']}/{p['colaboradores']}", "texto"),
        _item("Ajustes pendentes", p["ajustes_pendentes"], alerta=p["ajustes_pendentes"] > 0),
        _item("Banco de horas (+)", _horas(p["banco_horas_positivo_min"]), "texto"),
        _item("Banco de horas (−)", _horas(p["banco_horas_negativo_min"]), "texto")]}]


def _desempenho(d: dict) -> list[dict]:
    return [{"grupo": "Desempenho", "href": "/rh/desempenho", "itens": [
        _item("Avaliações pendentes", d["desempenho"]["avaliacoes_pendentes"])]}]


def _recrutamento(d: dict) -> list[dict]:
    r = d["recrutamento"]
    return [{"grupo": "Recrutamento", "href": "/rh/recrutamento", "itens": [
        _item("Vagas abertas", r["vagas_abertas"]), _item("Candidatos em processo", r["candidatos_em_processo"])]}]


def _treinamentos(d: dict) -> list[dict]:
    return [{"grupo": "Treinamentos", "href": "/rh/treinamentos", "itens": [
        _item("Obrigatórios pendentes", d["pendentes_obrigatorios"], alerta=d["pendentes_obrigatorios"] > 0),
        _item("Atrasados", d["atrasados"], alerta=d["atrasados"] > 0),
        _item("Concluídos em 12 meses", d["concluidos_12_meses"]),
        _item("Vencendo em 30 dias", d["vencendo_30_dias"])]}]


def _equipamentos(d: dict) -> list[dict]:
    return [{"grupo": "Equipamentos", "href": "/rh/equipamentos", "itens": [
        _item("Itens", d["itens"]), _item("Valor", d["valor_total"], "moeda"),
        _item("Sem responsável", d["sem_dono"], alerta=d["sem_dono"] > 0),
        _item("Termos pendentes", d["termos_pendentes"], alerta=d["termos_pendentes"] > 0),
        _item("Garantia vencendo", d["garantia_vencendo"])]}]


def _fontes() -> list[tuple[str, Callable, list[tuple[str, Callable]]]]:
    from app.modules.equipamentos import painel as equip
    from app.modules.rh_ausencias import painel as aus
    from app.modules.rh_ponto import painel as ponto
    from app.modules.rh_treinamentos import painel as trn

    return [
        ("ausencias", aus.indicadores, [("rh_ausencias.ver", _ferias), ("rh_beneficios.ver", _beneficios),
                                        ("rh_onboarding.ver", _onboarding)]),
        ("ponto", ponto.indicadores, [("rh_ponto.ver", _ponto), ("rh_desempenho.ver", _desempenho),
                                      ("rh_recrutamento.ver", _recrutamento)]),
        ("treinamentos", trn.indicadores, [("rh_treinamentos.ver", _treinamentos)]),
        ("equipamentos", equip.indicadores, [("equipamentos.ver", _equipamentos)]),
    ]


# recurso do plano de cada cartão (o módulo fora do plano do escritório não aparece no painel)
_RECURSO = {"rh_ausencias.ver": "rh_ferias", "rh_beneficios.ver": "rh_ferias", "rh_onboarding.ver": "rh_ferias",
            "rh_ponto.ver": "rh_ponto", "rh_desempenho.ver": "rh_talentos", "rh_recrutamento.ver": "rh_talentos",
            "rh_treinamentos.ver": "rh_talentos", "equipamentos.ver": "equipamentos"}


@router.get("/extras")
def painel_extras(ctx: Ctx) -> list[dict]:
    cartoes: list[dict] = []
    for nome, calcular, partes in _fontes():
        visiveis = [(p, f) for p, f in partes if ctx.usuario.pode(p) and tenancy.tem_recurso(_RECURSO[p])]
        if not visiveis:
            continue
        try:
            dados = calcular(ctx.db, ctx.tenant_id)
            for _p, montar in visiveis:
                cartoes.extend(montar(dados))
        except Exception:
            log.exception("Indicadores de %s falharam", nome)
    return cartoes
