"""users.email not unique

Replaces the unique index on users.email with a plain index. Identity is
users.id (the Supabase user id); email is a copy of the token's claim.
Supabase can issue a new user id for an address already stored here (the
person deleted their account and signed up again, or took an address another
user changed away from), and the unique index turned every request from that
person into a 500.

Upgrade is safe on existing data and changes no rows. Downgrade recreates the
unique index and therefore FAILS if two users have shared an email since the
upgrade; resolve those rows first if a downgrade is ever needed.

Revision ID: 5c1e9a7d2b40
Revises: ca46d3931e62
Create Date: 2026-12-31 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "5c1e9a7d2b40"
down_revision: Union[str, None] = "ca46d3931e62"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_index("ix_users_email", table_name="users")
    op.create_index("ix_users_email", "users", ["email"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_users_email", table_name="users")
    op.create_index("ix_users_email", "users", ["email"], unique=True)
