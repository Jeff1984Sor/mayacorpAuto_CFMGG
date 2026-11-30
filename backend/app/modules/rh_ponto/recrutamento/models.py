"""Recrutamento (`rhr_*`): vagas com etapas próprias (o funil), candidatos (banco de talentos), candidaturas,
entrevistas e o histórico de cada candidatura."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamped, UtcDateTime

ETAPAS_PADRAO = ["Triagem", "Entrevista RH", "Entrevista gestor", "Proposta", "Contratado"]
MODALIDADES = {"presencial": "Presencial", "hibrido": "Híbrido", "remoto": "Remoto"}
TIPOS_CONTRATO = {"clt": "CLT", "pj": "PJ", "estagio": "Estágio", "autonomo": "Autônomo", "temporario": "Temporário"}
ORIGENS = {"portal": "Portal de vagas", "indicacao": "Indicação", "linkedin": "LinkedIn", "outro": "Outro"}


class RecrutVaga(Base, Timestamped):
    __tablename__ = "rhr_vaga"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    titulo: Mapped[str] = mapped_column(String(160))
    cargo_id: Mapped[int | None] = mapped_column(ForeignKey("cargo.id", ondelete="SET NULL"))
    departamento: Mapped[str | None] = mapped_column(String(120))
    descricao: Mapped[str] = mapped_column(Text, default="")
    requisitos: Mapped[str | None] = mapped_column(Text)
    tipo_contrato: Mapped[str] = mapped_column(String(12), default="clt")
    modalidade: Mapped[str] = mapped_column(String(12), default="hibrido")
    cidade: Mapped[str | None] = mapped_column(String(100))
    salario_min: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    salario_max: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    exibir_salario: Mapped[bool] = mapped_column(Boolean, default=False)
    quantidade: Mapped[int] = mapped_column(Integer, default=1)
    gestor_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(10), default="rascunho", index=True)  # rascunho | aberta | pausada | encerrada
    publica: Mapped[bool] = mapped_column(Boolean, default=True)  # aparece no portal de vagas
    aberta_em: Mapped[date | None] = mapped_column(Date)
    encerrada_em: Mapped[date | None] = mapped_column(Date)
    criado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))


class RecrutEtapa(Base):
    __tablename__ = "rhr_etapa"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    vaga_id: Mapped[int] = mapped_column(ForeignKey("rhr_vaga.id", ondelete="CASCADE"), index=True)
    ordem: Mapped[int] = mapped_column(Integer, default=1)
    nome: Mapped[str] = mapped_column(String(60))


class RecrutCandidato(Base, Timestamped):
    """Banco de talentos: o mesmo e-mail é a mesma pessoa (candidaturas a vagas diferentes ficam juntas)."""

    __tablename__ = "rhr_candidato"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    nome: Mapped[str] = mapped_column(String(160))
    email: Mapped[str] = mapped_column(String(200), index=True)
    telefone: Mapped[str | None] = mapped_column(String(40))
    cidade: Mapped[str | None] = mapped_column(String(100))
    linkedin: Mapped[str | None] = mapped_column(String(300))
    oab: Mapped[str | None] = mapped_column(String(30))
    curriculo_path: Mapped[str | None] = mapped_column(String(500))
    curriculo_nome: Mapped[str | None] = mapped_column(String(200))
    origem: Mapped[str] = mapped_column(String(10), default="portal")
    consentimento_lgpd: Mapped[bool] = mapped_column(Boolean, default=False)
    observacoes: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (UniqueConstraint("tenant_id", "email", name="uq_rhr_candidato_email"),)


class RecrutCandidatura(Base, Timestamped):
    __tablename__ = "rhr_candidatura"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    vaga_id: Mapped[int] = mapped_column(ForeignKey("rhr_vaga.id", ondelete="CASCADE"), index=True)
    candidato_id: Mapped[int] = mapped_column(ForeignKey("rhr_candidato.id", ondelete="CASCADE"), index=True)
    etapa_id: Mapped[int | None] = mapped_column(ForeignKey("rhr_etapa.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(12), default="em_processo")  # em_processo | aprovado | reprovado | desistiu
    avaliacao_interna: Mapped[int | None] = mapped_column(Integer)  # 1 a 5
    observacoes: Mapped[str | None] = mapped_column(Text)
    responsavel_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    contratado_em: Mapped[date | None] = mapped_column(Date)

    __table_args__ = (UniqueConstraint("vaga_id", "candidato_id", name="uq_rhr_candidatura_vaga_candidato"),)


class RecrutEntrevista(Base, Timestamped):
    __tablename__ = "rhr_entrevista"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    candidatura_id: Mapped[int] = mapped_column(ForeignKey("rhr_candidatura.id", ondelete="CASCADE"), index=True)
    data_hora: Mapped[datetime] = mapped_column(UtcDateTime(), index=True)
    entrevistador_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    tipo: Mapped[str] = mapped_column(String(8), default="rh")  # rh | tecnica | gestor
    local_ou_link: Mapped[str | None] = mapped_column(String(200))
    feedback: Mapped[str | None] = mapped_column(Text)
    nota: Mapped[int | None] = mapped_column(Integer)
    realizada: Mapped[bool] = mapped_column(Boolean, default=False)


class RecrutHistorico(Base, Timestamped):
    __tablename__ = "rhr_historico"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    candidatura_id: Mapped[int] = mapped_column(ForeignKey("rhr_candidatura.id", ondelete="CASCADE"), index=True)
    quem_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    de_etapa: Mapped[str | None] = mapped_column(String(60))
    para_etapa: Mapped[str | None] = mapped_column(String(60))
    comentario: Mapped[str | None] = mapped_column(String(255))
