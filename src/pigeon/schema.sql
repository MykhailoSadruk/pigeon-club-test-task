create table if not exists events (
    id bigserial primary key,
    event_type text not null,
    payload jsonb not null,
    idempotency_key text unique,
    received_at timestamptz not null default now()
);
