"""comercial (CRM): prospect no cadastro do cliente, funil, oportunidades, atividades, propostas e linha do tempo

Revision ID: c4e7a2b9d801
Revises: a7d4c2e9b310
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c4e7a2b9d801"
down_revision: str | Sequence[str] | None = "a7d4c2e9b310"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TS = sa.DateTime(timezone=True)


def _ts() -> list[sa.Column]:
    return [sa.Column("criado_em", TS, nullable=False), sa.Column("atualizado_em", TS, nullable=False)]


def upgrade() -> None:
    # o prospect é o próprio cadastro do cliente com a marca ligada; os clientes de hoje ficam como estão (falso)
    with op.batch_alter_table("tomador", schema=None) as b:
        b.add_column(sa.Column("eh_prospect", sa.Boolean(), server_default=sa.false(), nullable=False))
        b.add_column(sa.Column("prospect_origem", sa.String(length=20), nullable=True))
        b.add_column(sa.Column("prospect_responsavel_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("prospect_segmento", sa.String(length=100), nullable=True))
        b.add_column(sa.Column("prospect_desde", sa.Date(), nullable=True))
        b.add_column(sa.Column("convertido_em", sa.Date(), nullable=True))
        b.add_column(sa.Column("convertido_por_id", sa.Integer(), nullable=True))
        b.create_index(b.f("ix_tomador_eh_prospect"), ["eh_prospect"], unique=False)
        b.create_foreign_key(b.f("fk_tomador_prospect_responsavel_id_usuario"), "usuario", ["prospect_responsavel_id"], ["id"])
        b.create_foreign_key(b.f("fk_tomador_convertido_por_id_usuario"), "usuario", ["convertido_por_id"], ["id"])

    op.create_table(
        "crm_etapa",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("nome", sa.String(length=80), nullable=False),
        sa.Column("ordem", sa.Integer(), nullable=False),
        sa.Column("probabilidade", sa.Integer(), nullable=False),
        sa.Column("cor", sa.String(length=7), nullable=True),
        sa.Column("ativo", sa.Boolean(), server_default=sa.true(), nullable=False),
        *_ts(),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_crm_etapa_tenant_id"), "crm_etapa", ["tenant_id"], unique=False)

    op.create_table(
        "crm_motivo_perda",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("nome", sa.String(length=100), nullable=False),
        sa.Column("ordem", sa.Integer(), nullable=False),
        sa.Column("ativo", sa.Boolean(), server_default=sa.true(), nullable=False),
        *_ts(),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_crm_motivo_perda_tenant_id"), "crm_motivo_perda", ["tenant_id"], unique=False)

    op.create_table(
        "crm_oportunidade",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("tomador_id", sa.Integer(), nullable=False),
        sa.Column("titulo", sa.String(length=200), nullable=False),
        sa.Column("descricao", sa.Text(), nullable=True),
        sa.Column("valor_estimado", sa.Numeric(14, 2), server_default="0", nullable=False),
        sa.Column("area_id", sa.Integer(), nullable=True),
        sa.Column("tipo_servico", sa.String(length=100), nullable=True),
        sa.Column("etapa_id", sa.Integer(), nullable=True),
        sa.Column("situacao", sa.String(length=10), server_default="aberta", nullable=False),
        sa.Column("previsao_fechamento", sa.Date(), nullable=True),
        sa.Column("responsavel_id", sa.Integer(), nullable=True),
        sa.Column("origem", sa.String(length=20), nullable=True),
        sa.Column("proxima_acao", sa.String(length=300), nullable=True),
        sa.Column("proxima_acao_data", sa.Date(), nullable=True),
        sa.Column("tarefa_id", sa.Integer(), nullable=True),
        sa.Column("aberta_em", sa.Date(), nullable=False),
        sa.Column("entrou_etapa_em", sa.Date(), nullable=True),
        sa.Column("ultima_movimentacao", sa.Date(), nullable=True),
        sa.Column("fechada_em", sa.Date(), nullable=True),
        sa.Column("valor_fechado", sa.Numeric(14, 2), nullable=True),
        sa.Column("motivo_perda_id", sa.Integer(), nullable=True),
        sa.Column("perda_observacao", sa.Text(), nullable=True),
        sa.Column("contrato_id", sa.Integer(), nullable=True),
        sa.Column("caso_id", sa.Integer(), nullable=True),
        sa.Column("criado_por_id", sa.Integer(), nullable=True),
        *_ts(),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(["tomador_id"], ["tomador.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["area_id"], ["fat_area.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["etapa_id"], ["crm_etapa.id"]),
        sa.ForeignKeyConstraint(["responsavel_id"], ["usuario.id"]),
        sa.ForeignKeyConstraint(["tarefa_id"], ["fat_tarefa.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["motivo_perda_id"], ["crm_motivo_perda.id"]),
        sa.ForeignKeyConstraint(["contrato_id"], ["fat_contrato.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["caso_id"], ["fat_caso.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["criado_por_id"], ["usuario.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    for col in ("tenant_id", "tomador_id", "etapa_id", "situacao", "responsavel_id"):
        op.create_index(op.f(f"ix_crm_oportunidade_{col}"), "crm_oportunidade", [col], unique=False)

    op.create_table(
        "crm_atividade",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("tomador_id", sa.Integer(), nullable=False),
        sa.Column("oportunidade_id", sa.Integer(), nullable=True),
        sa.Column("tipo", sa.String(length=10), nullable=False),
        sa.Column("assunto", sa.String(length=200), nullable=False),
        sa.Column("descricao", sa.Text(), nullable=True),
        sa.Column("data", sa.Date(), nullable=False),
        sa.Column("hora_inicio", sa.String(length=5), nullable=True),
        sa.Column("hora_fim", sa.String(length=5), nullable=True),
        sa.Column("responsavel_id", sa.Integer(), nullable=True),
        sa.Column("feita", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("feita_em", TS, nullable=True),
        sa.Column("resultado", sa.Text(), nullable=True),
        sa.Column("criado_por_id", sa.Integer(), nullable=True),
        *_ts(),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(["tomador_id"], ["tomador.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["oportunidade_id"], ["crm_oportunidade.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["responsavel_id"], ["usuario.id"]),
        sa.ForeignKeyConstraint(["criado_por_id"], ["usuario.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    for col in ("tenant_id", "tomador_id", "oportunidade_id", "data", "responsavel_id"):
        op.create_index(op.f(f"ix_crm_atividade_{col}"), "crm_atividade", [col], unique=False)

    op.create_table(
        "crm_proposta",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("oportunidade_id", sa.Integer(), nullable=False),
        sa.Column("titulo", sa.String(length=200), nullable=False),
        sa.Column("escopo", sa.Text(), nullable=False),
        sa.Column("forma_cobranca", sa.String(length=10), nullable=False),
        sa.Column("valor", sa.Numeric(14, 2), server_default="0", nullable=False),
        sa.Column("valor_hora", sa.Numeric(14, 2), nullable=True),
        sa.Column("horas_estimadas", sa.Numeric(8, 1), nullable=True),
        sa.Column("percentual_exito", sa.Numeric(5, 2), nullable=True),
        sa.Column("parcelas", sa.Integer(), nullable=True),
        sa.Column("condicoes", sa.Text(), nullable=True),
        sa.Column("validade", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=10), server_default="rascunho", nullable=False),
        sa.Column("enviada_em", TS, nullable=True),
        sa.Column("enviada_para", sa.String(length=500), nullable=True),
        sa.Column("respondida_em", sa.Date(), nullable=True),
        sa.Column("criado_por_id", sa.Integer(), nullable=True),
        *_ts(),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(["oportunidade_id"], ["crm_oportunidade.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["criado_por_id"], ["usuario.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "numero", name="uq_crm_proposta_numero"),
    )
    op.create_index(op.f("ix_crm_proposta_tenant_id"), "crm_proposta", ["tenant_id"], unique=False)
    op.create_index(op.f("ix_crm_proposta_oportunidade_id"), "crm_proposta", ["oportunidade_id"], unique=False)

    op.create_table(
        "crm_evento",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("tomador_id", sa.Integer(), nullable=False),
        sa.Column("oportunidade_id", sa.Integer(), nullable=True),
        sa.Column("quando", TS, nullable=False),
        sa.Column("tipo", sa.String(length=20), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(["tomador_id"], ["tomador.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["oportunidade_id"], ["crm_oportunidade.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuario.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    for col in ("tenant_id", "tomador_id", "oportunidade_id"):
        op.create_index(op.f(f"ix_crm_evento_{col}"), "crm_evento", [col], unique=False)

    # Perfis padrão que já existem: o Operador ganha o comercial (menos configurar o funil); o Visualizador, só ver.
    conn = op.get_bind()
    perfis = sa.table("perfil_acesso", sa.column("id", sa.Integer), sa.column("nome", sa.String),
                      sa.column("permissoes", sa.JSON))
    novas = {
        "Operador": ["crm_prospects.ver", "crm_prospects.editar", "crm_prospects.excluir", "crm_prospects.converter",
                     "crm_oportunidades.ver", "crm_oportunidades.editar", "crm_config.ver"],
        "Visualizador": ["crm_prospects.ver", "crm_oportunidades.ver", "crm_config.ver"],
    }
    for pid, nome, permissoes in conn.execute(sa.select(perfis.c.id, perfis.c.nome, perfis.c.permissoes)).all():
        if nome not in novas:
            continue
        atuais = json.loads(permissoes) if isinstance(permissoes, str) else list(permissoes or [])
        if faltam := [p for p in novas[nome] if p not in atuais]:
            conn.execute(perfis.update().where(perfis.c.id == pid).values(permissoes=sorted(atuais + faltam)))


def downgrade() -> None:
    for col in ("oportunidade_id", "tomador_id", "tenant_id"):
        op.drop_index(op.f(f"ix_crm_evento_{col}"), table_name="crm_evento")
    op.drop_table("crm_evento")
    op.drop_index(op.f("ix_crm_proposta_oportunidade_id"), table_name="crm_proposta")
    op.drop_index(op.f("ix_crm_proposta_tenant_id"), table_name="crm_proposta")
    op.drop_table("crm_proposta")
    for col in ("responsavel_id", "data", "oportunidade_id", "tomador_id", "tenant_id"):
        op.drop_index(op.f(f"ix_crm_atividade_{col}"), table_name="crm_atividade")
    op.drop_table("crm_atividade")
    for col in ("responsavel_id", "situacao", "etapa_id", "tomador_id", "tenant_id"):
        op.drop_index(op.f(f"ix_crm_oportunidade_{col}"), table_name="crm_oportunidade")
    op.drop_table("crm_oportunidade")
    op.drop_index(op.f("ix_crm_motivo_perda_tenant_id"), table_name="crm_motivo_perda")
    op.drop_table("crm_motivo_perda")
    op.drop_index(op.f("ix_crm_etapa_tenant_id"), table_name="crm_etapa")
    op.drop_table("crm_etapa")
    with op.batch_alter_table("tomador", schema=None) as b:
        b.drop_constraint(b.f("fk_tomador_convertido_por_id_usuario"), type_="foreignkey")
        b.drop_constraint(b.f("fk_tomador_prospect_responsavel_id_usuario"), type_="foreignkey")
        b.drop_index(b.f("ix_tomador_eh_prospect"))
        for col in ("convertido_por_id", "convertido_em", "prospect_desde", "prospect_segmento", "prospect_responsavel_id",
                    "prospect_origem", "eh_prospect"):
            b.drop_column(col)
