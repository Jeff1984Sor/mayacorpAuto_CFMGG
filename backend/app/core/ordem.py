"""Ordenação das listas paginadas: o parâmetro `ordem` da rota ("nome" crescente, "-nome" decrescente) escolhe uma
coluna da lista branca da rota; o que não estiver na lista é ignorado (vale a ordem padrão). Vazio fica sempre no fim.
O desempate é a ordem padrão, para a paginação não repetir nem pular linha.

Na tela: `components/mayacorp/ordem.tsx` (`useOrdem` + `ThOrdem`).
"""

from typing import Any

from sqlalchemy import Select, func
from sqlalchemy.sql.elements import ColumnElement


def texto(col: Any) -> ColumnElement:
    """Coluna de texto ordenada sem diferenciar maiúscula/minúscula."""
    return func.lower(col)


def ordenar(stmt: Select, ordem: str | None, colunas: dict[str, Any], padrao: list[Any]) -> Select:
    campo = (ordem or "").strip()
    desc = campo.startswith("-")
    col = colunas.get(campo.lstrip("-"))
    if col is None:
        return stmt.order_by(*padrao)
    expr = col.desc() if desc else col.asc()
    return stmt.order_by(expr.nulls_last(), *padrao)
