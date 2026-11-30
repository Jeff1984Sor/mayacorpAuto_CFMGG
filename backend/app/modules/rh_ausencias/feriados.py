"""Dias úteis: segunda a sexta, sem os feriados nacionais (fixos e móveis) e os feriados cadastrados pelo escritório.

O escritório é de qualquer cidade (white-label): estaduais e municipais entram na tela de feriados (Férias › Feriados).
"""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.rh_ausencias.models import FeriadoAusencias


def pascoa(ano: int) -> date:
    """Domingo de Páscoa (algoritmo de Meeus/Jones/Butcher)."""
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    mes = (h + l_ - 7 * m + 114) // 31
    dia = ((h + l_ - 7 * m + 114) % 31) + 1
    return date(ano, mes, dia)


def nacionais(ano: int) -> dict[date, str]:
    p = pascoa(ano)
    return {
        date(ano, 1, 1): "Confraternização Universal",
        p - timedelta(days=48): "Carnaval",
        p - timedelta(days=47): "Carnaval",
        p - timedelta(days=2): "Sexta-feira Santa",
        date(ano, 4, 21): "Tiradentes",
        date(ano, 5, 1): "Dia do Trabalho",
        p + timedelta(days=60): "Corpus Christi",
        date(ano, 9, 7): "Independência",
        date(ano, 10, 12): "Nossa Senhora Aparecida",
        date(ano, 11, 2): "Finados",
        date(ano, 11, 15): "Proclamação da República",
        date(ano, 11, 20): "Consciência Negra",
        date(ano, 12, 25): "Natal",
    }


class Calendario:
    """Feriados de um escritório num intervalo de anos (carrega o banco uma vez só)."""

    def __init__(self, db: Session, tenant_id: int):
        self.db, self.tenant_id = db, tenant_id
        self._anos: dict[int, dict[date, str]] = {}

    def do_ano(self, ano: int) -> dict[date, str]:
        if ano not in self._anos:
            dias = nacionais(ano)
            proprios = self.db.execute(select(FeriadoAusencias.data, FeriadoAusencias.nome).where(
                FeriadoAusencias.tenant_id == self.tenant_id, FeriadoAusencias.data >= date(ano, 1, 1), FeriadoAusencias.data <= date(ano, 12, 31)))
            dias.update(dict(proprios.all()))
            self._anos[ano] = dias
        return self._anos[ano]

    def entre(self, ini: date, fim: date) -> dict[date, str]:
        out: dict[date, str] = {}
        for ano in range(ini.year, fim.year + 1):
            out.update({d: n for d, n in self.do_ano(ano).items() if ini <= d <= fim})
        return dict(sorted(out.items()))

    def util(self, d: date) -> bool:
        return d.weekday() < 5 and d not in self.do_ano(d.year)

    def dias_uteis(self, ini: date | None, fim: date | None) -> int:
        if not ini or not fim or fim < ini:
            return 0
        n, d = 0, ini
        while d <= fim:
            n += self.util(d)
            d += timedelta(days=1)
        return n
