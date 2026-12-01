"""Add user settings.

Revision ID: d3bc7223de54
Revises: 58a3c80e1b72
"""

import sqlalchemy as sa
from alembic import op

revision: str = "d3bc7223de54"
down_revision: str = "58a3c80e1b72"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_settings",
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("generate_report", sa.Boolean(), nullable=False),
        sa.Column("report_time", sa.Time(timezone=False), nullable=False),
    )
    op.execute(
        """
        INSERT INTO user_settings (user_id, generate_report, report_time)
        SELECT id, TRUE, TIME '23:59:00' FROM users
        """
    )


def downgrade() -> None:
    op.drop_table("user_settings")
