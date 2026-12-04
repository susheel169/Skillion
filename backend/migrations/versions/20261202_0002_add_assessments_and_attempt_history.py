"""Add assessments and attempt history."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '20261202_0002'
down_revision = '20261202_0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'assessment_topics',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('slug', sa.String(length=40), nullable=False),
        sa.Column('name', sa.String(length=80), nullable=False),
        sa.Column('category', sa.String(length=12), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("category IN ('aptitude', 'technical')", name='ck_topics_category'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('slug')
    )
    op.create_index(op.f('ix_assessment_topics_category'), 'assessment_topics', ['category'], unique=False)
    op.create_table(
        'assessment_bank_questions',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('topic_id', sa.Uuid(), nullable=False),
        sa.Column('difficulty', sa.String(length=6), nullable=False),
        sa.Column('prompt', sa.Text(), nullable=False),
        sa.Column('correct_index', sa.Integer(), nullable=False),
        sa.Column('explanation', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("difficulty IN ('easy', 'medium', 'hard')", name='ck_questions_difficulty'),
        sa.CheckConstraint('correct_index BETWEEN 0 AND 3', name='ck_questions_correct_index'),
        sa.ForeignKeyConstraint(['topic_id'], ['assessment_topics.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_bank_topic_difficulty', 'assessment_bank_questions', ['topic_id', 'difficulty'], unique=False)
    op.create_table(
        'assessments',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('title', sa.String(length=120), nullable=False),
        sa.Column('category', sa.String(length=12), nullable=False),
        sa.Column('topic_id', sa.Uuid(), nullable=True),
        sa.Column('difficulty', sa.String(length=6), nullable=False),
        sa.Column('question_count', sa.Integer(), nullable=False),
        sa.Column('mode', sa.String(length=8), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("category IN ('aptitude', 'technical')", name='ck_assessments_category'),
        sa.CheckConstraint("difficulty IN ('easy', 'medium', 'hard', 'mixed')", name='ck_assessments_difficulty'),
        sa.CheckConstraint("mode IN ('practice', 'timed')", name='ck_assessments_mode'),
        sa.CheckConstraint('question_count IN (10, 20, 30)', name='ck_assessments_count'),
        sa.ForeignKeyConstraint(['topic_id'], ['assessment_topics.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_assessments_topic_id'), 'assessments', ['topic_id'], unique=False)
    op.create_table(
        'assessment_answer_options',
        sa.Column('question_id', sa.Uuid(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.CheckConstraint('position BETWEEN 0 AND 3', name='ck_options_position'),
        sa.ForeignKeyConstraint(['question_id'], ['assessment_bank_questions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('question_id', 'position'),
        sa.UniqueConstraint('question_id', 'text', name='uq_options_text')
    )
    op.create_table(
        'assessment_attempts',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('assessment_id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('deadline', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('result', postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
        sa.CheckConstraint('(completed_at IS NULL) = (result IS NULL)', name='ck_attempts_completion'),
        sa.CheckConstraint('completed_at IS NULL OR completed_at >= started_at', name='ck_attempts_completed_at'),
        sa.CheckConstraint('deadline IS NULL OR deadline > started_at', name='ck_attempts_deadline'),
        sa.ForeignKeyConstraint(['assessment_id'], ['assessments.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_assessment_attempts_assessment_id'), 'assessment_attempts', ['assessment_id'], unique=False)
    op.create_index('ix_attempts_pending_deadline', 'assessment_attempts', ['deadline'], unique=False, postgresql_where=sa.text('completed_at IS NULL AND deadline IS NOT NULL'))
    op.create_index('ix_attempts_user_completed', 'assessment_attempts', ['user_id', 'completed_at'], unique=False)
    op.create_table(
        'assessment_attempt_questions',
        sa.Column('attempt_id', sa.Uuid(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('question_id', sa.Uuid(), nullable=False),
        sa.Column('topic_id', sa.Uuid(), nullable=False),
        sa.Column('snapshot', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint('position BETWEEN 1 AND 30', name='ck_attempt_questions_position'),
        sa.ForeignKeyConstraint(['attempt_id'], ['assessment_attempts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['question_id'], ['assessment_bank_questions.id']),
        sa.ForeignKeyConstraint(['topic_id'], ['assessment_topics.id']),
        sa.PrimaryKeyConstraint('attempt_id', 'position'),
        sa.UniqueConstraint('attempt_id', 'question_id', name='uq_attempt_questions_question')
    )
    op.create_index(op.f('ix_assessment_attempt_questions_question_id'), 'assessment_attempt_questions', ['question_id'], unique=False)
    op.create_index(op.f('ix_assessment_attempt_questions_topic_id'), 'assessment_attempt_questions', ['topic_id'], unique=False)
    op.create_table(
        'assessment_submitted_answers',
        sa.Column('attempt_id', sa.Uuid(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('selected_index', sa.Integer(), nullable=True),
        sa.Column('marked_for_review', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('selected_index BETWEEN 0 AND 3', name='ck_submitted_answers_index'),
        sa.ForeignKeyConstraint(['attempt_id', 'position'], ['assessment_attempt_questions.attempt_id', 'assessment_attempt_questions.position'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('attempt_id', 'position')
    )


def downgrade() -> None:
    op.drop_table('assessment_submitted_answers')
    op.drop_index(op.f('ix_assessment_attempt_questions_topic_id'), table_name='assessment_attempt_questions')
    op.drop_index(op.f('ix_assessment_attempt_questions_question_id'), table_name='assessment_attempt_questions')
    op.drop_table('assessment_attempt_questions')
    op.drop_index('ix_attempts_user_completed', table_name='assessment_attempts')
    op.drop_index('ix_attempts_pending_deadline', table_name='assessment_attempts', postgresql_where=sa.text('completed_at IS NULL AND deadline IS NOT NULL'))
    op.drop_index(op.f('ix_assessment_attempts_assessment_id'), table_name='assessment_attempts')
    op.drop_table('assessment_attempts')
    op.drop_table('assessment_answer_options')
    op.drop_index(op.f('ix_assessments_topic_id'), table_name='assessments')
    op.drop_table('assessments')
    op.drop_index('ix_bank_topic_difficulty', table_name='assessment_bank_questions')
    op.drop_table('assessment_bank_questions')
    op.drop_index(op.f('ix_assessment_topics_category'), table_name='assessment_topics')
    op.drop_table('assessment_topics')
