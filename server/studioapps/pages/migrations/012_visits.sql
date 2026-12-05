-- Visits (0.24): counted by Pages itself as it serves the published site, without cookies and
-- without keeping anyone's address. A visitor is told apart for one day only, by a hash of their
-- address and browser with a salt that changes every day; the day's hashes are deleted after it.

CREATE TABLE visit_days (
  day       TEXT PRIMARY KEY,                   -- YYYY-MM-DD, UTC
  views     INTEGER NOT NULL DEFAULT 0,         -- pages opened
  visitors  INTEGER NOT NULL DEFAULT 0          -- different people that day
);

CREATE TABLE visit_pages (
  day       TEXT NOT NULL,
  path      TEXT NOT NULL,
  views     INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (day, path)
);

CREATE TABLE visit_seen (
  day       TEXT NOT NULL,
  hash      TEXT NOT NULL,
  PRIMARY KEY (day, hash)
);

CREATE TABLE visit_salt (
  day       TEXT PRIMARY KEY,
  salt      TEXT NOT NULL
);
