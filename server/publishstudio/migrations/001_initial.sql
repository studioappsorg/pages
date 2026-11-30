-- One site. JSON columns hold values exactly as the template format (studiosite/1) has them,
-- so import and export map straight across.

CREATE TABLE site (
  id                TEXT PRIMARY KEY,
  name              TEXT NOT NULL,
  template_id       TEXT,
  template_version  TEXT,
  theme             TEXT NOT NULL DEFAULT '{}',   -- JSON: design tokens
  globals           TEXT NOT NULL DEFAULT '{}',   -- JSON: site-wide values
  settings          TEXT NOT NULL DEFAULT '{}',   -- JSON: domain, analytics, ...
  updated_at        TEXT NOT NULL
);

CREATE TABLE components (
  id          TEXT NOT NULL,
  version     TEXT NOT NULL,
  source      TEXT NOT NULL CHECK (source IN ('template', 'custom')),  -- core ones come from disk
  definition  TEXT NOT NULL,                                          -- JSON
  PRIMARY KEY (id, version)
);

CREATE TABLE pages (
  id                TEXT PRIMARY KEY,
  slug              TEXT NOT NULL UNIQUE,
  title             TEXT NOT NULL,
  seo               TEXT NOT NULL DEFAULT '{}',   -- JSON: description, share image, noindex
  is_item_template  INTEGER NOT NULL DEFAULT 0,
  sort              INTEGER NOT NULL DEFAULT 0,
  status            TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'published')),
  updated_at        TEXT NOT NULL
);

CREATE TABLE sections (
  id                 TEXT PRIMARY KEY,
  page_id            TEXT NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
  component_id       TEXT NOT NULL,
  component_version  TEXT,
  "values"           TEXT NOT NULL DEFAULT '{}',  -- JSON
  variant            TEXT,
  sort               INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX sections_by_page ON sections (page_id, sort);

CREATE TABLE collections (
  id          TEXT PRIMARY KEY,
  name        TEXT NOT NULL,
  definition  TEXT NOT NULL                      -- JSON: fields, item page, sort
);

CREATE TABLE items (
  id             TEXT PRIMARY KEY,
  collection_id  TEXT NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
  slug           TEXT NOT NULL,
  "values"       TEXT NOT NULL DEFAULT '{}',
  status         TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'published')),
  published_at   TEXT,
  UNIQUE (collection_id, slug)
);

CREATE TABLE presets (
  id            TEXT PRIMARY KEY,
  name          TEXT NOT NULL,
  component_id  TEXT NOT NULL,
  "values"      TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE media (
  id      TEXT PRIMARY KEY,
  path    TEXT NOT NULL,
  mime    TEXT NOT NULL,
  width   INTEGER,
  height  INTEGER,
  alt     TEXT NOT NULL DEFAULT ''
);

CREATE TABLE revisions (
  id          INTEGER PRIMARY KEY,
  entity      TEXT NOT NULL,
  entity_id   TEXT NOT NULL,
  snapshot    TEXT NOT NULL,
  created_at  TEXT NOT NULL
);
