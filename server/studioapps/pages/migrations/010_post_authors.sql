-- Per-site roles (0.20): who wrote each post, so authors can change their own. Posts from before
-- have no author and stay with editors.
ALTER TABLE items ADD COLUMN created_by TEXT;
