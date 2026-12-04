"""Create user accounts, student profiles, sessions, and authentication limits."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY

revision = "20261202_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("full_name", sa.String(100), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column(
            "role",
            sa.Enum("student", "faculty", "placement_officer", name="user_role", native_enum=False, create_constraint=True),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.CheckConstraint("email = lower(email)", name="ck_users_email_lowercase"),
    )
    op.create_table(
        "student_profiles",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("roll_number", sa.String(32), nullable=True),
        sa.Column("college", sa.String(120), nullable=True),
        sa.Column("department", sa.String(100), nullable=True),
        sa.Column("graduation_year", sa.Integer(), nullable=True),
        sa.Column("cgpa", sa.Numeric(4, 2), nullable=True),
        sa.Column("preferred_languages", ARRAY(sa.String(40)), server_default=sa.text("'{}'"), nullable=False),
        sa.Column("technical_skills", ARRAY(sa.String(60)), server_default=sa.text("'{}'"), nullable=False),
        sa.Column("target_job_roles", ARRAY(sa.String(60)), server_default=sa.text("'{}'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("graduation_year BETWEEN 2000 AND 2100", name="ck_student_profiles_graduation_year"),
        sa.CheckConstraint("cgpa BETWEEN 0 AND 10", name="ck_student_profiles_cgpa"),
        sa.CheckConstraint("cardinality(preferred_languages) <= 12", name="ck_student_profiles_languages_count"),
        sa.CheckConstraint("cardinality(technical_skills) <= 24", name="ck_student_profiles_skills_count"),
        sa.CheckConstraint("cardinality(target_job_roles) <= 12", name="ck_student_profiles_roles_count"),
    )
    op.create_table(
        "login_sessions",
        sa.Column("token_digest", sa.CHAR(64), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("expires_at > created_at", name="ck_login_sessions_expiry"),
    )
    op.create_index("ix_login_sessions_user_id", "login_sessions", ["user_id"])
    op.create_index("ix_login_sessions_expires_at", "login_sessions", ["expires_at"])
    op.create_table(
        "auth_rate_limits",
        sa.Column("key", sa.String(90), primary_key=True),
        sa.Column("hits", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("hits > 0", name="ck_auth_rate_limits_hits"),
    )
    op.create_index("ix_auth_rate_limits_expires_at", "auth_rate_limits", ["expires_at"])


def downgrade() -> None:
    op.drop_table("auth_rate_limits")
    op.drop_table("login_sessions")
    op.drop_table("student_profiles")
    op.drop_table("users")
