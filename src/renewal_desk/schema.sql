CREATE TABLE IF NOT EXISTS contracts (
  id          bigserial PRIMARY KEY,
  slug        text NOT NULL UNIQUE,
  title       text NOT NULL,
  body        text NOT NULL,
  body_hash   text NOT NULL,                  -- importing the same text twice changes nothing
  status      text NOT NULL CHECK (status IN ('to review', 'confirmed', 'no automatic renewal')),
  why_review  text,                           -- 'renewal' or 'spot check'
  reading     jsonb NOT NULL,                 -- what the system read, never edited afterwards
  confirmed   jsonb,                          -- what a person confirmed
  version     int NOT NULL DEFAULT 1,         -- goes up with every change; a stale screen can't overwrite a newer one
  department  text,
  owner       text,
  yearly_value numeric,
  imported_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS contracts_status ON contracts (status);

CREATE TABLE IF NOT EXISTS decisions (
  id           bigserial PRIMARY KEY,
  contract_id  bigint NOT NULL REFERENCES contracts,
  kind         text NOT NULL CHECK (kind IN ('send notice', 'let it renew')),
  contract_version int NOT NULL,              -- a letter based on an older reading can't be approved
  notice_by    date NOT NULL,
  letter       text,
  hash         text NOT NULL,                 -- of what the approver sees
  status       text NOT NULL DEFAULT 'waiting' CHECK (status IN ('waiting', 'approved', 'refused')),
  requested_by text NOT NULL,
  requested_at timestamptz NOT NULL DEFAULT now(),
  decided_by   text CHECK (decided_by <> requested_by),   -- two people, enforced by the database too
  decided_at   timestamptz,
  reason       text
);
-- One open or approved decision per contract and deadline.
CREATE UNIQUE INDEX IF NOT EXISTS one_decision ON decisions (contract_id, notice_by) WHERE status <> 'refused';

-- Messages to the customer's mail gateway. Written in the same transaction as the reason for them.
CREATE TABLE IF NOT EXISTS outbox (
  key        text PRIMARY KEY,                -- also sent as Idempotency-Key
  message    jsonb NOT NULL,
  attempts   int NOT NULL DEFAULT 0,
  next_try   timestamptz NOT NULL DEFAULT now(),
  sent_at    timestamptz,
  last_error text,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS outbox_due ON outbox (next_try) WHERE sent_at IS NULL;

-- Every line carries the hash of the line before it, so a changed or missing line shows.
CREATE TABLE IF NOT EXISTS audit (
  id       bigint PRIMARY KEY,
  at       timestamptz NOT NULL,
  who      text NOT NULL,
  what     text NOT NULL,
  detail   jsonb NOT NULL,
  previous text NOT NULL,
  hash     text NOT NULL
);
CREATE OR REPLACE FUNCTION audit_is_append_only() RETURNS trigger AS $$
BEGIN RAISE EXCEPTION 'the audit log is append-only'; END $$ LANGUAGE plpgsql;
CREATE OR REPLACE TRIGGER audit_is_append_only BEFORE UPDATE OR DELETE ON audit
  FOR EACH ROW EXECUTE FUNCTION audit_is_append_only();
