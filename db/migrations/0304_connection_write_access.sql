ALTER TABLE connections ADD COLUMN IF NOT EXISTS access_level text NOT NULL DEFAULT 'read_only'
    CHECK (access_level IN ('read_only', 'read_write'));

ALTER TABLE connections ADD COLUMN IF NOT EXISTS created_by uuid;

UPDATE connections SET access_level = 'read_write'
WHERE write_enabled AND access_level = 'read_only';
