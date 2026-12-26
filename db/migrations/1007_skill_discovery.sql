-- M10-07: progressive skill discovery. Invocation time orders the top-200 discovery list.

ALTER TABLE skills
    ADD COLUMN IF NOT EXISTS last_used_at timestamptz;

CREATE INDEX IF NOT EXISTS idx_skills_org_published_last_used
    ON skills (org_id, status, last_used_at DESC NULLS LAST, name);
