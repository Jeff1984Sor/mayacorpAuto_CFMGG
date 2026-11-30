"""Tabelas deste pacote (todas com tenant_id, como o resto do sistema).

Ponto e jornada (`rhp_*`) ficam aqui; desempenho (`rhd_*`) e recrutamento (`rhr_*`) nos subpacotes, importados no fim
deste arquivo para o Alembic enxergar tudo. A pessoa é sempre o `usuario` (colaborador = profissional).
"""

from datetime import date, datetime, time
from typing import Any

from sqlalchemy import JSON, Boolean, Date, ForeignKey, Integer, String, Text, Time, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamped, UtcDateTime

TIPOS_BATIDA = ("entrada", "saida_intervalo", "volta_intervalo", "saida")  # a sequência do dia
ROTULO_BATIDA = {"entrada": "Entrada", "saida_intervalo": "Saída para intervalo", "volta_intervalo": "Volta do intervalo",
                 "saida": "Saída"}
ORIGENS_BATIDA = {"web": "Pelo sistema", "manual": "Lançada pelo RH", "ajuste": "Ajuste aprovado"}


class PontoEscala(Base, Timestamped):
    """Jornada de trabalho: horário de entrada e saída, intervalo, dias da semana e tolerância de atraso."""

    __tablename__ = "rhp_escala"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    nome: Mapped[str] = mapped_column(String(80))
    entrada: Mapped[time] = mapped_column(Time)
    saida: Mapped[time] = mapped_column(Time)
    intervalo_minutos: Mapped[int] = mapped_column(Integer, default=60)
    dias_semana: Mapped[str] = mapped_column(String(20), default="1,2,3,4,5")  # 1 = segunda ... 7 = domingo
    tolerancia_minutos: Mapped[int] = mapped_column(Integer, default=10)
    ativa: Mapped[bool] = mapped_column(Boolean, default=True)

    @property
    def dias(self) -> set[int]:
        return {int(d) for d in (self.dias_semana or "").split(",") if d.strip().isdigit()}

    def trabalha_em(self, dia: date) -> bool:
        return dia.isoweekday() in self.dias

    @property
    def minutos_dia(self) -> int:
        e = self.entrada.hour * 60 + self.entrada.minute
        s = self.saida.hour * 60 + self.saida.minute
        return max(s - e - (self.intervalo_minutos or 0), 0)

    @property
    def minutos_semana(self) -> int:
        return self.minutos_dia * len(self.dias)


class PontoEscalaUsuario(Base, Timestamped):
    """Qual escala vale para o colaborador a partir de uma data (a mais recente que já começou)."""

    __tablename__ = "rhp_escala_usuario"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    escala_id: Mapped[int] = mapped_column(ForeignKey("rhp_escala.id"), index=True)
    vigente_desde: Mapped[date] = mapped_column(Date)

    __table_args__ = (UniqueConstraint("usuario_id", "vigente_desde", name="uq_rhp_escala_usuario_desde"),)


class PontoBatida(Base, Timestamped):
    """Uma marcação do dia. Uma de cada tipo por dia (UNIQUE): a sequência é entrada → intervalo → volta → saída."""

    __tablename__ = "rhp_batida"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    data: Mapped[date] = mapped_column(Date, index=True)
    tipo: Mapped[str] = mapped_column(String(16))
    hora: Mapped[time] = mapped_column(Time)  # horário de Brasília
    origem: Mapped[str] = mapped_column(String(8), default="web")  # web | manual | ajuste
    ip: Mapped[str | None] = mapped_column(String(45))
    observacao: Mapped[str | None] = mapped_column(String(200))
    criado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))

    __table_args__ = (UniqueConstraint("usuario_id", "data", "tipo", name="uq_rhp_batida_dia_tipo"),)


class PontoAjuste(Base, Timestamped):
    """Pedido do colaborador para corrigir as batidas de um dia. Aprovado, substitui as batidas daquele dia."""

    __tablename__ = "rhp_ajuste"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    data: Mapped[date] = mapped_column(Date)
    registros: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)  # [{"tipo": "entrada", "hora": "09:00"}]
    justificativa: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="pendente", index=True)  # pendente | aprovado | recusado
    decidido_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    decidido_em: Mapped[datetime | None] = mapped_column(UtcDateTime())
    motivo_decisao: Mapped[str | None] = mapped_column(String(255))


class PontoFechamento(Base, Timestamped):
    """Mês fechado do colaborador: guarda os totais e trava as batidas daquele mês. Reabrir apaga o fechamento."""

    __tablename__ = "rhp_fechamento"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    competencia: Mapped[str] = mapped_column(String(7), index=True)  # AAAA-MM
    previsto_min: Mapped[int] = mapped_column(Integer, default=0)
    trabalhado_min: Mapped[int] = mapped_column(Integer, default=0)
    saldo_min: Mapped[int] = mapped_column(Integer, default=0)  # vai para o banco de horas
    extras_min: Mapped[int] = mapped_column(Integer, default=0)
    atrasos_min: Mapped[int] = mapped_column(Integer, default=0)
    faltas: Mapped[int] = mapped_column(Integer, default=0)
    fechado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))

    __table_args__ = (UniqueConstraint("usuario_id", "competencia", name="uq_rhp_fechamento_usuario_comp"),)


# os outros assuntos do pacote (o Alembic importa só este arquivo)
from app.modules.rh_ponto.desempenho import models as _desempenho  # noqa: E402, F401
from app.modules.rh_ponto.recrutamento import models as _recrutamento  # noqa: E402, F401
