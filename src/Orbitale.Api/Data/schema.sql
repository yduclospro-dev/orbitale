-- Schéma de départ (S3) : événements, commandes, billets.
-- Compatible SQLite et PostgreSQL (TEXT / INTEGER, identifiants UUID générés par l'application).

CREATE TABLE IF NOT EXISTS events (
  id           TEXT PRIMARY KEY,
  title        TEXT NOT NULL,
  description  TEXT,
  venue        TEXT NOT NULL,
  starts_at    TEXT NOT NULL,
  capacity     INTEGER NOT NULL,
  sold         INTEGER NOT NULL DEFAULT 0,
  price_cents  INTEGER NOT NULL,
  currency     TEXT NOT NULL DEFAULT 'EUR',
  status       TEXT NOT NULL DEFAULT 'draft',
  organizer_id TEXT,
  version      INTEGER NOT NULL DEFAULT 1,
  created_at   TEXT NOT NULL,
  updated_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_starts ON events (starts_at, id);

CREATE TABLE IF NOT EXISTS orders (
  id          TEXT PRIMARY KEY,
  event_id    TEXT NOT NULL REFERENCES events (id),
  user_id     TEXT,
  buyer_email TEXT NOT NULL,
  quantity    INTEGER NOT NULL,
  total_cents INTEGER NOT NULL,
  currency    TEXT NOT NULL,
  status      TEXT NOT NULL,
  created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tickets (
  id       TEXT PRIMARY KEY,
  order_id TEXT NOT NULL REFERENCES orders (id),
  event_id TEXT NOT NULL REFERENCES events (id),
  code     TEXT NOT NULL UNIQUE,
  status   TEXT NOT NULL DEFAULT 'valid',
  used_at  TEXT
);

CREATE TABLE IF NOT EXISTS idempotency_keys (
  idem_key     TEXT NOT NULL,
  scope        TEXT NOT NULL,
  request_hash TEXT NOT NULL,
  status       INTEGER NOT NULL,
  headers      TEXT NOT NULL,
  body         TEXT NOT NULL,
  PRIMARY KEY (idem_key, scope)
);
