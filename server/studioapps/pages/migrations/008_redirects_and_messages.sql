-- Redirects (0.19): old addresses that send visitors on to new ones. "auto" ones are made when a
-- live page or item changes address; "manual" ones are added in Settings → Redirects.
CREATE TABLE redirects (
  from_path   TEXT PRIMARY KEY,                 -- /old-address (no trailing /)
  to_path     TEXT NOT NULL,                    -- /new-address, or an https:// address (manual only)
  kind        TEXT NOT NULL CHECK (kind IN ('auto', 'manual')),
  created_at  TEXT NOT NULL
);

-- Messages (0.19): what visitors send with a Contact form section.
CREATE TABLE messages (
  id          TEXT PRIMARY KEY,
  section_id  TEXT NOT NULL,
  page_path   TEXT NOT NULL,
  fields      TEXT NOT NULL,                    -- JSON: name, email, phone, subject, message
  received_at TEXT NOT NULL,
  read        INTEGER NOT NULL DEFAULT 0,
  emailed     TEXT NOT NULL DEFAULT ''          -- '', 'sent', or why it couldn't be
);
CREATE INDEX messages_by_time ON messages (received_at);
