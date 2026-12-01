-- The sites this install looks after. Each site's content lives in its own database at
-- sites/<id>/site.db, so a site can be backed up, moved or deleted on its own.
CREATE TABLE sites (
  id          TEXT PRIMARY KEY,
  name        TEXT NOT NULL,
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);
