-- Visitors (0.26): detailed visits, for people who accept the site's cookie banner. Each person
-- gets a random id in a cookie; a visit is their pages until they've been away 30 minutes. The
-- address (IP) is kept 30 days and then blanked; the rest is kept 400 days (tracking.py).

CREATE TABLE visitors (
  id          TEXT PRIMARY KEY,                -- random, in the visitor's ps_vid cookie
  first_seen  TEXT NOT NULL,
  last_seen   TEXT NOT NULL,
  visits      INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE visitor_visits (
  id            INTEGER PRIMARY KEY,
  visitor_id    TEXT NOT NULL REFERENCES visitors (id) ON DELETE CASCADE,
  started_at    TEXT NOT NULL,
  last_at       TEXT NOT NULL,                 -- when the latest page was opened
  seconds       INTEGER NOT NULL DEFAULT 0,    -- time on the site, start to the last page left
  pages         INTEGER NOT NULL DEFAULT 0,
  ip            TEXT,                          -- blanked after 30 days
  country_code  TEXT NOT NULL DEFAULT '',
  country       TEXT NOT NULL DEFAULT '',
  region        TEXT NOT NULL DEFAULT '',
  city          TEXT NOT NULL DEFAULT '',
  browser       TEXT NOT NULL DEFAULT '',
  os            TEXT NOT NULL DEFAULT '',
  device        TEXT NOT NULL DEFAULT '',      -- desktop, mobile or tablet
  referrer      TEXT NOT NULL DEFAULT '',      -- the other site they came from (its host), if any
  landing       TEXT NOT NULL DEFAULT ''
);
CREATE INDEX visitor_visits_visitor ON visitor_visits (visitor_id, last_at);
CREATE INDEX visitor_visits_started ON visitor_visits (started_at);

CREATE TABLE visitor_views (
  id        INTEGER PRIMARY KEY,
  visit_id  INTEGER NOT NULL REFERENCES visitor_visits (id) ON DELETE CASCADE,
  path      TEXT NOT NULL,
  title     TEXT NOT NULL DEFAULT '',
  at        TEXT NOT NULL,
  seconds   INTEGER NOT NULL DEFAULT 0          -- time the page was in view
);
CREATE INDEX visitor_views_visit ON visitor_views (visit_id, at);

CREATE TABLE visitor_upkeep (
  day  TEXT PRIMARY KEY                         -- the last day old addresses and visits were cleared
);
