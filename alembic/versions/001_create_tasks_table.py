"""create tasks table

Revision ID: 001
Revises:
Create Date: 2024-01-01 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '001'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'util_tasks',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('command', sa.String(500), nullable=False),
        sa.Column('parameters', sa.JSON(), nullable=True),
        sa.Column(
            'status',
            sa.Enum('pending', 'running', 'completed', 'failed', 'cancelled', name='taskstatus'),
            nullable=False,
            server_default='pending',
        ),
        sa.Column('result', sa.Text(), nullable=True),
        sa.Column('exit_code', sa.String(10), nullable=True),
        sa.Column('locked_by', sa.String(255), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column('started_at', sa.DateTime(), nullable=True),
        sa.Column('completed_at', sa.DateTime(), nullable=True),
    )
    op.create_index('ix_util_tasks_status', 'util_tasks', ['status'])


def downgrade() -> None:
    op.drop_index('ix_util_tasks_status', table_name='util_tasks')
    op.drop_table('util_tasks')
    op.execute("DROP TYPE IF EXISTS taskstatus")
