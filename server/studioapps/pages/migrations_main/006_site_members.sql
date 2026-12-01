-- Per-site roles (0.20). Owners can do everything everywhere; everyone else sees only the sites
-- they're given here, as a manager, editor or author (access.py says what each can do).
CREATE TABLE site_members (
  site_id     TEXT NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  user_id     TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  role        TEXT NOT NULL CHECK (role IN ('manager', 'editor', 'author')),
  added_at    TEXT NOT NULL,
  PRIMARY KEY (site_id, user_id)
);
CREATE INDEX site_members_by_user ON site_members (user_id);

-- Until now every user could edit every site: they keep that, as editors.
INSERT INTO site_members (site_id, user_id, role, added_at)
SELECT sites.id, users.id, 'editor', strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
FROM sites, users WHERE users.role = 'user';
