-- A site's own domain (0.8). `other` is what happens to the same name with or without www:
-- 'redirect' sends it to the domain, 'none' leaves it alone.
ALTER TABLE sites ADD COLUMN domain TEXT;
ALTER TABLE sites ADD COLUMN other TEXT NOT NULL DEFAULT 'redirect';
CREATE UNIQUE INDEX sites_by_domain ON sites (domain) WHERE domain IS NOT NULL;
