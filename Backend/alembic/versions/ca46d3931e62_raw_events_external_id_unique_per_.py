"""raw_events external_id unique per workspace

Replaces the global unique index on raw_events.external_id with a unique
constraint on (workspace_id, external_id). With the global index, the first
workspace to ingest a public event blocked every other workspace from
storing it.

Upgrade is safe on existing data: globally unique values are also unique per
workspace. Downgrade recreates the global index and therefore FAILS if two
workspaces have stored the same external_id since the upgrade; remove those
duplicates first if a downgrade is ever needed.

Revision ID: ca46d3931e62
Revises: 0411477ef78f
Create Date: 2026-11-29 01:10:53.065667

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'ca46d3931e62'
down_revision: Union[str, None] = '0411477ef78f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Add the new guarantee before dropping the old one.
    op.create_unique_constraint(
        'uq_raw_events_workspace_external_id', 'raw_events', ['workspace_id', 'external_id']
    )
    op.drop_index('ix_raw_events_external_id', table_name='raw_events')


def downgrade() -> None:
    """Downgrade schema."""
    op.create_index('ix_raw_events_external_id', 'raw_events', ['external_id'], unique=True)
    op.drop_constraint('uq_raw_events_workspace_external_id', 'raw_events', type_='unique')
