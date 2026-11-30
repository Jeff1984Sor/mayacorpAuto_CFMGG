"""Avaliação de desempenho (`rhd_*`): competências, ciclos, avaliações (auto + gestor), notas, metas e feedback."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Date, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, Timestamped, UtcDateTime

ESCALA_NOTAS = {1: "Abaixo do esperado", 2: "Atende parcialmente", 3: "Atende", 4: "Supera", 5: "Excepcional"}


class DesempCompetencia(Base, Timestamped):
    __tablename__ = "rhd_competencia"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    nome: Mapped[str] = mapped_column(String(100))
    descricao: Mapped[str | None] = mapped_column(String(255))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)


class DesempCiclo(Base, Timestamped):
    """Rascunho → aberto (gera uma avaliação por colaborador) → encerrado (nada mais muda)."""

    __tablename__ = "rhd_ciclo"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    nome: Mapped[str] = mapped_column(String(60))
    inicio: Mapped[date] = mapped_column(Date)
    fim: Mapped[date] = mapped_column(Date)
    prazo_auto: Mapped[date] = mapped_column(Date)
    prazo_gestor: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10), default="rascunho", index=True)  # rascunho | aberto | encerrado
    competencia_ids: Mapped[list[int]] = mapped_column(JSON, default=list)  # vazio = todas as ativas
    incluir_metas: Mapped[bool] = mapped_column(Boolean, default=True)
    criado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))


class DesempAvaliacao(Base, Timestamped):
    """Avaliação de um colaborador num ciclo. Sem gestor na ficha, quem avalia é o RH (avaliador vazio)."""

    __tablename__ = "rhd_avaliacao"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    ciclo_id: Mapped[int] = mapped_column(ForeignKey("rhd_ciclo.id", ondelete="CASCADE"), index=True)
    avaliado_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    avaliador_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="pendente_auto")  # pendente_auto | pendente_gestor | concluida
    nota_final: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    comentario_avaliado: Mapped[str | None] = mapped_column(Text)
    comentario_gestor: Mapped[str | None] = mapped_column(Text)
    pontos_fortes: Mapped[str | None] = mapped_column(Text)
    pontos_melhoria: Mapped[str | None] = mapped_column(Text)
    plano_desenvolvimento: Mapped[str | None] = mapped_column(Text)
    autoavaliada_em: Mapped[datetime | None] = mapped_column(UtcDateTime())
    concluida_em: Mapped[datetime | None] = mapped_column(UtcDateTime())

    ciclo: Mapped[DesempCiclo] = relationship()
    notas: Mapped[list["DesempNota"]] = relationship(cascade="all, delete-orphan", order_by="DesempNota.id")

    __table_args__ = (UniqueConstraint("ciclo_id", "avaliado_id", name="uq_rhd_avaliacao_ciclo_avaliado"),)


class DesempNota(Base):
    __tablename__ = "rhd_nota"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    avaliacao_id: Mapped[int] = mapped_column(ForeignKey("rhd_avaliacao.id", ondelete="CASCADE"), index=True)
    competencia_id: Mapped[int] = mapped_column(ForeignKey("rhd_competencia.id"))
    nota_auto: Mapped[int | None] = mapped_column(Integer)  # 1 a 5
    nota_gestor: Mapped[int | None] = mapped_column(Integer)
    comentario_auto: Mapped[str | None] = mapped_column(String(300))
    comentario_gestor: Mapped[str | None] = mapped_column(String(300))

    competencia: Mapped[DesempCompetencia] = relationship()

    __table_args__ = (UniqueConstraint("avaliacao_id", "competencia_id", name="uq_rhd_nota_avaliacao_competencia"),)


class DesempMeta(Base, Timestamped):
    __tablename__ = "rhd_meta"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    ciclo_id: Mapped[int | None] = mapped_column(ForeignKey("rhd_ciclo.id", ondelete="SET NULL"))
    titulo: Mapped[str] = mapped_column(String(160))
    descricao: Mapped[str | None] = mapped_column(Text)
    prazo: Mapped[date | None] = mapped_column(Date)
    peso: Mapped[int] = mapped_column(Integer, default=1)  # 1 normal | 2 importante | 3 crítica
    progresso: Mapped[int] = mapped_column(Integer, default=0)  # 0 a 100
    status: Mapped[str] = mapped_column(String(12), default="andamento")  # andamento | concluida | cancelada
    avaliacao_gestor: Mapped[str | None] = mapped_column(Text)
    criado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))


class DesempFeedback(Base, Timestamped):
    __tablename__ = "rhd_feedback"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    de_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    para_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    data: Mapped[date] = mapped_column(Date)
    tipo: Mapped[str] = mapped_column(String(12), default="reconhecimento")  # reconhecimento | construtivo
    texto: Mapped[str] = mapped_column(Text)
    visivel: Mapped[bool] = mapped_column(Boolean, default=True)  # quem recebe vê
