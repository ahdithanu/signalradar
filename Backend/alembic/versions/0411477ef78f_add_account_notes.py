"""add account_notes

Notes users write about an account in the dashboard drawer. Generated with
autogenerate and reviewed by hand. The 5000-character limit is written out
here rather than imported, so this migration keeps meaning the same thing if
the model constant changes later.

Revision ID: 0411477ef78f
Revises: 03673749c49d
Create Date: 2026-11-29 00:49:28.435797

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0411477ef78f'
down_revision: Union[str, None] = '03673749c49d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create account_notes."""
    op.create_table('account_notes',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('workspace_id', sa.UUID(), nullable=False),
    sa.Column('account_id', sa.UUID(), nullable=False),
    sa.Column('author_id', sa.UUID(), nullable=True),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint('char_length(btrim(body)) > 0 AND char_length(body) <= 5000', name='ck_account_notes_body_length'),
    sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['author_id'], ['users.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_account_notes_account_id_created_at', 'account_notes', ['account_id', 'created_at'], unique=False)
    op.create_index(op.f('ix_account_notes_workspace_id'), 'account_notes', ['workspace_id'], unique=False)


def downgrade() -> None:
    """Drop account_notes and every note in it."""
    op.drop_index(op.f('ix_account_notes_workspace_id'), table_name='account_notes')
    op.drop_index('ix_account_notes_account_id_created_at', table_name='account_notes')
    op.drop_table('account_notes')
