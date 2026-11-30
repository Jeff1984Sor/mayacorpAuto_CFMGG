"""RH · colaboradores: ficha 1:1 do usuário, contatos de emergência, pastas e documentos, itens de pagamento,
modelos de e-mail e de recibo, recibos, histórico de e-mails, configuração do RH e trava dos avisos de comemoração.

Revision ID: d7a1c0e0a001
Revises: c4e6a8b0d2f5
"""

from collections.abc import Sequence

import sqlalchemy as sa

import app.core.db
from alembic import op

revision: str = "d7a1c0e0a001"
down_revision: str | Sequence[str] | None = "c4e6a8b0d2f5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('rh_modelo_email',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('nome', sa.String(length=120), nullable=False),
    sa.Column('assunto', sa.String(length=255), nullable=False),
    sa.Column('corpo', sa.Text(), nullable=False),
    sa.Column('anexar_recibo', sa.Boolean(), nullable=False),
    sa.Column('ativo', sa.Boolean(), nullable=False),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rh_modelo_email_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rh_modelo_email'))
    )
    with op.batch_alter_table('rh_modelo_email', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_rh_modelo_email_tenant_id'), ['tenant_id'], unique=False)

    op.create_table('rh_modelo_recibo',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('nome', sa.String(length=120), nullable=False),
    sa.Column('titulo', sa.String(length=200), nullable=False),
    sa.Column('corpo', sa.Text(), nullable=False),
    sa.Column('incluir_tabela', sa.Boolean(), nullable=False),
    sa.Column('padrao', sa.Boolean(), nullable=False),
    sa.Column('ativo', sa.Boolean(), nullable=False),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rh_modelo_recibo_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rh_modelo_recibo'))
    )
    with op.batch_alter_table('rh_modelo_recibo', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_rh_modelo_recibo_tenant_id'), ['tenant_id'], unique=False)

    op.create_table('rh_config',
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('email_ativo', sa.Boolean(), nullable=False),
    sa.Column('email_dia', sa.Integer(), nullable=False),
    sa.Column('email_hora', sa.Integer(), nullable=False),
    sa.Column('email_modelo_id', sa.Integer(), nullable=True),
    sa.Column('email_copia', sa.JSON(), nullable=False),
    sa.Column('email_ultima_competencia', sa.Date(), nullable=True),
    sa.Column('aviso_aniversario', sa.Boolean(), nullable=False),
    sa.Column('aviso_tempo_casa', sa.Boolean(), nullable=False),
    sa.Column('aviso_mensagem', sa.Text(), nullable=True),
    sa.Column('departamentos', sa.JSON(), nullable=False),
    sa.Column('cidade_documentos', sa.String(length=80), nullable=True),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['email_modelo_id'], ['rh_modelo_email.id'], name=op.f('fk_rh_config_email_modelo_id_rh_modelo_email'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rh_config_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('tenant_id', name=op.f('pk_rh_config'))
    )
    op.create_table('rh_aviso_comemoracao',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('tipo', sa.String(length=12), nullable=False),
    sa.Column('data', sa.Date(), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rh_aviso_comemoracao_tenant_id_tenant')),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_rh_aviso_comemoracao_usuario_id_usuario'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rh_aviso_comemoracao')),
    sa.UniqueConstraint('usuario_id', 'tipo', 'data', name='uq_rh_aviso_comemoracao')
    )
    with op.batch_alter_table('rh_aviso_comemoracao', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_rh_aviso_comemoracao_tenant_id'), ['tenant_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_rh_aviso_comemoracao_usuario_id'), ['usuario_id'], unique=False)

    op.create_table('rh_contato_emergencia',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('nome', sa.String(length=150), nullable=False),
    sa.Column('parentesco', sa.String(length=60), nullable=True),
    sa.Column('telefone', sa.String(length=40), nullable=True),
    sa.Column('ordem', sa.Integer(), nullable=False),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rh_contato_emergencia_tenant_id_tenant')),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_rh_contato_emergencia_usuario_id_usuario'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rh_contato_emergencia'))
    )
    with op.batch_alter_table('rh_contato_emergencia', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_rh_contato_emergencia_tenant_id'), ['tenant_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_rh_contato_emergencia_usuario_id'), ['usuario_id'], unique=False)

    op.create_table('rh_email_enviado',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('modelo_id', sa.Integer(), nullable=True),
    sa.Column('destinatario', sa.String(length=255), nullable=False),
    sa.Column('copia', sa.JSON(), nullable=False),
    sa.Column('assunto', sa.String(length=255), nullable=False),
    sa.Column('corpo', sa.Text(), nullable=False),
    sa.Column('competencia', sa.Date(), nullable=True),
    sa.Column('sucesso', sa.Boolean(), nullable=False),
    sa.Column('erro', sa.Text(), nullable=True),
    sa.Column('automatico', sa.Boolean(), nullable=False),
    sa.Column('enviado_por_id', sa.Integer(), nullable=True),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['enviado_por_id'], ['usuario.id'], name=op.f('fk_rh_email_enviado_enviado_por_id_usuario'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['modelo_id'], ['rh_modelo_email.id'], name=op.f('fk_rh_email_enviado_modelo_id_rh_modelo_email'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rh_email_enviado_tenant_id_tenant')),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_rh_email_enviado_usuario_id_usuario'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rh_email_enviado'))
    )
    with op.batch_alter_table('rh_email_enviado', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_rh_email_enviado_tenant_id'), ['tenant_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_rh_email_enviado_usuario_id'), ['usuario_id'], unique=False)

    op.create_table('rh_ficha',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('sexo', sa.String(length=1), nullable=True),
    sa.Column('nacionalidade', sa.String(length=60), nullable=True),
    sa.Column('profissao', sa.String(length=120), nullable=True),
    sa.Column('rg', sa.String(length=20), nullable=True),
    sa.Column('rg_orgao', sa.String(length=20), nullable=True),
    sa.Column('data_nascimento', sa.Date(), nullable=True),
    sa.Column('estado_civil', sa.String(length=20), nullable=True),
    sa.Column('departamento', sa.String(length=120), nullable=True),
    sa.Column('tipo_contrato', sa.String(length=20), nullable=True),
    sa.Column('data_demissao', sa.Date(), nullable=True),
    sa.Column('salario', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('jornada', sa.String(length=80), nullable=True),
    sa.Column('gestor_id', sa.Integer(), nullable=True),
    sa.Column('pix', sa.String(length=140), nullable=True),
    sa.Column('banco', sa.String(length=140), nullable=True),
    sa.Column('agencia', sa.String(length=20), nullable=True),
    sa.Column('conta', sa.String(length=30), nullable=True),
    sa.Column('alergias', sa.Text(), nullable=True),
    sa.Column('reside_sozinho', sa.String(length=3), nullable=True),
    sa.Column('observacao', sa.Text(), nullable=True),
    sa.Column('nome_documentos', sa.String(length=200), nullable=True),
    sa.Column('cargo_documentos', sa.String(length=160), nullable=True),
    sa.Column('endereco_documentos', sa.String(length=300), nullable=True),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['gestor_id'], ['usuario.id'], name=op.f('fk_rh_ficha_gestor_id_usuario'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rh_ficha_tenant_id_tenant')),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_rh_ficha_usuario_id_usuario'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rh_ficha')),
    sa.UniqueConstraint('usuario_id', name=op.f('uq_rh_ficha_usuario_id'))
    )
    with op.batch_alter_table('rh_ficha', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_rh_ficha_departamento'), ['departamento'], unique=False)
        batch_op.create_index(batch_op.f('ix_rh_ficha_gestor_id'), ['gestor_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_rh_ficha_tenant_id'), ['tenant_id'], unique=False)

    op.create_table('rh_item_pagamento',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('descricao', sa.String(length=200), nullable=False),
    sa.Column('valor', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('data_vencimento', sa.Date(), nullable=False),
    sa.Column('recorrencia', sa.String(length=12), nullable=False),
    sa.Column('indeterminada', sa.Boolean(), nullable=False),
    sa.Column('repeticoes', sa.Integer(), nullable=False),
    sa.Column('rateio', sa.JSON(), nullable=False),
    sa.Column('grupo_recorrencia', sa.String(length=32), nullable=False),
    sa.Column('ativo', sa.Boolean(), nullable=False),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rh_item_pagamento_tenant_id_tenant')),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_rh_item_pagamento_usuario_id_usuario'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rh_item_pagamento'))
    )
    with op.batch_alter_table('rh_item_pagamento', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_rh_item_pagamento_grupo_recorrencia'), ['grupo_recorrencia'], unique=False)
        batch_op.create_index(batch_op.f('ix_rh_item_pagamento_tenant_id'), ['tenant_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_rh_item_pagamento_usuario_id'), ['usuario_id'], unique=False)

    op.create_table('rh_pasta',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('nome', sa.String(length=120), nullable=False),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rh_pasta_tenant_id_tenant')),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_rh_pasta_usuario_id_usuario'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rh_pasta')),
    sa.UniqueConstraint('usuario_id', 'nome', name='uq_rh_pasta_usuario_nome')
    )
    with op.batch_alter_table('rh_pasta', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_rh_pasta_tenant_id'), ['tenant_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_rh_pasta_usuario_id'), ['usuario_id'], unique=False)

    op.create_table('rh_recibo',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('competencia', sa.Date(), nullable=False),
    sa.Column('descricao', sa.String(length=200), nullable=False),
    sa.Column('valor', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('modelo_id', sa.Integer(), nullable=True),
    sa.Column('caminho', sa.String(length=500), nullable=True),
    sa.Column('assinado_caminho', sa.String(length=500), nullable=True),
    sa.Column('assinado_nome', sa.String(length=255), nullable=True),
    sa.Column('enviado', sa.Boolean(), nullable=False),
    sa.Column('data_envio', sa.Date(), nullable=True),
    sa.Column('criado_por_id', sa.Integer(), nullable=True),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['criado_por_id'], ['usuario.id'], name=op.f('fk_rh_recibo_criado_por_id_usuario'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['modelo_id'], ['rh_modelo_recibo.id'], name=op.f('fk_rh_recibo_modelo_id_rh_modelo_recibo'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rh_recibo_tenant_id_tenant')),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_rh_recibo_usuario_id_usuario'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rh_recibo')),
    sa.UniqueConstraint('usuario_id', 'competencia', name='uq_rh_recibo_usuario_competencia')
    )
    with op.batch_alter_table('rh_recibo', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_rh_recibo_competencia'), ['competencia'], unique=False)
        batch_op.create_index(batch_op.f('ix_rh_recibo_tenant_id'), ['tenant_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_rh_recibo_usuario_id'), ['usuario_id'], unique=False)

    op.create_table('rh_documento',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('pasta_id', sa.Integer(), nullable=True),
    sa.Column('tipo', sa.String(length=120), nullable=True),
    sa.Column('descricao', sa.String(length=200), nullable=True),
    sa.Column('data', sa.Date(), nullable=True),
    sa.Column('nome', sa.String(length=255), nullable=False),
    sa.Column('caminho', sa.String(length=500), nullable=False),
    sa.Column('tamanho', sa.Integer(), nullable=False),
    sa.Column('mime', sa.String(length=120), nullable=True),
    sa.Column('enviado_por_id', sa.Integer(), nullable=True),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['enviado_por_id'], ['usuario.id'], name=op.f('fk_rh_documento_enviado_por_id_usuario'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['pasta_id'], ['rh_pasta.id'], name=op.f('fk_rh_documento_pasta_id_rh_pasta'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rh_documento_tenant_id_tenant')),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_rh_documento_usuario_id_usuario'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rh_documento'))
    )
    with op.batch_alter_table('rh_documento', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_rh_documento_pasta_id'), ['pasta_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_rh_documento_tenant_id'), ['tenant_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_rh_documento_usuario_id'), ['usuario_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('rh_documento', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_rh_documento_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_rh_documento_tenant_id'))
        batch_op.drop_index(batch_op.f('ix_rh_documento_pasta_id'))

    op.drop_table('rh_documento')
    with op.batch_alter_table('rh_recibo', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_rh_recibo_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_rh_recibo_tenant_id'))
        batch_op.drop_index(batch_op.f('ix_rh_recibo_competencia'))

    op.drop_table('rh_recibo')
    with op.batch_alter_table('rh_pasta', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_rh_pasta_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_rh_pasta_tenant_id'))

    op.drop_table('rh_pasta')
    with op.batch_alter_table('rh_item_pagamento', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_rh_item_pagamento_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_rh_item_pagamento_tenant_id'))
        batch_op.drop_index(batch_op.f('ix_rh_item_pagamento_grupo_recorrencia'))

    op.drop_table('rh_item_pagamento')
    with op.batch_alter_table('rh_ficha', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_rh_ficha_tenant_id'))
        batch_op.drop_index(batch_op.f('ix_rh_ficha_gestor_id'))
        batch_op.drop_index(batch_op.f('ix_rh_ficha_departamento'))

    op.drop_table('rh_ficha')
    with op.batch_alter_table('rh_email_enviado', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_rh_email_enviado_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_rh_email_enviado_tenant_id'))

    op.drop_table('rh_email_enviado')
    with op.batch_alter_table('rh_contato_emergencia', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_rh_contato_emergencia_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_rh_contato_emergencia_tenant_id'))

    op.drop_table('rh_contato_emergencia')
    with op.batch_alter_table('rh_aviso_comemoracao', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_rh_aviso_comemoracao_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_rh_aviso_comemoracao_tenant_id'))

    op.drop_table('rh_aviso_comemoracao')
    op.drop_table('rh_config')
    with op.batch_alter_table('rh_modelo_recibo', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_rh_modelo_recibo_tenant_id'))

    op.drop_table('rh_modelo_recibo')
    with op.batch_alter_table('rh_modelo_email', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_rh_modelo_email_tenant_id'))

    op.drop_table('rh_modelo_email')
