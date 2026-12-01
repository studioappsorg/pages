-- Pages designed visually (0.10): the GrapesJS project, and the cleaned HTML and CSS it produced.
-- NULL means the page is built from sections, as before. The page's sections are kept either
-- way, so a visual page can go back to them.
ALTER TABLE pages ADD COLUMN design TEXT;
