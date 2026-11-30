"""RH · equipamentos

Revision ID: d7a1c0e0a002
Revises: d7a1c0e0a001
"""

from collections.abc import Sequence

import sqlalchemy as sa

import app.core.db
from alembic import op

revision: str = "d7a1c0e0a002"
down_revision: str | Sequence[str] | None = "d7a1c0e0a001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _quando(nome: str, nullable: bool = True) -> sa.Column:
    return sa.Column(nome, app.core.db.UtcDateTime(timezone=True), nullable=nullable)


def _fk(nome: str, alvo: str, ondelete: str | None = None, nullable: bool = True) -> sa.Column:
    return sa.Column(nome, sa.Integer(), sa.ForeignKey(alvo, ondelete=ondelete), nullable=nullable)


def _tenant() -> sa.Column:
    return sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenant.id"), nullable=False)


def _index(tabela: str, *colunas: str) -> None:
    for c in colunas:
        op.create_index(f"ix_{tabela}_{c}", tabela, [c], unique=False)


def upgrade() -> None:
    op.create_table(
        "eqp_catalogo",
        sa.Column("id", sa.Integer(), nullable=False),
        _tenant(),
        sa.Column("catalogo", sa.String(length=12), nullable=False),
        sa.Column("nome", sa.String(length=100), nullable=False),
        sa.Column("ativo", sa.Boolean(), nullable=False),
        _quando("criado_em", False),
        _quando("atualizado_em", False),
        sa.PrimaryKeyConstraint("id", name="pk_eqp_catalogo"),
        sa.UniqueConstraint("tenant_id", "catalogo", "nome", name="uq_eqp_catalogo_nome"),
    )
    _index("eqp_catalogo", "tenant_id")

    op.create_table(
        "eqp_equipamento",
        sa.Column("id", sa.Integer(), nullable=False),
        _tenant(),
        sa.Column("numero_item", sa.String(length=50), nullable=True),
        sa.Column("nome", sa.String(length=200), nullable=False),
        _fk("tipo_id", "eqp_catalogo.id", "SET NULL"),
        _fk("categoria_id", "eqp_catalogo.id", "SET NULL"),
        _fk("marca_id", "eqp_catalogo.id", "SET NULL"),
        _fk("status_id", "eqp_catalogo.id", "SET NULL"),
        sa.Column("modelo", sa.String(length=100), nullable=True),
        sa.Column("numero_serie", sa.String(length=50), nullable=True),
        sa.Column("hostname", sa.String(length=100), nullable=True),
        sa.Column("data_compra", sa.Date(), nullable=True),
        sa.Column("loja_compra", sa.String(length=100), nullable=True),
        sa.Column("valor_pago", sa.Numeric(12, 2), nullable=True),
        sa.Column("pago_por", sa.String(length=12), nullable=True),
        _fk("usuario_id", "usuario.id", "SET NULL"),
        sa.Column("posse", sa.String(length=120), nullable=True),
        sa.Column("telefone", sa.String(length=20), nullable=True),
        sa.Column("anydesk", sa.String(length=50), nullable=True),
        sa.Column("observacao", sa.Text(), nullable=True),
        sa.Column("sistema_operacional", sa.String(length=150), nullable=True),
        sa.Column("processador", sa.String(length=150), nullable=True),
        sa.Column("memoria_ram", sa.String(length=100), nullable=True),
        sa.Column("espaco_disco", sa.String(length=100), nullable=True),
        sa.Column("tela", sa.String(length=150), nullable=True),
        sa.Column("garantia_ate", sa.Date(), nullable=True),
        sa.Column("ficha_tecnica", sa.Text(), nullable=True),
        sa.Column("softwares_instalados", sa.Text(), nullable=True),
        _quando("ultima_leitura"),
        _quando("criado_em", False),
        _quando("atualizado_em", False),
        sa.PrimaryKeyConstraint("id", name="pk_eqp_equipamento"),
    )
    _index("eqp_equipamento", "tenant_id", "numero_item", "usuario_id")

    op.create_table(
        "eqp_foto",
        sa.Column("id", sa.Integer(), nullable=False),
        _tenant(),
        _fk("equipamento_id", "eqp_equipamento.id", "CASCADE", nullable=False),
        sa.Column("caminho", sa.String(length=500), nullable=False),
        sa.Column("legenda", sa.String(length=150), nullable=True),
        sa.Column("ordem", sa.Integer(), nullable=False),
        _fk("enviado_por_id", "usuario.id", "SET NULL"),
        _quando("criado_em", False),
        sa.PrimaryKeyConstraint("id", name="pk_eqp_foto"),
    )
    _index("eqp_foto", "tenant_id", "equipamento_id")

    op.create_table(
        "eqp_config",
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenant.id"), nullable=False),
        sa.Column("texto_termo", sa.Text(), nullable=True),
        sa.Column("emails_financeiro", sa.JSON(), nullable=False),
        _quando("criado_em", False),
        _quando("atualizado_em", False),
        sa.PrimaryKeyConstraint("tenant_id", name="pk_eqp_config"),
    )

    op.create_table(
        "eqp_termo",
        sa.Column("id", sa.Integer(), nullable=False),
        _tenant(),
        _fk("usuario_id", "usuario.id", "CASCADE", nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("itens", sa.JSON(), nullable=False),
        sa.Column("assinatura_itens", sa.String(length=64), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column("token", sa.String(length=32), nullable=False),
        _fk("criado_por_id", "usuario.id", "SET NULL"),
        _quando("criado_em", False),
        _quando("enviado_em"),
        sa.Column("enviado_para", sa.String(length=255), nullable=True),
        _quando("respondido_em"),
        _fk("aceito_por_id", "usuario.id", "SET NULL"),
        sa.Column("aceito_nome", sa.String(length=150), nullable=True),
        sa.Column("aceito_ip", sa.String(length=45), nullable=True),
        sa.Column("aceito_via", sa.String(length=10), nullable=True),
        sa.Column("observacao", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_eqp_termo"),
        sa.UniqueConstraint("token", name="uq_eqp_termo_token"),
    )
    _index("eqp_termo", "tenant_id", "usuario_id")

    op.create_table(
        "eqp_envio",
        sa.Column("id", sa.Integer(), nullable=False),
        _tenant(),
        _fk("usuario_id", "usuario.id", "CASCADE", nullable=False),
        _fk("termo_id", "eqp_termo.id", "SET NULL"),
        sa.Column("tipo", sa.String(length=12), nullable=False),
        sa.Column("para", sa.String(length=500), nullable=False),
        sa.Column("assunto", sa.String(length=255), nullable=False),
        sa.Column("sucesso", sa.Boolean(), nullable=False),
        sa.Column("erro", sa.Text(), nullable=True),
        _fk("enviado_por_id", "usuario.id", "SET NULL"),
        _quando("enviado_em", False),
        sa.PrimaryKeyConstraint("id", name="pk_eqp_envio"),
    )
    _index("eqp_envio", "tenant_id", "usuario_id")


def downgrade() -> None:
    for tabela in ("eqp_envio", "eqp_termo", "eqp_config", "eqp_foto", "eqp_equipamento", "eqp_catalogo"):
        op.drop_table(tabela)
