-- The media library: uploaded images, re-encoded and resized into a few widths.
ALTER TABLE media ADD COLUMN name TEXT NOT NULL DEFAULT '';
ALTER TABLE media ADD COLUMN size INTEGER NOT NULL DEFAULT 0;
ALTER TABLE media ADD COLUMN variants TEXT NOT NULL DEFAULT '[]';  -- JSON: [{"width": 480, "path": "media/…"}]
ALTER TABLE media ADD COLUMN created_at TEXT NOT NULL DEFAULT '';

-- Saved sections: a component with its values, offered in the palette.
ALTER TABLE presets ADD COLUMN variant TEXT;
ALTER TABLE presets ADD COLUMN created_at TEXT NOT NULL DEFAULT '';
