"""Create the events table."""

from alembic import op

revision = "0001_create_events"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists events (
            id bigserial primary key,
            event_type text not null,
            payload jsonb not null,
            idempotency_key text unique,
            received_at timestamptz not null default now()
        )
        """
    )


def downgrade() -> None:
    op.execute("drop table if exists events")
