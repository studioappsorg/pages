-- Show advanced tools (0.40, tools.py): each person's choice. NULL until they choose: shown on a
-- site that already uses any of them.
ALTER TABLE users ADD COLUMN advanced_tools INTEGER;
