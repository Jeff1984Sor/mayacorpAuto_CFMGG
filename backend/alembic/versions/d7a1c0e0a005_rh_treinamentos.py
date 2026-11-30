"""RH · treinamentos

Revision ID: d7a1c0e0a005
Revises: d7a1c0e0a004
"""

from collections.abc import Sequence

import sqlalchemy as sa

import app.core.db
from alembic import op

revision: str = "d7a1c0e0a005"
down_revision: str | Sequence[str] | None = "d7a1c0e0a004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('trn_config',
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('lembrete_dias', sa.Integer(), nullable=False),
    sa.Column('aviso_prazo_dias', sa.Integer(), nullable=False),
    sa.Column('avisar_matricula', sa.Boolean(), nullable=False),
    sa.Column('emails_rh', sa.JSON(), nullable=False),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_trn_config_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('tenant_id', name=op.f('pk_trn_config'))
    )
    op.create_table('trn_curso',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('titulo', sa.String(length=160), nullable=False),
    sa.Column('descricao', sa.Text(), nullable=True),
    sa.Column('categoria', sa.String(length=80), nullable=True),
    sa.Column('carga_horaria_min', sa.Integer(), nullable=False),
    sa.Column('ativo', sa.Boolean(), nullable=False),
    sa.Column('aberto_a_todos', sa.Boolean(), nullable=False),
    sa.Column('obrigatorio', sa.Boolean(), nullable=False),
    sa.Column('obrigatorio_cargos', sa.JSON(), nullable=False),
    sa.Column('prazo_dias', sa.Integer(), nullable=False),
    sa.Column('validade_meses', sa.Integer(), nullable=False),
    sa.Column('nota_minima', sa.Integer(), nullable=False),
    sa.Column('max_tentativas', sa.Integer(), nullable=False),
    sa.Column('questoes_prova', sa.Integer(), nullable=False),
    sa.Column('tempo_prova_min', sa.Integer(), nullable=False),
    sa.Column('ordem', sa.Integer(), nullable=False),
    sa.Column('criado_por_id', sa.Integer(), nullable=True),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['criado_por_id'], ['usuario.id'], name=op.f('fk_trn_curso_criado_por_id_usuario'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_trn_curso_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_trn_curso'))
    )
    with op.batch_alter_table('trn_curso', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_trn_curso_tenant_id'), ['tenant_id'], unique=False)

    op.create_table('trn_matricula',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('curso_id', sa.Integer(), nullable=False),
    sa.Column('origem', sa.String(length=12), nullable=False),
    sa.Column('status', sa.String(length=14), nullable=False),
    sa.Column('ciclo', sa.Integer(), nullable=False),
    sa.Column('matriculado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('matriculado_por_id', sa.Integer(), nullable=True),
    sa.Column('iniciada_em', app.core.db.UtcDateTime(timezone=True), nullable=True),
    sa.Column('concluida_em', app.core.db.UtcDateTime(timezone=True), nullable=True),
    sa.Column('prazo', sa.Date(), nullable=True),
    sa.Column('valido_ate', sa.Date(), nullable=True),
    sa.Column('progresso_pct', sa.Integer(), nullable=False),
    sa.Column('tentativas_extras', sa.Integer(), nullable=False),
    sa.Column('conclusao_manual', sa.String(length=300), nullable=True),
    sa.Column('avisada_em', app.core.db.UtcDateTime(timezone=True), nullable=True),
    sa.Column('lembrete_em', app.core.db.UtcDateTime(timezone=True), nullable=True),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['curso_id'], ['trn_curso.id'], name=op.f('fk_trn_matricula_curso_id_trn_curso')),
    sa.ForeignKeyConstraint(['matriculado_por_id'], ['usuario.id'], name=op.f('fk_trn_matricula_matriculado_por_id_usuario'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_trn_matricula_tenant_id_tenant')),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_trn_matricula_usuario_id_usuario'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_trn_matricula')),
    sa.UniqueConstraint('usuario_id', 'curso_id', name='uq_trn_matricula_usuario_curso')
    )
    with op.batch_alter_table('trn_matricula', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_trn_matricula_curso_id'), ['curso_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_trn_matricula_status'), ['status'], unique=False)
        batch_op.create_index(batch_op.f('ix_trn_matricula_tenant_id'), ['tenant_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_trn_matricula_usuario_id'), ['usuario_id'], unique=False)

    op.create_table('trn_modulo',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('curso_id', sa.Integer(), nullable=False),
    sa.Column('titulo', sa.String(length=160), nullable=False),
    sa.Column('descricao', sa.Text(), nullable=True),
    sa.Column('ordem', sa.Integer(), nullable=False),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['curso_id'], ['trn_curso.id'], name=op.f('fk_trn_modulo_curso_id_trn_curso'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_trn_modulo_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_trn_modulo'))
    )
    with op.batch_alter_table('trn_modulo', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_trn_modulo_curso_id'), ['curso_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_trn_modulo_tenant_id'), ['tenant_id'], unique=False)

    op.create_table('trn_aula',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('modulo_id', sa.Integer(), nullable=False),
    sa.Column('titulo', sa.String(length=160), nullable=False),
    sa.Column('resumo', sa.Text(), nullable=True),
    sa.Column('duracao_min', sa.Integer(), nullable=False),
    sa.Column('ordem', sa.Integer(), nullable=False),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['modulo_id'], ['trn_modulo.id'], name=op.f('fk_trn_aula_modulo_id_trn_modulo'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_trn_aula_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_trn_aula'))
    )
    with op.batch_alter_table('trn_aula', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_trn_aula_modulo_id'), ['modulo_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_trn_aula_tenant_id'), ['tenant_id'], unique=False)

    op.create_table('trn_certificado',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('matricula_id', sa.Integer(), nullable=False),
    sa.Column('ciclo', sa.Integer(), nullable=False),
    sa.Column('codigo', sa.String(length=12), nullable=False),
    sa.Column('emitido_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('concluido_em', sa.Date(), nullable=False),
    sa.Column('nota', sa.Numeric(precision=5, scale=1), nullable=True),
    sa.Column('pdf_path', sa.String(length=500), nullable=True),
    sa.ForeignKeyConstraint(['matricula_id'], ['trn_matricula.id'], name=op.f('fk_trn_certificado_matricula_id_trn_matricula'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_trn_certificado_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_trn_certificado')),
    sa.UniqueConstraint('codigo', name=op.f('uq_trn_certificado_codigo')),
    sa.UniqueConstraint('matricula_id', 'ciclo', name='uq_trn_certificado_matricula_ciclo')
    )
    with op.batch_alter_table('trn_certificado', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_trn_certificado_matricula_id'), ['matricula_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_trn_certificado_tenant_id'), ['tenant_id'], unique=False)

    op.create_table('trn_liberacao',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('matricula_id', sa.Integer(), nullable=False),
    sa.Column('quantidade', sa.Integer(), nullable=False),
    sa.Column('motivo', sa.String(length=300), nullable=True),
    sa.Column('liberado_por_id', sa.Integer(), nullable=True),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['liberado_por_id'], ['usuario.id'], name=op.f('fk_trn_liberacao_liberado_por_id_usuario'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['matricula_id'], ['trn_matricula.id'], name=op.f('fk_trn_liberacao_matricula_id_trn_matricula'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_trn_liberacao'))
    )
    with op.batch_alter_table('trn_liberacao', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_trn_liberacao_matricula_id'), ['matricula_id'], unique=False)

    op.create_table('trn_tentativa',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('matricula_id', sa.Integer(), nullable=False),
    sa.Column('ciclo', sa.Integer(), nullable=False),
    sa.Column('numero', sa.Integer(), nullable=False),
    sa.Column('iniciada_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('finalizada_em', app.core.db.UtcDateTime(timezone=True), nullable=True),
    sa.Column('nota', sa.Numeric(precision=5, scale=1), nullable=True),
    sa.Column('aprovado', sa.Boolean(), nullable=False),
    sa.Column('questoes', sa.JSON(), nullable=False),
    sa.Column('respostas', sa.JSON(), nullable=False),
    sa.ForeignKeyConstraint(['matricula_id'], ['trn_matricula.id'], name=op.f('fk_trn_tentativa_matricula_id_trn_matricula'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_trn_tentativa_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_trn_tentativa')),
    sa.UniqueConstraint('matricula_id', 'ciclo', 'numero', name='uq_trn_tentativa_matricula_ciclo_numero')
    )
    with op.batch_alter_table('trn_tentativa', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_trn_tentativa_matricula_id'), ['matricula_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_trn_tentativa_tenant_id'), ['tenant_id'], unique=False)

    op.create_table('trn_bloco',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('aula_id', sa.Integer(), nullable=False),
    sa.Column('tipo', sa.String(length=20), nullable=False),
    sa.Column('titulo', sa.String(length=160), nullable=True),
    sa.Column('config', sa.JSON(), nullable=False),
    sa.Column('arquivo_path', sa.String(length=500), nullable=True),
    sa.Column('arquivo_nome', sa.String(length=255), nullable=True),
    sa.Column('arquivo_mime', sa.String(length=120), nullable=True),
    sa.Column('arquivo_tamanho', sa.Integer(), nullable=True),
    sa.Column('ordem', sa.Integer(), nullable=False),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['aula_id'], ['trn_aula.id'], name=op.f('fk_trn_bloco_aula_id_trn_aula'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_trn_bloco_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_trn_bloco'))
    )
    with op.batch_alter_table('trn_bloco', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_trn_bloco_aula_id'), ['aula_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_trn_bloco_tenant_id'), ['tenant_id'], unique=False)

    op.create_table('trn_pergunta',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('aula_id', sa.Integer(), nullable=True),
    sa.Column('curso_id', sa.Integer(), nullable=True),
    sa.Column('modulo_id', sa.Integer(), nullable=True),
    sa.Column('enunciado', sa.Text(), nullable=False),
    sa.Column('tipo', sa.String(length=10), nullable=False),
    sa.Column('explicacao', sa.Text(), nullable=True),
    sa.Column('ativa', sa.Boolean(), nullable=False),
    sa.Column('ordem', sa.Integer(), nullable=False),
    sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['aula_id'], ['trn_aula.id'], name=op.f('fk_trn_pergunta_aula_id_trn_aula'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['curso_id'], ['trn_curso.id'], name=op.f('fk_trn_pergunta_curso_id_trn_curso'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['modulo_id'], ['trn_modulo.id'], name=op.f('fk_trn_pergunta_modulo_id_trn_modulo'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_trn_pergunta_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_trn_pergunta'))
    )
    with op.batch_alter_table('trn_pergunta', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_trn_pergunta_aula_id'), ['aula_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_trn_pergunta_curso_id'), ['curso_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_trn_pergunta_tenant_id'), ['tenant_id'], unique=False)

    op.create_table('trn_progresso_aula',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('matricula_id', sa.Integer(), nullable=False),
    sa.Column('aula_id', sa.Integer(), nullable=False),
    sa.Column('concluida', sa.Boolean(), nullable=False),
    sa.Column('concluida_em', app.core.db.UtcDateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['aula_id'], ['trn_aula.id'], name=op.f('fk_trn_progresso_aula_aula_id_trn_aula'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['matricula_id'], ['trn_matricula.id'], name=op.f('fk_trn_progresso_aula_matricula_id_trn_matricula'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_trn_progresso_aula')),
    sa.UniqueConstraint('matricula_id', 'aula_id', name='uq_trn_progresso_aula_matricula_aula')
    )
    with op.batch_alter_table('trn_progresso_aula', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_trn_progresso_aula_aula_id'), ['aula_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_trn_progresso_aula_matricula_id'), ['matricula_id'], unique=False)

    op.create_table('trn_aceite',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('bloco_id', sa.Integer(), nullable=True),
    sa.Column('curso_id', sa.Integer(), nullable=False),
    sa.Column('versao', sa.String(length=20), nullable=False),
    sa.Column('texto_hash', sa.String(length=64), nullable=False),
    sa.Column('nome_assinado', sa.String(length=150), nullable=False),
    sa.Column('ip', sa.String(length=64), nullable=True),
    sa.Column('aceito_em', app.core.db.UtcDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['bloco_id'], ['trn_bloco.id'], name=op.f('fk_trn_aceite_bloco_id_trn_bloco'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['curso_id'], ['trn_curso.id'], name=op.f('fk_trn_aceite_curso_id_trn_curso'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_trn_aceite_tenant_id_tenant')),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_trn_aceite_usuario_id_usuario'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_trn_aceite')),
    sa.UniqueConstraint('usuario_id', 'bloco_id', 'versao', name='uq_trn_aceite_usuario_bloco_versao')
    )
    with op.batch_alter_table('trn_aceite', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_trn_aceite_curso_id'), ['curso_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_trn_aceite_tenant_id'), ['tenant_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_trn_aceite_usuario_id'), ['usuario_id'], unique=False)

    op.create_table('trn_alternativa',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('pergunta_id', sa.Integer(), nullable=False),
    sa.Column('texto', sa.String(length=400), nullable=False),
    sa.Column('correta', sa.Boolean(), nullable=False),
    sa.Column('ordem', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['pergunta_id'], ['trn_pergunta.id'], name=op.f('fk_trn_alternativa_pergunta_id_trn_pergunta'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id'], name=op.f('fk_trn_alternativa_tenant_id_tenant')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_trn_alternativa'))
    )
    with op.batch_alter_table('trn_alternativa', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_trn_alternativa_pergunta_id'), ['pergunta_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_trn_alternativa_tenant_id'), ['tenant_id'], unique=False)

    op.create_table('trn_progresso_bloco',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('matricula_id', sa.Integer(), nullable=False),
    sa.Column('bloco_id', sa.Integer(), nullable=False),
    sa.Column('resultado', sa.JSON(), nullable=False),
    sa.Column('cumprido', sa.Boolean(), nullable=False),
    sa.Column('cumprido_em', app.core.db.UtcDateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['bloco_id'], ['trn_bloco.id'], name=op.f('fk_trn_progresso_bloco_bloco_id_trn_bloco'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['matricula_id'], ['trn_matricula.id'], name=op.f('fk_trn_progresso_bloco_matricula_id_trn_matricula'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_trn_progresso_bloco')),
    sa.UniqueConstraint('matricula_id', 'bloco_id', name='uq_trn_progresso_bloco_matricula_bloco')
    )
    with op.batch_alter_table('trn_progresso_bloco', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_trn_progresso_bloco_bloco_id'), ['bloco_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_trn_progresso_bloco_matricula_id'), ['matricula_id'], unique=False)

    op.create_table('trn_resposta_quiz',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('matricula_id', sa.Integer(), nullable=False),
    sa.Column('pergunta_id', sa.Integer(), nullable=False),
    sa.Column('alternativa_id', sa.Integer(), nullable=True),
    sa.Column('correta', sa.Boolean(), nullable=False),
    sa.Column('acertou_de_primeira', sa.Boolean(), nullable=False),
    sa.Column('tentativas', sa.Integer(), nullable=False),
    sa.Column('respondida_em', app.core.db.UtcDateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['alternativa_id'], ['trn_alternativa.id'], name=op.f('fk_trn_resposta_quiz_alternativa_id_trn_alternativa'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['matricula_id'], ['trn_matricula.id'], name=op.f('fk_trn_resposta_quiz_matricula_id_trn_matricula'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['pergunta_id'], ['trn_pergunta.id'], name=op.f('fk_trn_resposta_quiz_pergunta_id_trn_pergunta'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_trn_resposta_quiz')),
    sa.UniqueConstraint('matricula_id', 'pergunta_id', name='uq_trn_resposta_quiz_matricula_pergunta')
    )
    with op.batch_alter_table('trn_resposta_quiz', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_trn_resposta_quiz_matricula_id'), ['matricula_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_trn_resposta_quiz_pergunta_id'), ['pergunta_id'], unique=False)



def downgrade() -> None:
    with op.batch_alter_table('trn_resposta_quiz', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_trn_resposta_quiz_pergunta_id'))
        batch_op.drop_index(batch_op.f('ix_trn_resposta_quiz_matricula_id'))

    op.drop_table('trn_resposta_quiz')
    with op.batch_alter_table('trn_progresso_bloco', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_trn_progresso_bloco_matricula_id'))
        batch_op.drop_index(batch_op.f('ix_trn_progresso_bloco_bloco_id'))

    op.drop_table('trn_progresso_bloco')
    with op.batch_alter_table('trn_alternativa', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_trn_alternativa_tenant_id'))
        batch_op.drop_index(batch_op.f('ix_trn_alternativa_pergunta_id'))

    op.drop_table('trn_alternativa')
    with op.batch_alter_table('trn_aceite', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_trn_aceite_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_trn_aceite_tenant_id'))
        batch_op.drop_index(batch_op.f('ix_trn_aceite_curso_id'))

    op.drop_table('trn_aceite')
    with op.batch_alter_table('trn_progresso_aula', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_trn_progresso_aula_matricula_id'))
        batch_op.drop_index(batch_op.f('ix_trn_progresso_aula_aula_id'))

    op.drop_table('trn_progresso_aula')
    with op.batch_alter_table('trn_pergunta', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_trn_pergunta_tenant_id'))
        batch_op.drop_index(batch_op.f('ix_trn_pergunta_curso_id'))
        batch_op.drop_index(batch_op.f('ix_trn_pergunta_aula_id'))

    op.drop_table('trn_pergunta')
    with op.batch_alter_table('trn_bloco', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_trn_bloco_tenant_id'))
        batch_op.drop_index(batch_op.f('ix_trn_bloco_aula_id'))

    op.drop_table('trn_bloco')
    with op.batch_alter_table('trn_tentativa', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_trn_tentativa_tenant_id'))
        batch_op.drop_index(batch_op.f('ix_trn_tentativa_matricula_id'))

    op.drop_table('trn_tentativa')
    with op.batch_alter_table('trn_liberacao', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_trn_liberacao_matricula_id'))

    op.drop_table('trn_liberacao')
    with op.batch_alter_table('trn_certificado', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_trn_certificado_tenant_id'))
        batch_op.drop_index(batch_op.f('ix_trn_certificado_matricula_id'))

    op.drop_table('trn_certificado')
    with op.batch_alter_table('trn_aula', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_trn_aula_tenant_id'))
        batch_op.drop_index(batch_op.f('ix_trn_aula_modulo_id'))

    op.drop_table('trn_aula')
    with op.batch_alter_table('trn_modulo', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_trn_modulo_tenant_id'))
        batch_op.drop_index(batch_op.f('ix_trn_modulo_curso_id'))

    op.drop_table('trn_modulo')
    with op.batch_alter_table('trn_matricula', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_trn_matricula_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_trn_matricula_tenant_id'))
        batch_op.drop_index(batch_op.f('ix_trn_matricula_status'))
        batch_op.drop_index(batch_op.f('ix_trn_matricula_curso_id'))

    op.drop_table('trn_matricula')
    with op.batch_alter_table('trn_curso', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_trn_curso_tenant_id'))

    op.drop_table('trn_curso')
    op.drop_table('trn_config')
