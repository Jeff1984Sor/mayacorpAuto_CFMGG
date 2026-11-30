"""Tabelas deste pacote (todas com tenant_id, como o resto do sistema).

Férias e ausências (`rh_aus_*` e `rh_ausencia`), benefícios (`rh_ben_*` e `rh_beneficio`) e onboarding/desligamento
(`rh_onb_*`). A pessoa é sempre o `usuario` (colaborador = profissional): nada aqui guarda nome ou e-mail de gente.

O saldo de férias é guardado por período aquisitivo (`dias_usados`), mas nunca é editado à mão: `ferias.recalcular`
refaz tudo a partir das férias aprovadas (idempotente), como no RCA.
"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Date, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, Timestamped, UtcDateTime, agora

Dinheiro = Numeric(12, 2)

# ------------------------------------------------------------------ situação dos pedidos
PENDENTE, APROVADA, RECUSADA, CANCELADA = "pendente", "aprovada", "recusada", "cancelada"
STATUS_AUSENCIA = (PENDENTE, APROVADA, RECUSADA, CANCELADA)
ABERTAS = (PENDENTE, APROVADA)
ANDAMENTOS = ("pedido", "aprovado", "recusado", "cancelado", "mensagem")


class ConfigAusencias(Base, Timestamped):
    """Quem recebe os pedidos e os avisos do RH (uma linha por escritório)."""

    __tablename__ = "rh_aus_config"

    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), primary_key=True)
    # quem recebe e decide os pedidos de ausência (vazio = gestor da ficha, senão quem tem a permissão de aprovar)
    aprovadores_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    emails_avisos: Mapped[list[str]] = mapped_column(JSON, default=list)  # cópia dos avisos de férias vencendo
    dias_alerta_vencimento: Mapped[int] = mapped_column(Integer, default=60)
    # onboarding: quem responde pelos itens "RH" e "TI" dos checklists
    responsavel_rh_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    responsavel_ti_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))


class TipoAusencia(Base, Timestamped):
    """Férias, atestado, home office, licença... com as regras de cada um.

    O tipo que desconta das férias guarda a regra do direito: quantos dias a cada 12 meses de casa e se a conta é em
    dias corridos (CLT, padrão 30) ou dias úteis (sem fim de semana e feriado, como o RCA: 22).
    """

    __tablename__ = "rh_aus_tipo"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    nome: Mapped[str] = mapped_column(String(80))
    codigo: Mapped[str] = mapped_column(String(30))
    cor: Mapped[str] = mapped_column(String(7), default="#7C8FFF")
    desconta_ferias: Mapped[bool] = mapped_column(Boolean, default=False)
    exige_anexo: Mapped[bool] = mapped_column(Boolean, default=False)
    exige_aprovacao: Mapped[bool] = mapped_column(Boolean, default=True)
    # garante datas futuras sem saldo hoje; ao ser aprovada vira Férias
    reserva_de_ferias: Mapped[bool] = mapped_column(Boolean, default=False)
    dias_por_periodo: Mapped[int] = mapped_column(Integer, default=30)
    contagem: Mapped[str] = mapped_column(String(8), default="corridos")  # corridos | uteis
    # preenchido: só estas pessoas recebem e decidem os pedidos deste tipo
    aprovadores_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    sistema: Mapped[bool] = mapped_column(Boolean, default=False)  # criado pelo sistema: não é excluído

    __table_args__ = (UniqueConstraint("tenant_id", "codigo", name="uq_rh_aus_tipo_codigo"),)


class FeriadoAusencias(Base):
    """FeriadoAusencias do escritório (estadual, municipal, ponte). Os nacionais e móveis o sistema já conhece."""

    __tablename__ = "rh_aus_feriado"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    data: Mapped[date] = mapped_column(Date)
    nome: Mapped[str] = mapped_column(String(80))

    __table_args__ = (UniqueConstraint("tenant_id", "data", name="uq_rh_aus_feriado_data"),)


class PeriodoAquisitivo(Base):
    """Cada 12 meses de casa (a partir da admissão) dão direito a `dias_direito` dias de férias."""

    __tablename__ = "rh_aus_periodo"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    inicio: Mapped[date] = mapped_column(Date)
    fim: Mapped[date] = mapped_column(Date)
    dias_direito: Mapped[int] = mapped_column(Integer, default=30)
    dias_usados: Mapped[int] = mapped_column(Integer, default=0)

    __table_args__ = (UniqueConstraint("usuario_id", "inicio", name="uq_rh_aus_periodo_usuario_id"),)

    @property
    def saldo(self) -> int:
        return max(self.dias_direito - self.dias_usados, 0)


class Ausencia(Base, Timestamped):
    __tablename__ = "rh_ausencia"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    tipo_id: Mapped[int] = mapped_column(ForeignKey("rh_aus_tipo.id"), index=True)
    data_inicio: Mapped[date] = mapped_column(Date, index=True)
    data_fim: Mapped[date] = mapped_column(Date, index=True)
    meio_periodo: Mapped[bool] = mapped_column(Boolean, default=False)
    dias_corridos: Mapped[int] = mapped_column(Integer, default=0)
    dias_uteis: Mapped[int] = mapped_column(Integer, default=0)
    observacao: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default=PENDENTE, index=True)
    solicitado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    decidido_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    decidido_em: Mapped[datetime | None] = mapped_column(UtcDateTime())
    motivo_decisao: Mapped[str | None] = mapped_column(String(255))
    substituto_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    periodo_id: Mapped[int | None] = mapped_column(ForeignKey("rh_aus_periodo.id", ondelete="SET NULL"))

    tipo: Mapped[TipoAusencia] = relationship()
    andamentos: Mapped[list["AndamentoAusencia"]] = relationship(
        back_populates="ausencia", cascade="all, delete-orphan", order_by="AndamentoAusencia.id")


class AndamentoAusencia(Base):
    """Histórico do pedido: quem pediu, quem decidiu, a conversa e os anexos (o atestado vai no andamento do pedido)."""

    __tablename__ = "rh_aus_andamento"

    id: Mapped[int] = mapped_column(primary_key=True)
    ausencia_id: Mapped[int] = mapped_column(ForeignKey("rh_ausencia.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[str] = mapped_column(String(10), default="mensagem")
    autor_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    texto: Mapped[str | None] = mapped_column(Text)
    anexo_path: Mapped[str | None] = mapped_column(String(500))
    anexo_nome: Mapped[str | None] = mapped_column(String(255))
    quando: Mapped[datetime] = mapped_column(UtcDateTime(), default=agora)

    ausencia: Mapped[Ausencia] = relationship(back_populates="andamentos")


# ------------------------------------------------------------------ benefícios
PERIODICIDADES = ("mensal", "anual", "unico")


class TipoBeneficio(Base, Timestamped):
    __tablename__ = "rh_ben_tipo"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    nome: Mapped[str] = mapped_column(String(80))
    descricao: Mapped[str | None] = mapped_column(String(200))
    periodicidade: Mapped[str] = mapped_column(String(8), default="mensal")
    valor_padrao: Mapped[Decimal] = mapped_column(Dinheiro, default=Decimal(0))
    # gera as contas a pagar do benefício (Financeiro), na categoria escolhida (vazio = "Benefícios")
    gera_conta_pagar: Mapped[bool] = mapped_column(Boolean, default=True)
    categoria_id: Mapped[int | None] = mapped_column(ForeignKey("fin_categoria.id", ondelete="SET NULL"))
    subcategoria_id: Mapped[int | None] = mapped_column(ForeignKey("fin_subcategoria.id", ondelete="SET NULL"))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)


class Beneficio(Base, Timestamped):
    """Benefício concedido a um colaborador. As contas a pagar da série ficam ligadas pelo grupo da recorrência."""

    __tablename__ = "rh_beneficio"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    tipo_id: Mapped[int] = mapped_column(ForeignKey("rh_ben_tipo.id"), index=True)
    valor: Mapped[Decimal] = mapped_column(Dinheiro, default=Decimal(0))
    # parte paga pelo colaborador (coparticipação / desconto em folha): o custo do escritório é valor − desconto
    desconto_colaborador: Mapped[Decimal] = mapped_column(Dinheiro, default=Decimal(0))
    inicio: Mapped[date] = mapped_column(Date)
    fim: Mapped[date | None] = mapped_column(Date)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    observacao: Mapped[str | None] = mapped_column(String(200))
    grupo_recorrencia: Mapped[str | None] = mapped_column(String(32))
    conta_pagar_id: Mapped[int | None] = mapped_column(ForeignKey("fin_conta_pagar.id", ondelete="SET NULL"))
    criado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))

    tipo: Mapped[TipoBeneficio] = relationship()


# ------------------------------------------------------------------ onboarding e desligamento
TIPOS_PROCESSO = ("onboarding", "desligamento")
RESPONSAVEIS = ("rh", "gestor", "ti", "colaborador", "outro")


class ModeloChecklist(Base, Timestamped):
    __tablename__ = "rh_onb_modelo"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    nome: Mapped[str] = mapped_column(String(120))
    tipo: Mapped[str] = mapped_column(String(12), default="onboarding")
    cargo_id: Mapped[int | None] = mapped_column(ForeignKey("cargo.id", ondelete="SET NULL"))  # vazio = qualquer cargo
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)

    itens: Mapped[list["ItemModeloChecklist"]] = relationship(
        back_populates="modelo", cascade="all, delete-orphan", order_by=lambda: [ItemModeloChecklist.ordem, ItemModeloChecklist.id])


class ItemModeloChecklist(Base):
    __tablename__ = "rh_onb_modelo_item"

    id: Mapped[int] = mapped_column(primary_key=True)
    modelo_id: Mapped[int] = mapped_column(ForeignKey("rh_onb_modelo.id", ondelete="CASCADE"), index=True)
    ordem: Mapped[int] = mapped_column(Integer, default=1)
    titulo: Mapped[str] = mapped_column(String(160))
    descricao: Mapped[str | None] = mapped_column(Text)
    responsavel_tipo: Mapped[str] = mapped_column(String(12), default="rh")
    responsavel_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))  # só "outro"
    prazo_dias: Mapped[int] = mapped_column(Integer, default=0)  # em relação à data de referência; negativo = antes
    obrigatorio: Mapped[bool] = mapped_column(Boolean, default=True)

    modelo: Mapped[ModeloChecklist] = relationship(back_populates="itens")


class ProcessoOnboarding(Base, Timestamped):
    """Checklist de um colaborador (admissão ou desligamento), copiado do modelo na hora de iniciar."""

    __tablename__ = "rh_onb_processo"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[str] = mapped_column(String(12), default="onboarding")
    modelo_id: Mapped[int | None] = mapped_column(ForeignKey("rh_onb_modelo.id", ondelete="SET NULL"))
    nome: Mapped[str] = mapped_column(String(120))
    data_referencia: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(12), default="andamento", index=True)  # andamento | concluido | cancelado
    iniciado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    concluido_em: Mapped[datetime | None] = mapped_column(UtcDateTime())

    itens: Mapped[list["ItemOnboarding"]] = relationship(
        back_populates="processo", cascade="all, delete-orphan", order_by=lambda: [ItemOnboarding.ordem, ItemOnboarding.id])


class ItemOnboarding(Base):
    __tablename__ = "rh_onb_item"

    id: Mapped[int] = mapped_column(primary_key=True)
    processo_id: Mapped[int] = mapped_column(ForeignKey("rh_onb_processo.id", ondelete="CASCADE"), index=True)
    ordem: Mapped[int] = mapped_column(Integer, default=1)
    titulo: Mapped[str] = mapped_column(String(160))
    descricao: Mapped[str | None] = mapped_column(Text)
    responsavel_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"), index=True)
    prazo: Mapped[date] = mapped_column(Date)
    obrigatorio: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(14), default="pendente")  # pendente | concluido | nao_aplica
    concluido_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    concluido_em: Mapped[datetime | None] = mapped_column(UtcDateTime())
    observacao: Mapped[str | None] = mapped_column(String(255))

    processo: Mapped[ProcessoOnboarding] = relationship(back_populates="itens")
