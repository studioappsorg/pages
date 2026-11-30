-- People who can sign in, and their sessions. Owners can change site-wide settings; users edit
-- content. (Behind StudioHub, from 0.8, the hub signs people in instead.)
CREATE TABLE users (
  id             TEXT PRIMARY KEY,
  email          TEXT NOT NULL UNIQUE COLLATE NOCASE,
  name           TEXT NOT NULL DEFAULT '',
  password_hash  TEXT NOT NULL,
  role           TEXT NOT NULL CHECK (role IN ('owner', 'user')),
  created_at     TEXT NOT NULL
);

-- Only a hash of each session token is kept, so a copy of the database can't be used to sign in.
CREATE TABLE sessions (
  token_hash  TEXT PRIMARY KEY,
  user_id     TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  csrf        TEXT NOT NULL,
  created_at  TEXT NOT NULL,
  expires_at  TEXT NOT NULL
);
CREATE INDEX sessions_by_user ON sessions (user_id);
