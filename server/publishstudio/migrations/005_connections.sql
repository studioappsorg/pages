-- APIs a site's sections may call (Settings → Connections). The key is encrypted.
CREATE TABLE connections (
  name           TEXT PRIMARY KEY,
  base_url       TEXT NOT NULL,
  auth           TEXT NOT NULL DEFAULT 'none',   -- none | header | bearer | query
  auth_name      TEXT NOT NULL DEFAULT '',
  secret         TEXT NOT NULL DEFAULT '',       -- encrypted (Fernet); '' when none
  paths          TEXT NOT NULL DEFAULT '[]',     -- allowed paths, e.g. ["/chart", "/positions/*"]
  methods        TEXT NOT NULL DEFAULT '["GET"]',
  cache_seconds  INTEGER NOT NULL DEFAULT 300,
  per_minute     INTEGER NOT NULL DEFAULT 30,    -- calls per visitor per minute
  created_at     TEXT NOT NULL,
  updated_at     TEXT NOT NULL
);
