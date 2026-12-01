-- History and drafts (0.18): versions of pages and items, which version is live, and changes held
-- back from publishing (the live site keeps the last published version until they're let go).
CREATE TABLE versions (
  id          TEXT PRIMARY KEY,
  kind        TEXT NOT NULL CHECK (kind IN ('page', 'item')),
  target      TEXT NOT NULL,                -- page or item id
  content     TEXT NOT NULL,                -- JSON: everything about it, as it was
  digest      TEXT NOT NULL,                -- of the content, to tell whether anything changed
  reason      TEXT NOT NULL,                -- published, edited, restored, before-restore
  created_at  TEXT NOT NULL,
  created_by  TEXT NOT NULL DEFAULT ''
);
CREATE INDEX versions_by_target ON versions (kind, target, created_at);
ALTER TABLE pages ADD COLUMN live_version TEXT;
ALTER TABLE pages ADD COLUMN hold INTEGER NOT NULL DEFAULT 0;
ALTER TABLE items ADD COLUMN live_version TEXT;
ALTER TABLE items ADD COLUMN hold INTEGER NOT NULL DEFAULT 0;
