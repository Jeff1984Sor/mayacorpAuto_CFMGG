"""RH · ponto, desempenho e recrutamento

Revision ID: d7a1c0e0a004
Revises: d7a1c0e0a003
"""

from collections.abc import Sequence

import sqlalchemy as sa

import app.core.db
from alembic import op

revision: str = "d7a1c0e0a004"
down_revision: str | Sequence[str] | None = "d7a1c0e0a003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('rhd_competencia',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('nome', sa.String(length=100), nullable=False),
    sa.Column('descricao', sa.String(length=255), nullable=True),
    sa.Column('ativo', sa.Boolean(), nullable=False),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rhd_competencia_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rhd_competencia'))
    )
    op.create_index(op.f('ix_rhd_competencia_tenant_id'), 'rhd_competencia', ['tenant_id'], unique=False)
    op.create_table('rhp_escala',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('nome', sa.String(length=80), nullable=False),
    sa.Column('entrada', sa.Time(), nullable=False),
    sa.Column('saida', sa.Time(), nullable=False),
    sa.Column('intervalo_minutos', sa.Integer(), nullable=False),
    sa.Column('dias_semana', sa.String(length=20), nullable=False),
    sa.Column('tolerancia_minutos', sa.Integer(), nullable=False),
    sa.Column('ativa', sa.Boolean(), nullable=False),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rhp_escala_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rhp_escala'))
    )
    op.create_index(op.f('ix_rhp_escala_tenant_id'), 'rhp_escala', ['tenant_id'], unique=False)
    op.create_table('rhr_candidato',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('nome', sa.String(length=160), nullable=False),
    sa.Column('email', sa.String(length=200), nullable=False),
    sa.Column('telefone', sa.String(length=40), nullable=True),
    sa.Column('cidade', sa.String(length=100), nullable=True),
    sa.Column('linkedin', sa.String(length=300), nullable=True),
    sa.Column('oab', sa.String(length=30), nullable=True),
    sa.Column('curriculo_path', sa.String(length=500), nullable=True),
    sa.Column('curriculo_nome', sa.String(length=200), nullable=True),
    sa.Column('origem', sa.String(length=10), nullable=False),
    sa.Column('consentimento_lgpd', sa.Boolean(), nullable=False),
    sa.Column('observacoes', sa.Text(), nullable=True),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rhr_candidato_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rhr_candidato')),
    sa.UniqueConstraint('tenant_id', 'email', name='uq_rhr_candidato_email')
    )
    op.create_index(op.f('ix_rhr_candidato_email'), 'rhr_candidato', ['email'], unique=False)
    op.create_index(op.f('ix_rhr_candidato_tenant_id'), 'rhr_candidato', ['tenant_id'], unique=False)
    op.create_table('rhd_ciclo',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('nome', sa.String(length=60), nullable=False),
    sa.Column('inicio', sa.Date(), nullable=False),
    sa.Column('fim', sa.Date(), nullable=False),
    sa.Column('prazo_auto', sa.Date(), nullable=False),
    sa.Column('prazo_gestor', sa.Date(), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('competencia_ids', sa.JSON(), nullable=False),
    sa.Column('incluir_metas', sa.Boolean(), nullable=False),
    sa.Column('criado_por_id', sa.Integer(), nullable=True),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['criado_por_id'], ['usuario.id'], name=op.f('fk_rhd_ciclo_criado_por_id_usuario')),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rhd_ciclo_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rhd_ciclo'))
    )
    op.create_index(op.f('ix_rhd_ciclo_status'), 'rhd_ciclo', ['status'], unique=False)
    op.create_index(op.f('ix_rhd_ciclo_tenant_id'), 'rhd_ciclo', ['tenant_id'], unique=False)
    op.create_table('rhd_feedback',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('de_id', sa.Integer(), nullable=False),
    sa.Column('para_id', sa.Integer(), nullable=False),
    sa.Column('data', sa.Date(), nullable=False),
    sa.Column('tipo', sa.String(length=12), nullable=False),
    sa.Column('texto', sa.Text(), nullable=False),
    sa.Column('visivel', sa.Boolean(), nullable=False),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['de_id'], ['usuario.id'], name=op.f('fk_rhd_feedback_de_id_usuario'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['para_id'], ['usuario.id'], name=op.f('fk_rhd_feedback_para_id_usuario'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rhd_feedback_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rhd_feedback'))
    )
    op.create_index(op.f('ix_rhd_feedback_de_id'), 'rhd_feedback', ['de_id'], unique=False)
    op.create_index(op.f('ix_rhd_feedback_para_id'), 'rhd_feedback', ['para_id'], unique=False)
    op.create_index(op.f('ix_rhd_feedback_tenant_id'), 'rhd_feedback', ['tenant_id'], unique=False)
    op.create_table('rhp_ajuste',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('data', sa.Date(), nullable=False),
    sa.Column('registros', sa.JSON(), nullable=False),
    sa.Column('justificativa', sa.Text(), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('decidido_por_id', sa.Integer(), nullable=True),
    sa.Column('decidido_em', app.core.db.UtcDateTime(timezone=True), nullable=True),
    sa.Column('motivo_decisao', sa.String(length=255), nullable=True),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['decidido_por_id'], ['usuario.id'], name=op.f('fk_rhp_ajuste_decidido_por_id_usuario')),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rhp_ajuste_tenant_id_tenant')),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_rhp_ajuste_usuario_id_usuario'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rhp_ajuste'))
    )
    op.create_index(op.f('ix_rhp_ajuste_status'), 'rhp_ajuste', ['status'], unique=False)
    op.create_index(op.f('ix_rhp_ajuste_tenant_id'), 'rhp_ajuste', ['tenant_id'], unique=False)
    op.create_index(op.f('ix_rhp_ajuste_usuario_id'), 'rhp_ajuste', ['usuario_id'], unique=False)
    op.create_table('rhp_batida',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('data', sa.Date(), nullable=False),
    sa.Column('tipo', sa.String(length=16), nullable=False),
    sa.Column('hora', sa.Time(), nullable=False),
    sa.Column('origem', sa.String(length=8), nullable=False),
    sa.Column('ip', sa.String(length=45), nullable=True),
    sa.Column('observacao', sa.String(length=200), nullable=True),
    sa.Column('criado_por_id', sa.Integer(), nullable=True),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['criado_por_id'], ['usuario.id'], name=op.f('fk_rhp_batida_criado_por_id_usuario')),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rhp_batida_tenant_id_tenant')),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_rhp_batida_usuario_id_usuario'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rhp_batida')),
    sa.UniqueConstraint('usuario_id', 'data', 'tipo', name='uq_rhp_batida_dia_tipo')
    )
    op.create_index(op.f('ix_rhp_batida_data'), 'rhp_batida', ['data'], unique=False)
    op.create_index(op.f('ix_rhp_batida_tenant_id'), 'rhp_batida', ['tenant_id'], unique=False)
    op.create_index(op.f('ix_rhp_batida_usuario_id'), 'rhp_batida', ['usuario_id'], unique=False)
    op.create_table('rhp_escala_usuario',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('escala_id', sa.Integer(), nullable=False),
    sa.Column('vigente_desde', sa.Date(), nullable=False),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['escala_id'], ['rhp_escala.id'], name=op.f('fk_rhp_escala_usuario_escala_id_rhp_escala')),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rhp_escala_usuario_tenant_id_tenant')),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_rhp_escala_usuario_usuario_id_usuario'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rhp_escala_usuario')),
    sa.UniqueConstraint('usuario_id', 'vigente_desde', name='uq_rhp_escala_usuario_desde')
    )
    op.create_index(op.f('ix_rhp_escala_usuario_escala_id'), 'rhp_escala_usuario', ['escala_id'], unique=False)
    op.create_index(op.f('ix_rhp_escala_usuario_tenant_id'), 'rhp_escala_usuario', ['tenant_id'], unique=False)
    op.create_index(op.f('ix_rhp_escala_usuario_usuario_id'), 'rhp_escala_usuario', ['usuario_id'], unique=False)
    op.create_table('rhp_fechamento',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('competencia', sa.String(length=7), nullable=False),
    sa.Column('previsto_min', sa.Integer(), nullable=False),
    sa.Column('trabalhado_min', sa.Integer(), nullable=False),
    sa.Column('saldo_min', sa.Integer(), nullable=False),
    sa.Column('extras_min', sa.Integer(), nullable=False),
    sa.Column('atrasos_min', sa.Integer(), nullable=False),
    sa.Column('faltas', sa.Integer(), nullable=False),
    sa.Column('fechado_por_id', sa.Integer(), nullable=True),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['fechado_por_id'], ['usuario.id'], name=op.f('fk_rhp_fechamento_fechado_por_id_usuario')),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rhp_fechamento_tenant_id_tenant')),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_rhp_fechamento_usuario_id_usuario'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rhp_fechamento')),
    sa.UniqueConstraint('usuario_id', 'competencia', name='uq_rhp_fechamento_usuario_comp')
    )
    op.create_index(op.f('ix_rhp_fechamento_competencia'), 'rhp_fechamento', ['competencia'], unique=False)
    op.create_index(op.f('ix_rhp_fechamento_tenant_id'), 'rhp_fechamento', ['tenant_id'], unique=False)
    op.create_index(op.f('ix_rhp_fechamento_usuario_id'), 'rhp_fechamento', ['usuario_id'], unique=False)
    op.create_table('rhr_vaga',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('titulo', sa.String(length=160), nullable=False),
    sa.Column('cargo_id', sa.Integer(), nullable=True),
    sa.Column('departamento', sa.String(length=120), nullable=True),
    sa.Column('descricao', sa.Text(), nullable=False),
    sa.Column('requisitos', sa.Text(), nullable=True),
    sa.Column('tipo_contrato', sa.String(length=12), nullable=False),
    sa.Column('modalidade', sa.String(length=12), nullable=False),
    sa.Column('cidade', sa.String(length=100), nullable=True),
    sa.Column('salario_min', sa.Numeric(precision=12, scale=2), nullable=True),
    sa.Column('salario_max', sa.Numeric(precision=12, scale=2), nullable=True),
    sa.Column('exibir_salario', sa.Boolean(), nullable=False),
    sa.Column('quantidade', sa.Integer(), nullable=False),
    sa.Column('gestor_id', sa.Integer(), nullable=True),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('publica', sa.Boolean(), nullable=False),
    sa.Column('aberta_em', sa.Date(), nullable=True),
    sa.Column('encerrada_em', sa.Date(), nullable=True),
    sa.Column('criado_por_id', sa.Integer(), nullable=True),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['cargo_id'], ['cargo.id'], name=op.f('fk_rhr_vaga_cargo_id_cargo'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['criado_por_id'], ['usuario.id'], name=op.f('fk_rhr_vaga_criado_por_id_usuario')),
    sa.ForeignKeyConstraint(['gestor_id'], ['usuario.id'], name=op.f('fk_rhr_vaga_gestor_id_usuario'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rhr_vaga_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rhr_vaga'))
    )
    op.create_index(op.f('ix_rhr_vaga_status'), 'rhr_vaga', ['status'], unique=False)
    op.create_index(op.f('ix_rhr_vaga_tenant_id'), 'rhr_vaga', ['tenant_id'], unique=False)
    op.create_table('rhd_avaliacao',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('ciclo_id', sa.Integer(), nullable=False),
    sa.Column('avaliado_id', sa.Integer(), nullable=False),
    sa.Column('avaliador_id', sa.Integer(), nullable=True),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('nota_final', sa.Numeric(precision=3, scale=2), nullable=True),
    sa.Column('comentario_avaliado', sa.Text(), nullable=True),
    sa.Column('comentario_gestor', sa.Text(), nullable=True),
    sa.Column('pontos_fortes', sa.Text(), nullable=True),
    sa.Column('pontos_melhoria', sa.Text(), nullable=True),
    sa.Column('plano_desenvolvimento', sa.Text(), nullable=True),
    sa.Column('autoavaliada_em', app.core.db.UtcDateTime(timezone=True), nullable=True),
    sa.Column('concluida_em', app.core.db.UtcDateTime(timezone=True), nullable=True),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['avaliado_id'], ['usuario.id'], name=op.f('fk_rhd_avaliacao_avaliado_id_usuario'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['avaliador_id'], ['usuario.id'], name=op.f('fk_rhd_avaliacao_avaliador_id_usuario'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['ciclo_id'], ['rhd_ciclo.id'], name=op.f('fk_rhd_avaliacao_ciclo_id_rhd_ciclo'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rhd_avaliacao_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rhd_avaliacao')),
    sa.UniqueConstraint('ciclo_id', 'avaliado_id', name='uq_rhd_avaliacao_ciclo_avaliado')
    )
    op.create_index(op.f('ix_rhd_avaliacao_avaliado_id'), 'rhd_avaliacao', ['avaliado_id'], unique=False)
    op.create_index(op.f('ix_rhd_avaliacao_avaliador_id'), 'rhd_avaliacao', ['avaliador_id'], unique=False)
    op.create_index(op.f('ix_rhd_avaliacao_ciclo_id'), 'rhd_avaliacao', ['ciclo_id'], unique=False)
    op.create_index(op.f('ix_rhd_avaliacao_tenant_id'), 'rhd_avaliacao', ['tenant_id'], unique=False)
    op.create_table('rhd_meta',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('ciclo_id', sa.Integer(), nullable=True),
    sa.Column('titulo', sa.String(length=160), nullable=False),
    sa.Column('descricao', sa.Text(), nullable=True),
    sa.Column('prazo', sa.Date(), nullable=True),
    sa.Column('peso', sa.Integer(), nullable=False),
    sa.Column('progresso', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('avaliacao_gestor', sa.Text(), nullable=True),
    sa.Column('criado_por_id', sa.Integer(), nullable=True),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['ciclo_id'], ['rhd_ciclo.id'], name=op.f('fk_rhd_meta_ciclo_id_rhd_ciclo'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['criado_por_id'], ['usuario.id'], name=op.f('fk_rhd_meta_criado_por_id_usuario')),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rhd_meta_tenant_id_tenant')),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_rhd_meta_usuario_id_usuario'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rhd_meta'))
    )
    op.create_index(op.f('ix_rhd_meta_tenant_id'), 'rhd_meta', ['tenant_id'], unique=False)
    op.create_index(op.f('ix_rhd_meta_usuario_id'), 'rhd_meta', ['usuario_id'], unique=False)
    op.create_table('rhr_etapa',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('vaga_id', sa.Integer(), nullable=False),
    sa.Column('ordem', sa.Integer(), nullable=False),
    sa.Column('nome', sa.String(length=60), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rhr_etapa_tenant_id_tenant')),
    sa.ForeignKeyConstraint(['vaga_id'], ['rhr_vaga.id'], name=op.f('fk_rhr_etapa_vaga_id_rhr_vaga'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rhr_etapa'))
    )
    op.create_index(op.f('ix_rhr_etapa_tenant_id'), 'rhr_etapa', ['tenant_id'], unique=False)
    op.create_index(op.f('ix_rhr_etapa_vaga_id'), 'rhr_etapa', ['vaga_id'], unique=False)
    op.create_table('rhd_nota',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('avaliacao_id', sa.Integer(), nullable=False),
    sa.Column('competencia_id', sa.Integer(), nullable=False),
    sa.Column('nota_auto', sa.Integer(), nullable=True),
    sa.Column('nota_gestor', sa.Integer(), nullable=True),
    sa.Column('comentario_auto', sa.String(length=300), nullable=True),
    sa.Column('comentario_gestor', sa.String(length=300), nullable=True),
    sa.ForeignKeyConstraint(['avaliacao_id'], ['rhd_avaliacao.id'], name=op.f('fk_rhd_nota_avaliacao_id_rhd_avaliacao'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['competencia_id'], ['rhd_competencia.id'], name=op.f('fk_rhd_nota_competencia_id_rhd_competencia')),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rhd_nota_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rhd_nota')),
    sa.UniqueConstraint('avaliacao_id', 'competencia_id', name='uq_rhd_nota_avaliacao_competencia')
    )
    op.create_index(op.f('ix_rhd_nota_avaliacao_id'), 'rhd_nota', ['avaliacao_id'], unique=False)
    op.create_index(op.f('ix_rhd_nota_tenant_id'), 'rhd_nota', ['tenant_id'], unique=False)
    op.create_table('rhr_candidatura',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('vaga_id', sa.Integer(), nullable=False),
    sa.Column('candidato_id', sa.Integer(), nullable=False),
    sa.Column('etapa_id', sa.Integer(), nullable=True),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('avaliacao_interna', sa.Integer(), nullable=True),
    sa.Column('observacoes', sa.Text(), nullable=True),
    sa.Column('responsavel_id', sa.Integer(), nullable=True),
    sa.Column('contratado_em', sa.Date(), nullable=True),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['candidato_id'], ['rhr_candidato.id'], name=op.f('fk_rhr_candidatura_candidato_id_rhr_candidato'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['etapa_id'], ['rhr_etapa.id'], name=op.f('fk_rhr_candidatura_etapa_id_rhr_etapa'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['responsavel_id'], ['usuario.id'], name=op.f('fk_rhr_candidatura_responsavel_id_usuario'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rhr_candidatura_tenant_id_tenant')),
    sa.ForeignKeyConstraint(['vaga_id'], ['rhr_vaga.id'], name=op.f('fk_rhr_candidatura_vaga_id_rhr_vaga'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rhr_candidatura')),
    sa.UniqueConstraint('vaga_id', 'candidato_id', name='uq_rhr_candidatura_vaga_candidato')
    )
    op.create_index(op.f('ix_rhr_candidatura_candidato_id'), 'rhr_candidatura', ['candidato_id'], unique=False)
    op.create_index(op.f('ix_rhr_candidatura_tenant_id'), 'rhr_candidatura', ['tenant_id'], unique=False)
    op.create_index(op.f('ix_rhr_candidatura_vaga_id'), 'rhr_candidatura', ['vaga_id'], unique=False)
    op.create_table('rhr_entrevista',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('candidatura_id', sa.Integer(), nullable=False),
    sa.Column('data_hora', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('entrevistador_id', sa.Integer(), nullable=True),
    sa.Column('tipo', sa.String(length=8), nullable=False),
    sa.Column('local_ou_link', sa.String(length=200), nullable=True),
    sa.Column('feedback', sa.Text(), nullable=True),
    sa.Column('nota', sa.Integer(), nullable=True),
    sa.Column('realizada', sa.Boolean(), nullable=False),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['candidatura_id'], ['rhr_candidatura.id'], name=op.f('fk_rhr_entrevista_candidatura_id_rhr_candidatura'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['entrevistador_id'], ['usuario.id'], name=op.f('fk_rhr_entrevista_entrevistador_id_usuario'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rhr_entrevista_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rhr_entrevista'))
    )
    op.create_index(op.f('ix_rhr_entrevista_candidatura_id'), 'rhr_entrevista', ['candidatura_id'], unique=False)
    op.create_index(op.f('ix_rhr_entrevista_data_hora'), 'rhr_entrevista', ['data_hora'], unique=False)
    op.create_index(op.f('ix_rhr_entrevista_tenant_id'), 'rhr_entrevista', ['tenant_id'], unique=False)
    op.create_table('rhr_historico',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('candidatura_id', sa.Integer(), nullable=False),
    sa.Column('quem_id', sa.Integer(), nullable=True),
    sa.Column('de_etapa', sa.String(length=60), nullable=True),
    sa.Column('para_etapa', sa.String(length=60), nullable=True),
    sa.Column('comentario', sa.String(length=255), nullable=True),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['candidatura_id'], ['rhr_candidatura.id'], name=op.f('fk_rhr_historico_candidatura_id_rhr_candidatura'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['quem_id'], ['usuario.id'], name=op.f('fk_rhr_historico_quem_id_usuario'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_rhr_historico_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rhr_historico'))
    )
    op.create_index(op.f('ix_rhr_historico_candidatura_id'), 'rhr_historico', ['candidatura_id'], unique=False)
    op.create_index(op.f('ix_rhr_historico_tenant_id'), 'rhr_historico', ['tenant_id'], unique=False)
    # ### end Alembic commands ###


def downgrade() -> None:
    op.drop_index(op.f('ix_rhr_historico_tenant_id'), table_name='rhr_historico')
    op.drop_index(op.f('ix_rhr_historico_candidatura_id'), table_name='rhr_historico')
    op.drop_table('rhr_historico')
    op.drop_index(op.f('ix_rhr_entrevista_tenant_id'), table_name='rhr_entrevista')
    op.drop_index(op.f('ix_rhr_entrevista_data_hora'), table_name='rhr_entrevista')
    op.drop_index(op.f('ix_rhr_entrevista_candidatura_id'), table_name='rhr_entrevista')
    op.drop_table('rhr_entrevista')
    op.drop_index(op.f('ix_rhr_candidatura_vaga_id'), table_name='rhr_candidatura')
    op.drop_index(op.f('ix_rhr_candidatura_tenant_id'), table_name='rhr_candidatura')
    op.drop_index(op.f('ix_rhr_candidatura_candidato_id'), table_name='rhr_candidatura')
    op.drop_table('rhr_candidatura')
    op.drop_index(op.f('ix_rhd_nota_tenant_id'), table_name='rhd_nota')
    op.drop_index(op.f('ix_rhd_nota_avaliacao_id'), table_name='rhd_nota')
    op.drop_table('rhd_nota')
    op.drop_index(op.f('ix_rhr_etapa_vaga_id'), table_name='rhr_etapa')
    op.drop_index(op.f('ix_rhr_etapa_tenant_id'), table_name='rhr_etapa')
    op.drop_table('rhr_etapa')
    op.drop_index(op.f('ix_rhd_meta_usuario_id'), table_name='rhd_meta')
    op.drop_index(op.f('ix_rhd_meta_tenant_id'), table_name='rhd_meta')
    op.drop_table('rhd_meta')
    op.drop_index(op.f('ix_rhd_avaliacao_tenant_id'), table_name='rhd_avaliacao')
    op.drop_index(op.f('ix_rhd_avaliacao_ciclo_id'), table_name='rhd_avaliacao')
    op.drop_index(op.f('ix_rhd_avaliacao_avaliador_id'), table_name='rhd_avaliacao')
    op.drop_index(op.f('ix_rhd_avaliacao_avaliado_id'), table_name='rhd_avaliacao')
    op.drop_table('rhd_avaliacao')
    op.drop_index(op.f('ix_rhr_vaga_tenant_id'), table_name='rhr_vaga')
    op.drop_index(op.f('ix_rhr_vaga_status'), table_name='rhr_vaga')
    op.drop_table('rhr_vaga')
    op.drop_index(op.f('ix_rhp_fechamento_usuario_id'), table_name='rhp_fechamento')
    op.drop_index(op.f('ix_rhp_fechamento_tenant_id'), table_name='rhp_fechamento')
    op.drop_index(op.f('ix_rhp_fechamento_competencia'), table_name='rhp_fechamento')
    op.drop_table('rhp_fechamento')
    op.drop_index(op.f('ix_rhp_escala_usuario_usuario_id'), table_name='rhp_escala_usuario')
    op.drop_index(op.f('ix_rhp_escala_usuario_tenant_id'), table_name='rhp_escala_usuario')
    op.drop_index(op.f('ix_rhp_escala_usuario_escala_id'), table_name='rhp_escala_usuario')
    op.drop_table('rhp_escala_usuario')
    op.drop_index(op.f('ix_rhp_batida_usuario_id'), table_name='rhp_batida')
    op.drop_index(op.f('ix_rhp_batida_tenant_id'), table_name='rhp_batida')
    op.drop_index(op.f('ix_rhp_batida_data'), table_name='rhp_batida')
    op.drop_table('rhp_batida')
    op.drop_index(op.f('ix_rhp_ajuste_usuario_id'), table_name='rhp_ajuste')
    op.drop_index(op.f('ix_rhp_ajuste_tenant_id'), table_name='rhp_ajuste')
    op.drop_index(op.f('ix_rhp_ajuste_status'), table_name='rhp_ajuste')
    op.drop_table('rhp_ajuste')
    op.drop_index(op.f('ix_rhd_feedback_tenant_id'), table_name='rhd_feedback')
    op.drop_index(op.f('ix_rhd_feedback_para_id'), table_name='rhd_feedback')
    op.drop_index(op.f('ix_rhd_feedback_de_id'), table_name='rhd_feedback')
    op.drop_table('rhd_feedback')
    op.drop_index(op.f('ix_rhd_ciclo_tenant_id'), table_name='rhd_ciclo')
    op.drop_index(op.f('ix_rhd_ciclo_status'), table_name='rhd_ciclo')
    op.drop_table('rhd_ciclo')
    op.drop_index(op.f('ix_rhr_candidato_tenant_id'), table_name='rhr_candidato')
    op.drop_index(op.f('ix_rhr_candidato_email'), table_name='rhr_candidato')
    op.drop_table('rhr_candidato')
    op.drop_index(op.f('ix_rhp_escala_tenant_id'), table_name='rhp_escala')
    op.drop_table('rhp_escala')
    op.drop_index(op.f('ix_rhd_competencia_tenant_id'), table_name='rhd_competencia')
    op.drop_table('rhd_competencia')
    # ### end Alembic commands ###
