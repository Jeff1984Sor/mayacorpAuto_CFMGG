"""Período de lançamento de timesheet (Configurações › Faturamento › Período de timesheet).

Regra (ponto único: `exigir_aberto`, chamado por toda rota que cria, altera ou exclui hora):
- Escritório sem NENHUM período cadastrado: recurso desligado, lança-se qualquer data (como sempre foi).
- Com períodos, a hora da data D do profissional U pode ser lançada/alterada/excluída hoje (T) se:
  (a) há um período com D entre `data_inicial` e `data_final` e T dentro da vigência dele
      (`data_inicial` até `prazo_lancamento`; vazio = até `data_final`); ou
  (b) há uma exceção ATIVA para U com D entre `data_ts_de`/`data_ts_ate` e T entre `disponivel_de`/`disponivel_ate`.
- Vale para todos, inclusive o administrador (a exceção é o caminho). Fica de fora só o que não é "lançamento da equipe":
  a revisão da pré-fatura (`service.adicionar_horas`), a migração e a base de demonstração.
- Os períodos não se sobrepõem (datas das horas). A exceção nunca é apagada: cancelar guarda quem e quando.
"""

from dataclasses import dataclass
from datetime import date, datetime

from fastapi import HTTPException
from sqlalchemy import Boolean, Date, ForeignKey, String, exists, select, true
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from app.core.db import Base, Timestamped, UtcDateTime


class TsPeriodo(Base, Timestamped):
    __tablename__ = "fat_ts_periodo"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    data_inicial: Mapped[date] = mapped_column(Date)  # datas das horas que podem ser lançadas
    data_final: Mapped[date] = mapped_column(Date)
    prazo_lancamento: Mapped[date | None] = mapped_column(Date)  # até quando se lança (vazio = data_final)
    criado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))

    criado_por = relationship("Usuario")

    @property
    def vigente_ate(self) -> date:
        return self.prazo_lancamento or self.data_final


class TsExcecao(Base, Timestamped):
    __tablename__ = "fat_ts_excecao"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    profissional_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), index=True)
    data_ts_de: Mapped[date] = mapped_column(Date)  # "data do timesheet liberada entre"
    data_ts_ate: Mapped[date] = mapped_column(Date)
    disponivel_de: Mapped[date] = mapped_column(Date)  # "disponível para lançamento entre"
    disponivel_ate: Mapped[date] = mapped_column(Date)
    ativa: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    motivo: Mapped[str | None] = mapped_column(String(300))
    criado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    cancelado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    cancelado_em: Mapped[datetime | None] = mapped_column(UtcDateTime())

    profissional = relationship("Usuario", foreign_keys=[profissional_id])
    criado_por = relationship("Usuario", foreign_keys=[criado_por_id])
    cancelado_por = relationship("Usuario", foreign_keys=[cancelado_por_id])


# ------------------------------------------------------------------------------------------------------- a regra
def fmt(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def faixa(de: date, ate: date) -> str:
    """26/11 a 25/12/2026 (ano uma vez só quando é o mesmo)."""
    return f"{de:%d/%m} a {fmt(ate)}" if de.year == ate.year else f"{fmt(de)} a {fmt(ate)}"


def ligado(db: Session, tenant_id: int) -> bool:
    return bool(db.scalar(select(exists().where(TsPeriodo.tenant_id == tenant_id))))


def vigentes(db: Session, tenant_id: int, hoje: date | None = None) -> list[TsPeriodo]:
    """Períodos cuja janela de lançamento contém hoje (normalmente um só), do mais novo para o mais antigo."""
    hoje = hoje or date.today()
    sel = select(TsPeriodo).where(TsPeriodo.tenant_id == tenant_id, TsPeriodo.data_inicial <= hoje)
    return [p for p in db.scalars(sel.order_by(TsPeriodo.data_inicial.desc())) if hoje <= p.vigente_ate]


def excecoes_abertas(db: Session, tenant_id: int, profissional_id: int, hoje: date | None = None) -> list[TsExcecao]:
    hoje = hoje or date.today()
    return list(db.scalars(select(TsExcecao).where(
        TsExcecao.tenant_id == tenant_id, TsExcecao.profissional_id == profissional_id, TsExcecao.ativa,
        TsExcecao.disponivel_de <= hoje, TsExcecao.disponivel_ate >= hoje).order_by(TsExcecao.data_ts_de)))


@dataclass
class Janela:
    de: date
    ate: date
    origem: str  # "periodo" | "excecao"


def janelas_abertas(db: Session, tenant_id: int, profissional_id: int, hoje: date | None = None) -> list[Janela] | None:
    """Datas de hora que o profissional pode lançar hoje. None = recurso desligado (tudo livre)."""
    if not ligado(db, tenant_id):
        return None
    out = [Janela(p.data_inicial, p.data_final, "periodo") for p in vigentes(db, tenant_id, hoje)]
    out += [Janela(e.data_ts_de, e.data_ts_ate, "excecao") for e in excecoes_abertas(db, tenant_id, profissional_id, hoje)]
    return sorted(out, key=lambda j: j.de)


def mensagem_fechado(db: Session, tenant_id: int, data: date, hoje: date | None = None) -> str:
    vig = vigentes(db, tenant_id, hoje)
    atual = (f"o período vigente é {faixa(vig[0].data_inicial, vig[0].data_final)}" if vig
             else "nenhum período está aberto hoje")
    return (f"Lançamento de horas fechado para {fmt(data)}: {atual}. "
            "Peça ao administrador para abrir o próximo período ou conceder uma exceção.")


def exigir_aberto(db: Session, tenant_id: int, profissional_id: int, data: date, hoje: date | None = None) -> None:
    """400 se a hora (data × profissional) não pode ser lançada, alterada ou excluída hoje."""
    janelas = janelas_abertas(db, tenant_id, profissional_id, hoje)
    if janelas is None or any(j.de <= data <= j.ate for j in janelas):
        return
    raise HTTPException(400, mensagem_fechado(db, tenant_id, data, hoje))
