-- Installed templates. Each one is unpacked (after checking) into templates/<folder>/, holding its
-- template.json, screenshot, README, components and assets. One version of each id is kept.
CREATE TABLE templates (
  id            TEXT PRIMARY KEY,
  version       TEXT NOT NULL,
  name          TEXT NOT NULL,
  author        TEXT NOT NULL DEFAULT '',
  description   TEXT NOT NULL DEFAULT '',
  tags          TEXT NOT NULL DEFAULT '[]',
  source        TEXT NOT NULL CHECK (source IN ('starter', 'upload')),
  folder        TEXT NOT NULL,
  installed_at  TEXT NOT NULL
);
