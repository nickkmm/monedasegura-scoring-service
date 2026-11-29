-- The seed tables of monedasegura-infra/docs/model.md §2, for tests/test_seed_load.py only.
-- Unqualified names: the tables land in whatever schema search_path points at.
CREATE TABLE device (
    id uuid PRIMARY KEY,
    fingerprint varchar(64) NOT NULL UNIQUE,
    os varchar(20) NOT NULL,
    first_seen_at timestamptz NOT NULL
);

CREATE TABLE customer (
    id uuid PRIMARY KEY,
    full_name varchar(120) NOT NULL,
    document_number varchar(20) NOT NULL,
    country char(2) NOT NULL DEFAULT 'CO',
    home_city varchar(80) NOT NULL,
    home_latitude double precision NOT NULL,
    home_longitude double precision NOT NULL,
    created_at timestamptz NOT NULL
);

CREATE TABLE "transaction" (
    id uuid PRIMARY KEY,
    customer_id uuid NOT NULL REFERENCES customer (id),
    device_id uuid REFERENCES device (id),
    type varchar(20) NOT NULL,
    category varchar(30) NOT NULL,
    amount numeric(14, 2) NOT NULL,
    currency char(3) NOT NULL DEFAULT 'COP',
    latitude double precision NOT NULL,
    longitude double precision NOT NULL,
    counterparty varchar(120) NOT NULL,
    source varchar(20) NOT NULL,
    scenario varchar(20) NOT NULL,
    idempotency_key varchar(64) NOT NULL UNIQUE,
    occurred_at timestamptz NOT NULL,
    CHECK (device_id IS NOT NULL OR source = 'SEED_DATASET')
);
