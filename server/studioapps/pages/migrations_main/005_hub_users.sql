-- Behind StudioHub (0.8): people come from the hub, known by its id. A person whose access the
-- hub removed keeps their row (so what they made still says who made it) but can't sign in.
ALTER TABLE users ADD COLUMN hub_user_id TEXT;
ALTER TABLE users ADD COLUMN active INTEGER NOT NULL DEFAULT 1;
CREATE UNIQUE INDEX users_by_hub_id ON users (hub_user_id) WHERE hub_user_id IS NOT NULL;
