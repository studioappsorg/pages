-- On its own, without StudioHub (0.38): what the hub does for Pages behind it. Invitations and
-- password resets by email, two-step sign-in (signin.py), the business's look (business.py), the
-- wording of its emails (email_design.py), each person's own look (looks.py) and what's happened
-- (install.py). Behind StudioHub these tables stay empty.

-- "Keep me signed in". Without it the session ends when the browser closes (no expiry on the
-- cookie) and after 12 hours without use, rather than 30 days.
ALTER TABLE sessions ADD COLUMN remember INTEGER NOT NULL DEFAULT 1;

-- One-off links: an invitation (choose a password and sign in) or a password reset. The link holds
-- a random token; only its SHA-256 is kept.
CREATE TABLE user_links (
  token_hash  TEXT PRIMARY KEY,
  user_id     TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  purpose     TEXT NOT NULL CHECK (purpose IN ('invite', 'reset')),
  created_at  TEXT NOT NULL,
  expires_at  TEXT NOT NULL,
  used_at     TEXT
);
CREATE INDEX user_links_by_user ON user_links (user_id);

-- A second step: one authenticator app per person, and any number of named passkeys.
CREATE TABLE mfa_factors (
  id             TEXT PRIMARY KEY,
  user_id        TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind           TEXT NOT NULL CHECK (kind IN ('totp', 'passkey')),
  name           TEXT NOT NULL DEFAULT '',
  secret         TEXT NOT NULL DEFAULT '',    -- totp: encrypted with the install's own key
  last_step      INTEGER,                     -- totp: the last time step used, so no code works twice
  credential_id  TEXT UNIQUE,                 -- passkey
  public_key     TEXT NOT NULL DEFAULT '',    -- passkey
  sign_count     INTEGER NOT NULL DEFAULT 0,  -- passkey
  created_at     TEXT NOT NULL,
  last_used_at   TEXT
);
CREATE INDEX mfa_factors_by_user ON mfa_factors (user_id);

-- Ten single-use codes for when the phone is lost; only their hashes.
CREATE TABLE recovery_codes (
  user_id     TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  code_hash   TEXT NOT NULL,
  created_at  TEXT NOT NULL,
  used_at     TEXT,
  PRIMARY KEY (user_id, code_hash)
);

-- A sign-in halfway through: the password was right and the second step is still to come, or a
-- passkey sign-in is waiting for the device's answer. Lives ten minutes.
CREATE TABLE login_steps (
  token_hash  TEXT PRIMARY KEY,
  user_id     TEXT REFERENCES users(id) ON DELETE CASCADE,
  purpose     TEXT NOT NULL,
  challenge   TEXT NOT NULL DEFAULT '',
  attempts    INTEGER NOT NULL DEFAULT 0,
  created_at  TEXT NOT NULL,
  expires_at  TEXT NOT NULL
);

-- The Owner area's settings, a JSON object each: business, sending, email_look.
CREATE TABLE install_settings (
  key         TEXT PRIMARY KEY,
  value       TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);

-- The business's logos, kept here so backups take them. Served at /p/logo/<name>.
CREATE TABLE brand_files (
  name        TEXT PRIMARY KEY,  -- logo[-dark]-<first 12 of its SHA-256>.<png|jpg|gif|webp>
  type        TEXT NOT NULL,
  data        BLOB NOT NULL,
  created_at  TEXT NOT NULL
);

-- The owner's own wording for Pages' emails. No row: the built-in wording, so upgrades can improve it.
CREATE TABLE email_templates (
  key         TEXT PRIMARY KEY,
  subject     TEXT NOT NULL,
  body        TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);

-- Each person's own look: light or dark, the backgrounds, an accent colour, where buttons sit.
CREATE TABLE looks (
  user_id     TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  mode        TEXT NOT NULL,
  light       TEXT NOT NULL,
  dark        TEXT NOT NULL,
  accent      TEXT NOT NULL,
  buttons     TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);

-- Owner > Activity.
CREATE TABLE events (
  id          INTEGER PRIMARY KEY,
  kind        TEXT NOT NULL,
  text        TEXT NOT NULL,
  created_at  TEXT NOT NULL
);
