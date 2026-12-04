"""Add institutional preparation."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '20261203_0005'
down_revision = '20261203_0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('institutions',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('code', sa.String(length=40), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('privacy_minimum', sa.Integer(), server_default='5', nullable=False),
        sa.CheckConstraint('privacy_minimum BETWEEN 5 AND 100'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code')
    )
    op.create_table('institution_batches',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('institution_id', sa.Uuid(), nullable=False),
        sa.Column('year', sa.Integer(), nullable=False),
        sa.CheckConstraint('year BETWEEN 2000 AND 2100'),
        sa.ForeignKeyConstraint(['institution_id'], ['institutions.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('institution_id', 'id'),
        sa.UniqueConstraint('institution_id', 'year')
    )
    op.create_table('institution_departments',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('institution_id', sa.Uuid(), nullable=False),
        sa.Column('code', sa.String(length=40), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.ForeignKeyConstraint(['institution_id'], ['institutions.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('institution_id', 'code'),
        sa.UniqueConstraint('institution_id', 'id')
    )
    op.create_index(op.f('ix_institution_departments_institution_id'), 'institution_departments', ['institution_id'], unique=False)
    op.create_table('institution_cohorts',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('institution_id', sa.Uuid(), nullable=False),
        sa.Column('department_id', sa.Uuid(), nullable=False),
        sa.Column('batch_id', sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(['institution_id', 'batch_id'], ['institution_batches.institution_id', 'institution_batches.id'], ),
        sa.ForeignKeyConstraint(['institution_id', 'department_id'], ['institution_departments.institution_id', 'institution_departments.id'], ),
        sa.ForeignKeyConstraint(['institution_id'], ['institutions.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('department_id', 'batch_id')
    )
    op.create_index(op.f('ix_institution_cohorts_institution_id'), 'institution_cohorts', ['institution_id'], unique=False)
    op.create_table('institution_audit_events',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('actor_id', sa.Uuid(), nullable=True),
        sa.Column('action', sa.String(length=50), nullable=False),
        sa.Column('subject_id', sa.Uuid(), nullable=False),
        sa.Column('cohort_id', sa.Uuid(), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('occurred_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
        sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ),
        sa.ForeignKeyConstraint(['cohort_id'], ['institution_cohorts.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_institution_audit_events_action'), 'institution_audit_events', ['action'], unique=False)
    op.create_index(op.f('ix_institution_audit_events_actor_id'), 'institution_audit_events', ['actor_id'], unique=False)
    op.create_index(op.f('ix_institution_audit_events_cohort_id'), 'institution_audit_events', ['cohort_id'], unique=False)
    op.create_table('institution_initiatives',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('cohort_id', sa.Uuid(), nullable=False),
        sa.Column('creator_id', sa.Uuid(), nullable=False),
        sa.Column('title', sa.String(length=100), nullable=False),
        sa.Column('description', sa.String(length=1500), nullable=False),
        sa.Column('topic', sa.String(length=40), nullable=False),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.Column('difficulty', sa.String(length=6), nullable=False),
        sa.Column('starts', sa.Date(), nullable=False),
        sa.Column('due', sa.Date(), nullable=False),
        sa.Column('minutes', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=12), nullable=False),
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("difficulty IN ('easy','medium','hard','mixed')"),
        sa.CheckConstraint("kind IN ('diagnostic','practice','timed','workshop','mock_prep')"),
        sa.CheckConstraint("status IN ('draft','published','completed','archived','cancelled')"),
        sa.CheckConstraint('minutes BETWEEN 5 AND 480 AND starts <= due'),
        sa.ForeignKeyConstraint(['cohort_id'], ['institution_cohorts.id'], ),
        sa.ForeignKeyConstraint(['creator_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_institution_initiatives_cohort_id'), 'institution_initiatives', ['cohort_id'], unique=False)
    op.create_table('institution_memberships',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('cohort_id', sa.Uuid(), nullable=False),
        sa.Column('roll', sa.String(length=40), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['cohort_id'], ['institution_cohorts.id'], ),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_institution_memberships_cohort_id'), 'institution_memberships', ['cohort_id'], unique=False)
    op.create_index(op.f('ix_institution_memberships_user_id'), 'institution_memberships', ['user_id'], unique=False)
    op.create_index('uq_active_cohort_roll', 'institution_memberships', ['cohort_id', 'roll'], unique=True, postgresql_where=sa.text('revoked_at IS NULL'))
    op.create_index('uq_active_institution_membership', 'institution_memberships', ['user_id'], unique=True, postgresql_where=sa.text('revoked_at IS NULL'))
    op.create_table('institution_report_publications',
        sa.Column('cohort_id', sa.Uuid(), nullable=False),
        sa.Column('period', sa.Date(), nullable=False),
        sa.Column('roster_key', sa.String(length=64), nullable=False),
        sa.Column('policy_key', sa.String(length=64), nullable=False),
        sa.Column('captured_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('data', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(['cohort_id'], ['institution_cohorts.id'], ),
        sa.PrimaryKeyConstraint('cohort_id', 'period')
    )
    op.create_table('institution_staff_grants',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('institution_id', sa.Uuid(), nullable=True),
        sa.Column('cohort_id', sa.Uuid(), nullable=True),
        sa.Column('individual', sa.Boolean(), nullable=False),
        sa.Column('training', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint('(institution_id IS NULL) <> (cohort_id IS NULL)'),
        sa.ForeignKeyConstraint(['cohort_id'], ['institution_cohorts.id'], ),
        sa.ForeignKeyConstraint(['institution_id'], ['institutions.id'], ),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_institution_staff_grants_user_id'), 'institution_staff_grants', ['user_id'], unique=False)
    op.create_index('uq_active_faculty_scope', 'institution_staff_grants', ['user_id', 'cohort_id'], unique=True, postgresql_where=sa.text('revoked_at IS NULL AND cohort_id IS NOT NULL'))
    op.create_index('uq_active_officer_scope', 'institution_staff_grants', ['user_id', 'institution_id'], unique=True, postgresql_where=sa.text('revoked_at IS NULL AND institution_id IS NOT NULL'))
    op.create_table('institution_training_assignments',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('initiative_id', sa.Uuid(), nullable=False),
        sa.Column('membership_id', sa.Uuid(), nullable=False),
        sa.Column('attempt_id', sa.Uuid(), nullable=True),
        sa.Column('assigned_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
        sa.Column('manual_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint('attempt_id IS NULL OR manual_at IS NULL'),
        sa.ForeignKeyConstraint(['attempt_id'], ['assessment_attempts.id'], ),
        sa.ForeignKeyConstraint(['initiative_id'], ['institution_initiatives.id'], ),
        sa.ForeignKeyConstraint(['membership_id'], ['institution_memberships.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('attempt_id'),
        sa.UniqueConstraint('initiative_id', 'membership_id')
    )
    op.create_index(op.f('ix_institution_training_assignments_initiative_id'), 'institution_training_assignments', ['initiative_id'], unique=False)
    op.create_index(op.f('ix_institution_training_assignments_membership_id'), 'institution_training_assignments', ['membership_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_institution_training_assignments_membership_id'), table_name='institution_training_assignments')
    op.drop_index(op.f('ix_institution_training_assignments_initiative_id'), table_name='institution_training_assignments')
    op.drop_table('institution_training_assignments')
    op.drop_index('uq_active_officer_scope', table_name='institution_staff_grants', postgresql_where=sa.text('revoked_at IS NULL AND institution_id IS NOT NULL'))
    op.drop_index('uq_active_faculty_scope', table_name='institution_staff_grants', postgresql_where=sa.text('revoked_at IS NULL AND cohort_id IS NOT NULL'))
    op.drop_index(op.f('ix_institution_staff_grants_user_id'), table_name='institution_staff_grants')
    op.drop_table('institution_staff_grants')
    op.drop_table('institution_report_publications')
    op.drop_index('uq_active_institution_membership', table_name='institution_memberships', postgresql_where=sa.text('revoked_at IS NULL'))
    op.drop_index('uq_active_cohort_roll', table_name='institution_memberships', postgresql_where=sa.text('revoked_at IS NULL'))
    op.drop_index(op.f('ix_institution_memberships_user_id'), table_name='institution_memberships')
    op.drop_index(op.f('ix_institution_memberships_cohort_id'), table_name='institution_memberships')
    op.drop_table('institution_memberships')
    op.drop_index(op.f('ix_institution_initiatives_cohort_id'), table_name='institution_initiatives')
    op.drop_table('institution_initiatives')
    op.drop_index(op.f('ix_institution_audit_events_cohort_id'), table_name='institution_audit_events')
    op.drop_index(op.f('ix_institution_audit_events_actor_id'), table_name='institution_audit_events')
    op.drop_index(op.f('ix_institution_audit_events_action'), table_name='institution_audit_events')
    op.drop_table('institution_audit_events')
    op.drop_index(op.f('ix_institution_cohorts_institution_id'), table_name='institution_cohorts')
    op.drop_table('institution_cohorts')
    op.drop_index(op.f('ix_institution_departments_institution_id'), table_name='institution_departments')
    op.drop_table('institution_departments')
    op.drop_table('institution_batches')
    op.drop_table('institutions')
