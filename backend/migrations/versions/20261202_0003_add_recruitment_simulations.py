"""Add recruitment simulations."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '20261202_0003'
down_revision = '20261202_0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'recruitment_interview_questions',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('prompt', sa.Text(), nullable=False),
        sa.Column('category', sa.String(length=20), nullable=False),
        sa.Column('role', sa.String(length=50), nullable=False),
        sa.Column('difficulty', sa.String(length=6), nullable=False),
        sa.Column('guidance', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('prompt'),
    )
    op.create_index(op.f('ix_recruitment_interview_questions_category'), 'recruitment_interview_questions', ['category'], unique=False)
    op.create_table(
        'recruitment_templates',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('slug', sa.String(length=50), nullable=False),
        sa.Column('title', sa.String(length=120), nullable=False),
        sa.Column('role', sa.String(length=90), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('difficulty', sa.String(length=6), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('slug'),
    )
    op.create_table(
        'recruitment_round_configs',
        sa.Column('template_id', sa.Uuid(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('config', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint('position BETWEEN 1 AND 3', name='ck_recruitment_config_position'),
        sa.ForeignKeyConstraint(['template_id'], ['recruitment_templates.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('template_id', 'position'),
    )
    op.create_table(
        'recruitment_simulations',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('template_id', sa.Uuid(), nullable=False),
        sa.Column('template_snapshot', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('status', sa.String(length=24), nullable=False),
        sa.Column('restarted_from', sa.Uuid(), nullable=True),
        sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("(status IN ('eliminated','completed','abandoned')) = (finished_at IS NOT NULL)", name='ck_simulation_finished'),
        sa.CheckConstraint("status IN ('not_started','in_progress','qualified','eliminated','awaiting_self_review','completed','abandoned')", name='ck_simulation_status'),
        sa.ForeignKeyConstraint(['restarted_from'], ['recruitment_simulations.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['template_id'], ['recruitment_templates.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('restarted_from'),
    )
    op.create_index(op.f('ix_recruitment_simulations_template_id'), 'recruitment_simulations', ['template_id'], unique=False)
    op.create_index('ix_recruitment_simulations_user_started', 'recruitment_simulations', ['user_id', 'started_at'], unique=False)
    op.create_table(
        'recruitment_final_reports',
        sa.Column('simulation_id', sa.Uuid(), nullable=False),
        sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['simulation_id'], ['recruitment_simulations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('simulation_id'),
    )
    op.create_table(
        'recruitment_round_attempts',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('simulation_id', sa.Uuid(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('assessment_id', sa.Uuid(), nullable=True),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('deadline', sa.DateTime(timezone=True), nullable=False),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint('(assessment_id IS NULL) = (position = 3)', name='ck_recruitment_round_assessment'),
        sa.CheckConstraint('deadline > started_at', name='ck_recruitment_round_deadline'),
        sa.CheckConstraint('position BETWEEN 1 AND 3', name='ck_recruitment_attempt_position'),
        sa.ForeignKeyConstraint(['assessment_id'], ['assessment_attempts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['simulation_id'], ['recruitment_simulations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('assessment_id'),
        sa.UniqueConstraint('simulation_id', 'position', name='uq_recruitment_round_position'),
    )
    op.create_index('ix_recruitment_round_due', 'recruitment_round_attempts', ['deadline'], unique=False, postgresql_where=sa.text('finished_at IS NULL'))
    op.create_table(
        'recruitment_interview_responses',
        sa.Column('round_id', sa.Uuid(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('question_id', sa.Uuid(), nullable=False),
        sa.Column('snapshot', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('answer', sa.Text(), nullable=False),
        sa.Column('ratings', postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('position > 0', name='ck_interview_response_position'),
        sa.ForeignKeyConstraint(['question_id'], ['recruitment_interview_questions.id']),
        sa.ForeignKeyConstraint(['round_id'], ['recruitment_round_attempts.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('round_id', 'position'),
        sa.UniqueConstraint('round_id', 'question_id', name='uq_interview_round_question'),
    )
    op.create_index(op.f('ix_recruitment_interview_responses_question_id'), 'recruitment_interview_responses', ['question_id'], unique=False)
    op.create_table(
        'recruitment_round_evaluations',
        sa.Column('round_id', sa.Uuid(), nullable=False),
        sa.Column('qualified', sa.Boolean(), nullable=True),
        sa.Column('evidence', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['round_id'], ['recruitment_round_attempts.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('round_id'),
    )
    op.add_column('assessment_attempts', sa.Column('purpose', sa.String(length=12), server_default=sa.text("'standalone'"), nullable=False))
    op.create_check_constraint(
        'ck_assessment_attempt_purpose', 'assessment_attempts', "purpose IN ('standalone', 'recruitment')"
    )


def downgrade() -> None:
    # Remove only Phase 4-created assessments so older code cannot open their private rounds.
    op.execute(sa.text("DELETE FROM assessment_attempts WHERE purpose = 'recruitment'"))
    op.drop_constraint('ck_assessment_attempt_purpose', 'assessment_attempts', type_='check')
    op.drop_column('assessment_attempts', 'purpose')
    op.drop_table('recruitment_round_evaluations')
    op.drop_index(op.f('ix_recruitment_interview_responses_question_id'), table_name='recruitment_interview_responses')
    op.drop_table('recruitment_interview_responses')
    op.drop_index('ix_recruitment_round_due', table_name='recruitment_round_attempts', postgresql_where=sa.text('finished_at IS NULL'))
    op.drop_table('recruitment_round_attempts')
    op.drop_table('recruitment_final_reports')
    op.drop_index('ix_recruitment_simulations_user_started', table_name='recruitment_simulations')
    op.drop_index(op.f('ix_recruitment_simulations_template_id'), table_name='recruitment_simulations')
    op.drop_table('recruitment_simulations')
    op.drop_table('recruitment_round_configs')
    op.drop_table('recruitment_templates')
    op.drop_index(op.f('ix_recruitment_interview_questions_category'), table_name='recruitment_interview_questions')
    op.drop_table('recruitment_interview_questions')
