"""RH · férias, ausências, benefícios, onboarding e portal

Revision ID: d7a1c0e0a003
Revises: d7a1c0e0a002
"""

from collections.abc import Sequence

import sqlalchemy as sa

import app.core.db
from alembic import op

revision: str = "d7a1c0e0a003"
down_revision: str | Sequence[str] | None = "d7a1c0e0a002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _quando(nome: str, nullable: bool = True) -> sa.Column:
    return sa.Column(nome, app.core.db.UtcDateTime(timezone=True), nullable=nullable)


def _fk(nome: str, alvo: str, ondelete: str | None = None, nullable: bool = True) -> sa.Column:
    return sa.Column(nome, sa.Integer(), sa.ForeignKey(alvo, ondelete=ondelete), nullable=nullable)


def _tenant() -> sa.Column:
    return sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenant.id"), nullable=False)


def _id() -> sa.Column:
    return sa.Column("id", sa.Integer(), nullable=False)


def _carimbo() -> list[sa.Column]:
    return [_quando("criado_em", False), _quando("atualizado_em", False)]


def _index(tabela: str, *colunas: str) -> None:
    for c in colunas:
        op.create_index(f"ix_{tabela}_{c}", tabela, [c], unique=False)


def upgrade() -> None:
    op.create_table(
        "rh_aus_config",
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenant.id"), nullable=False),
        sa.Column("aprovadores_ids", sa.JSON(), nullable=False),
        sa.Column("emails_avisos", sa.JSON(), nullable=False),
        sa.Column("dias_alerta_vencimento", sa.Integer(), nullable=False),
        _fk("responsavel_rh_id", "usuario.id", "SET NULL"),
        _fk("responsavel_ti_id", "usuario.id", "SET NULL"),
        *_carimbo(),
        sa.PrimaryKeyConstraint("tenant_id", name="pk_rh_aus_config"),
    )

    op.create_table(
        "rh_aus_tipo",
        _id(),
        _tenant(),
        sa.Column("nome", sa.String(length=80), nullable=False),
        sa.Column("codigo", sa.String(length=30), nullable=False),
        sa.Column("cor", sa.String(length=7), nullable=False),
        sa.Column("desconta_ferias", sa.Boolean(), nullable=False),
        sa.Column("exige_anexo", sa.Boolean(), nullable=False),
        sa.Column("exige_aprovacao", sa.Boolean(), nullable=False),
        sa.Column("reserva_de_ferias", sa.Boolean(), nullable=False),
        sa.Column("dias_por_periodo", sa.Integer(), nullable=False),
        sa.Column("contagem", sa.String(length=8), nullable=False),
        sa.Column("aprovadores_ids", sa.JSON(), nullable=False),
        sa.Column("ativo", sa.Boolean(), nullable=False),
        sa.Column("sistema", sa.Boolean(), nullable=False),
        *_carimbo(),
        sa.PrimaryKeyConstraint("id", name="pk_rh_aus_tipo"),
        sa.UniqueConstraint("tenant_id", "codigo", name="uq_rh_aus_tipo_codigo"),
    )
    _index("rh_aus_tipo", "tenant_id")

    op.create_table(
        "rh_aus_feriado",
        _id(),
        _tenant(),
        sa.Column("data", sa.Date(), nullable=False),
        sa.Column("nome", sa.String(length=80), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_rh_aus_feriado"),
        sa.UniqueConstraint("tenant_id", "data", name="uq_rh_aus_feriado_data"),
    )
    _index("rh_aus_feriado", "tenant_id")

    op.create_table(
        "rh_aus_periodo",
        _id(),
        _tenant(),
        _fk("usuario_id", "usuario.id", "CASCADE", nullable=False),
        sa.Column("inicio", sa.Date(), nullable=False),
        sa.Column("fim", sa.Date(), nullable=False),
        sa.Column("dias_direito", sa.Integer(), nullable=False),
        sa.Column("dias_usados", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_rh_aus_periodo"),
        sa.UniqueConstraint("usuario_id", "inicio", name="uq_rh_aus_periodo_usuario_id"),
    )
    _index("rh_aus_periodo", "tenant_id", "usuario_id")

    op.create_table(
        "rh_ausencia",
        _id(),
        _tenant(),
        _fk("usuario_id", "usuario.id", "CASCADE", nullable=False),
        _fk("tipo_id", "rh_aus_tipo.id", nullable=False),
        sa.Column("data_inicio", sa.Date(), nullable=False),
        sa.Column("data_fim", sa.Date(), nullable=False),
        sa.Column("meio_periodo", sa.Boolean(), nullable=False),
        sa.Column("dias_corridos", sa.Integer(), nullable=False),
        sa.Column("dias_uteis", sa.Integer(), nullable=False),
        sa.Column("observacao", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=10), nullable=False),
        _fk("solicitado_por_id", "usuario.id", "SET NULL"),
        _fk("decidido_por_id", "usuario.id", "SET NULL"),
        _quando("decidido_em"),
        sa.Column("motivo_decisao", sa.String(length=255), nullable=True),
        _fk("substituto_id", "usuario.id", "SET NULL"),
        _fk("periodo_id", "rh_aus_periodo.id", "SET NULL"),
        *_carimbo(),
        sa.PrimaryKeyConstraint("id", name="pk_rh_ausencia"),
    )
    _index("rh_ausencia", "tenant_id", "usuario_id", "tipo_id", "data_inicio", "data_fim", "status")

    op.create_table(
        "rh_aus_andamento",
        _id(),
        _fk("ausencia_id", "rh_ausencia.id", "CASCADE", nullable=False),
        sa.Column("tipo", sa.String(length=10), nullable=False),
        _fk("autor_id", "usuario.id", "SET NULL"),
        sa.Column("texto", sa.Text(), nullable=True),
        sa.Column("anexo_path", sa.String(length=500), nullable=True),
        sa.Column("anexo_nome", sa.String(length=255), nullable=True),
        _quando("quando", False),
        sa.PrimaryKeyConstraint("id", name="pk_rh_aus_andamento"),
    )
    _index("rh_aus_andamento", "ausencia_id")

    op.create_table(
        "rh_ben_tipo",
        _id(),
        _tenant(),
        sa.Column("nome", sa.String(length=80), nullable=False),
        sa.Column("descricao", sa.String(length=200), nullable=True),
        sa.Column("periodicidade", sa.String(length=8), nullable=False),
        sa.Column("valor_padrao", sa.Numeric(12, 2), nullable=False),
        sa.Column("gera_conta_pagar", sa.Boolean(), nullable=False),
        _fk("categoria_id", "fin_categoria.id", "SET NULL"),
        _fk("subcategoria_id", "fin_subcategoria.id", "SET NULL"),
        sa.Column("ativo", sa.Boolean(), nullable=False),
        *_carimbo(),
        sa.PrimaryKeyConstraint("id", name="pk_rh_ben_tipo"),
    )
    _index("rh_ben_tipo", "tenant_id")

    op.create_table(
        "rh_beneficio",
        _id(),
        _tenant(),
        _fk("usuario_id", "usuario.id", "CASCADE", nullable=False),
        _fk("tipo_id", "rh_ben_tipo.id", nullable=False),
        sa.Column("valor", sa.Numeric(12, 2), nullable=False),
        sa.Column("desconto_colaborador", sa.Numeric(12, 2), nullable=False),
        sa.Column("inicio", sa.Date(), nullable=False),
        sa.Column("fim", sa.Date(), nullable=True),
        sa.Column("ativo", sa.Boolean(), nullable=False),
        sa.Column("observacao", sa.String(length=200), nullable=True),
        sa.Column("grupo_recorrencia", sa.String(length=32), nullable=True),
        _fk("conta_pagar_id", "fin_conta_pagar.id", "SET NULL"),
        _fk("criado_por_id", "usuario.id", "SET NULL"),
        *_carimbo(),
        sa.PrimaryKeyConstraint("id", name="pk_rh_beneficio"),
    )
    _index("rh_beneficio", "tenant_id", "usuario_id", "tipo_id")

    op.create_table(
        "rh_onb_modelo",
        _id(),
        _tenant(),
        sa.Column("nome", sa.String(length=120), nullable=False),
        sa.Column("tipo", sa.String(length=12), nullable=False),
        _fk("cargo_id", "cargo.id", "SET NULL"),
        sa.Column("ativo", sa.Boolean(), nullable=False),
        *_carimbo(),
        sa.PrimaryKeyConstraint("id", name="pk_rh_onb_modelo"),
    )
    _index("rh_onb_modelo", "tenant_id")

    op.create_table(
        "rh_onb_modelo_item",
        _id(),
        _fk("modelo_id", "rh_onb_modelo.id", "CASCADE", nullable=False),
        sa.Column("ordem", sa.Integer(), nullable=False),
        sa.Column("titulo", sa.String(length=160), nullable=False),
        sa.Column("descricao", sa.Text(), nullable=True),
        sa.Column("responsavel_tipo", sa.String(length=12), nullable=False),
        _fk("responsavel_id", "usuario.id", "SET NULL"),
        sa.Column("prazo_dias", sa.Integer(), nullable=False),
        sa.Column("obrigatorio", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_rh_onb_modelo_item"),
    )
    _index("rh_onb_modelo_item", "modelo_id")

    op.create_table(
        "rh_onb_processo",
        _id(),
        _tenant(),
        _fk("usuario_id", "usuario.id", "CASCADE", nullable=False),
        sa.Column("tipo", sa.String(length=12), nullable=False),
        _fk("modelo_id", "rh_onb_modelo.id", "SET NULL"),
        sa.Column("nome", sa.String(length=120), nullable=False),
        sa.Column("data_referencia", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        _fk("iniciado_por_id", "usuario.id", "SET NULL"),
        _quando("concluido_em"),
        *_carimbo(),
        sa.PrimaryKeyConstraint("id", name="pk_rh_onb_processo"),
    )
    _index("rh_onb_processo", "tenant_id", "usuario_id", "status")

    op.create_table(
        "rh_onb_item",
        _id(),
        _fk("processo_id", "rh_onb_processo.id", "CASCADE", nullable=False),
        sa.Column("ordem", sa.Integer(), nullable=False),
        sa.Column("titulo", sa.String(length=160), nullable=False),
        sa.Column("descricao", sa.Text(), nullable=True),
        _fk("responsavel_id", "usuario.id", "SET NULL"),
        sa.Column("prazo", sa.Date(), nullable=False),
        sa.Column("obrigatorio", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=14), nullable=False),
        _fk("concluido_por_id", "usuario.id", "SET NULL"),
        _quando("concluido_em"),
        sa.Column("observacao", sa.String(length=255), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_rh_onb_item"),
    )
    _index("rh_onb_item", "processo_id", "responsavel_id")


def downgrade() -> None:
    for tabela in ("rh_onb_item", "rh_onb_processo", "rh_onb_modelo_item", "rh_onb_modelo", "rh_beneficio", "rh_ben_tipo",
                   "rh_aus_andamento", "rh_ausencia", "rh_aus_periodo", "rh_aus_feriado", "rh_aus_tipo", "rh_aus_config"):
        op.drop_table(tabela)
