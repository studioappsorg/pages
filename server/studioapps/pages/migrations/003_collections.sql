-- Collections (blog posts, guides, releases…): items get timestamps and a download count, and the
-- media library takes files (PDFs, videos) as well as images.
ALTER TABLE items ADD COLUMN downloads INTEGER NOT NULL DEFAULT 0;
ALTER TABLE items ADD COLUMN created_at TEXT NOT NULL DEFAULT '';
ALTER TABLE items ADD COLUMN updated_at TEXT NOT NULL DEFAULT '';
ALTER TABLE media ADD COLUMN pages INTEGER;
CREATE INDEX items_by_collection ON items (collection_id, status, published_at);
