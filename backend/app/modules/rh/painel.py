"""Painel de RH (inspirado no RCA_Final/rh_relatorios): headcount, admissões e desligamentos, turnover, distribuição
por cargo, contrato e departamento, custo mensal (itens de pagamento), antiguidade e aniversariantes do mês.

Quem entrou: a data de admissão (sem ela, o cadastro). Quem saiu: a data de desligamento da ficha (inativo sem data:
a última alteração do cadastro). Nada é gravado: tudo calculado na leitura.
"""

from collections import Counter
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.modules.financas.service import fim_do_mes, q2, somar_meses
from app.modules.rh import service
from app.modules.rh.models import TIPOS_CONTRATO, RhItemPagamento

ZERO = Decimal(0)


def meses(hoje: date, n: int = 12) -> list[date]:
    inicio = hoje.replace(day=1)
    return [somar_meses(inicio, -i, 1) for i in range(n - 1, -1, -1)]


def indicadores(db: Session, tenant_id: int, hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    pessoas = service.colaboradores(db, tenant_id)
    fichas = service.fichas(db, tenant_id)
    itens_por: dict[int, list[RhItemPagamento]] = {}
    for it in db.query(RhItemPagamento).filter(RhItemPagamento.tenant_id == tenant_id):
        itens_por.setdefault(it.usuario_id, []).append(it)

    def presente(u, dia: date) -> bool:
        s = service.saida(u, fichas.get(u.id))
        return service.entrada(u) <= dia and (s is None or s > dia)

    ativos = [u for u in pessoas if u.ativo and not (fichas.get(u.id) and fichas[u.id].data_demissao and fichas[u.id].data_demissao <= hoje)]
    serie = []
    for m in meses(hoje):
        fim = fim_do_mes(m)
        serie.append({
            "mes": m.isoformat(),
            "headcount": sum(1 for u in pessoas if presente(u, min(fim, hoje))),
            "admissoes": sum(1 for u in pessoas if u.data_admissao and m <= u.data_admissao <= fim),
            "desligamentos": sum(1 for u in pessoas if (s := service.saida(u, fichas.get(u.id))) and m <= s <= fim),
        })
    media = sum(s["headcount"] for s in serie) / len(serie) if serie else 0
    adm = sum(s["admissoes"] for s in serie)
    dem = sum(s["desligamentos"] for s in serie)
    turnover = round(((adm + dem) / 2) / media * 100, 1) if media else 0.0

    por_cargo = Counter((u.cargo.nome if u.cargo else "Sem categoria") for u in ativos)
    por_contrato = Counter(TIPOS_CONTRATO.get((fichas[u.id].tipo_contrato if u.id in fichas else None) or "", "Não informado") for u in ativos)
    por_depto: dict[str, dict] = {}
    custo_total = ZERO
    for u in ativos:
        f = fichas.get(u.id)
        k = (f.departamento if f else None) or "Sem departamento"
        custo = service.custo_mensal(itens_por.get(u.id, []))
        custo_total += custo
        d = por_depto.setdefault(k, {"nome": k, "pessoas": 0, "custo": ZERO})
        d["pessoas"] += 1
        d["custo"] += custo
    antiguidade = {"< 1 ano": 0, "1 a 3 anos": 0, "3 a 5 anos": 0, "> 5 anos": 0}
    for u in ativos:
        if not u.data_admissao:
            continue
        anos = (hoje - u.data_admissao).days / 365.25
        antiguidade["< 1 ano" if anos < 1 else "1 a 3 anos" if anos < 3 else "3 a 5 anos" if anos < 5 else "> 5 anos"] += 1
    aniversariantes = sorted(
        ({"usuario_id": u.id, "nome": u.nome, "dia": fichas[u.id].data_nascimento.day, "foto": bool(u.foto_path),
          "cargo": u.cargo.nome if u.cargo else None}
         for u in ativos if u.id in fichas and fichas[u.id].data_nascimento and fichas[u.id].data_nascimento.month == hoje.month),
        key=lambda a: (a["dia"], a["nome"]))

    def lista(c: Counter) -> list[dict]:
        return [{"nome": k, "valor": v} for k, v in c.most_common()]

    return {
        "hoje": hoje.isoformat(), "ativos": len(ativos), "serie": serie, "admissoes_12m": adm, "desligamentos_12m": dem,
        "turnover_12m": turnover, "por_cargo": lista(por_cargo), "por_contrato": lista(por_contrato),
        "por_departamento": sorted(({**d, "custo": q2(d["custo"])} for d in por_depto.values()), key=lambda d: -d["pessoas"]),
        "custo_mensal": q2(custo_total), "custo_medio": q2(custo_total / len(ativos)) if ativos else ZERO,
        "antiguidade": [{"nome": k, "valor": v} for k, v in antiguidade.items()], "aniversariantes": aniversariantes,
    }
