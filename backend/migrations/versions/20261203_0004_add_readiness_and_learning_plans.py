"""Add readiness and learning plans."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '20261203_0004'
down_revision = '20261202_0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('readiness_roles',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('slug', sa.String(length=40), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('config', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('version >= 1', name='ck_readiness_role_version'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('slug', 'version', name='uq_readiness_role_version')
    )
    op.create_table('intelligence_learning_plans',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('role_id', sa.Uuid(), nullable=False),
    sa.Column('start_on', sa.Date(), nullable=False),
    sa.Column('minutes_per_day', sa.Integer(), nullable=False),
    sa.Column('duration_days', sa.Integer(), nullable=False),
    sa.Column('study_days', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint('duration_days IN (7, 14, 30)', name='ck_learning_plan_duration'),
    sa.CheckConstraint('minutes_per_day BETWEEN 1 AND 1440', name='ck_learning_plan_minutes'),
    sa.ForeignKeyConstraint(['role_id'], ['readiness_roles.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_intelligence_learning_plans_role_id'), 'intelligence_learning_plans', ['role_id'], unique=False)
    op.create_index('ix_learning_plan_active', 'intelligence_learning_plans', ['user_id'], unique=True, postgresql_where=sa.text('archived_at IS NULL'))
    op.create_index('ix_learning_plan_history', 'intelligence_learning_plans', ['user_id', 'created_at'], unique=False)
    op.create_table('readiness_refresh_queue',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('due_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('policy_key', sa.String(length=64), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id')
    )
    op.create_index(op.f('ix_readiness_refresh_queue_due_at'), 'readiness_refresh_queue', ['due_at'], unique=False)
    op.create_table('readiness_snapshots',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('role_id', sa.Uuid(), nullable=False),
    sa.Column('policy_key', sa.String(length=64), nullable=False),
    sa.Column('evidence_key', sa.String(length=64), nullable=False),
    sa.Column('algorithm_version', sa.String(length=32), nullable=False),
    sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('calculated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['role_id'], ['readiness_roles.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'role_id', 'policy_key', 'evidence_key', name='uq_readiness_evidence')
    )
    op.create_index('ix_readiness_snapshot_history', 'readiness_snapshots', ['user_id', 'role_id', 'policy_key', 'calculated_at'], unique=False)
    op.create_index(op.f('ix_readiness_snapshots_role_id'), 'readiness_snapshots', ['role_id'], unique=False)
    op.create_table('readiness_target_roles',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('role_id', sa.Uuid(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['role_id'], ['readiness_roles.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id')
    )
    op.create_index(op.f('ix_readiness_target_roles_role_id'), 'readiness_target_roles', ['role_id'], unique=False)
    op.create_table('intelligence_learning_tasks',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('plan_id', sa.Uuid(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('scheduled_on', sa.Date(), nullable=False),
    sa.Column('minutes', sa.Integer(), nullable=False),
    sa.Column('details', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('attempt_id', sa.Uuid(), nullable=True),
    sa.CheckConstraint('position >= 1 AND minutes BETWEEN 1 AND 1440', name='ck_learning_task_size'),
    sa.ForeignKeyConstraint(['attempt_id'], ['assessment_attempts.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['plan_id'], ['intelligence_learning_plans.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('attempt_id'),
    sa.UniqueConstraint('plan_id', 'position', name='uq_learning_task_position')
    )
    op.create_index('ix_learning_tasks_schedule', 'intelligence_learning_tasks', ['plan_id', 'scheduled_on'], unique=False)
    op.create_table('intelligence_task_completions',
    sa.Column('task_id', sa.Uuid(), nullable=False),
    sa.Column('source', sa.String(length=8), nullable=False),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("source IN ('manual', 'verified')", name='ck_learning_completion_source'),
    sa.ForeignKeyConstraint(['task_id'], ['intelligence_learning_tasks.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('task_id')
    )

    op.execute("""
        CREATE FUNCTION skillion_enqueue_readiness() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            INSERT INTO readiness_refresh_queue(user_id, due_at) VALUES (NEW.user_id, clock_timestamp())
            ON CONFLICT (user_id) DO UPDATE SET due_at = EXCLUDED.due_at;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER assessment_readiness_refresh
        AFTER INSERT OR UPDATE OF completed_at, result ON assessment_attempts
        FOR EACH ROW WHEN (NEW.completed_at IS NOT NULL AND NEW.result IS NOT NULL)
        EXECUTE FUNCTION skillion_enqueue_readiness()
    """)
    op.execute("""
        CREATE TRIGGER profile_readiness_refresh
        AFTER UPDATE OF target_job_roles ON student_profiles
        FOR EACH ROW WHEN (OLD.target_job_roles IS DISTINCT FROM NEW.target_job_roles)
        EXECUTE FUNCTION skillion_enqueue_readiness()
    """)
    op.execute("""
        INSERT INTO readiness_refresh_queue(user_id, due_at)
        SELECT scored.user_id, clock_timestamp()
        FROM (SELECT DISTINCT user_id FROM assessment_attempts
              WHERE completed_at IS NOT NULL AND result IS NOT NULL) AS scored
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER profile_readiness_refresh ON student_profiles")
    op.execute("DROP TRIGGER assessment_readiness_refresh ON assessment_attempts")
    op.execute("DROP FUNCTION skillion_enqueue_readiness()")
    op.drop_table('intelligence_task_completions')
    op.drop_index('ix_learning_tasks_schedule', table_name='intelligence_learning_tasks')
    op.drop_table('intelligence_learning_tasks')
    op.drop_index(op.f('ix_readiness_target_roles_role_id'), table_name='readiness_target_roles')
    op.drop_table('readiness_target_roles')
    op.drop_index(op.f('ix_readiness_snapshots_role_id'), table_name='readiness_snapshots')
    op.drop_index('ix_readiness_snapshot_history', table_name='readiness_snapshots')
    op.drop_table('readiness_snapshots')
    op.drop_index(op.f('ix_readiness_refresh_queue_due_at'), table_name='readiness_refresh_queue')
    op.drop_table('readiness_refresh_queue')
    op.drop_index('ix_learning_plan_history', table_name='intelligence_learning_plans')
    op.drop_index('ix_learning_plan_active', table_name='intelligence_learning_plans', postgresql_where=sa.text('archived_at IS NULL'))
    op.drop_index(op.f('ix_intelligence_learning_plans_role_id'), table_name='intelligence_learning_plans')
    op.drop_table('intelligence_learning_plans')
    op.drop_table('readiness_roles')
