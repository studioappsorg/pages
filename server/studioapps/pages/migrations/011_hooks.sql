-- Hooks (0.20): addresses told when the site is published, a visitor sends a message, or a page or
-- post is changed (hooks.py). The secret signs each message; it's stored encrypted.
CREATE TABLE hooks (
  id           TEXT PRIMARY KEY,
  name         TEXT NOT NULL,
  event        TEXT NOT NULL CHECK (event IN ('published', 'message', 'saved')),
  url          TEXT NOT NULL,
  secret       TEXT NOT NULL DEFAULT '',
  active       INTEGER NOT NULL DEFAULT 1,
  preset       TEXT,
  last_status  INTEGER,
  last_at      TEXT,
  last_error   TEXT,
  created_at   TEXT NOT NULL
);
