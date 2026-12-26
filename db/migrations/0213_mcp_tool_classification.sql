-- M02-13: Track MCP destructiveHint so admin classification overrides cannot mark
-- a destructive tool as read-only.

ALTER TABLE tools
    ADD COLUMN IF NOT EXISTS destructive_hint boolean NOT NULL DEFAULT false;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'tools_destructive_not_read_check'
    ) THEN
        ALTER TABLE tools
            ADD CONSTRAINT tools_destructive_not_read_check
            CHECK (NOT (destructive_hint AND kind = 'read'));
    END IF;
END $$;
