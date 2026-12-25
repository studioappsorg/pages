-- Folders in Media (0.42). They only sort the library: a file's address never changes when it moves,
-- so nothing on a page breaks.
CREATE TABLE media_folders (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  parent_id TEXT REFERENCES media_folders (id),
  created_at TEXT NOT NULL
);
ALTER TABLE media ADD COLUMN folder_id TEXT REFERENCES media_folders (id);
