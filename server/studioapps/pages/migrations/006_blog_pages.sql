-- Blog pages (0.17): a page can show a collection's posts (and, optionally, only one category or
-- tag), and make a page for each category and tag. JSON: {"collection", "category", "tag", "archives"}.
ALTER TABLE pages ADD COLUMN blog TEXT NOT NULL DEFAULT '{}';
