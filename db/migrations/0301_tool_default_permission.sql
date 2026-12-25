-- M03-01: Default permission and creation time of each registered tool.
-- default_permission is generated from kind, so no writer can store a looser default.

ALTER TABLE tools
    ADD COLUMN default_permission text NOT NULL GENERATED ALWAYS AS (
        CASE kind WHEN 'read' THEN 'always_allow' ELSE 'needs_approval' END
    ) STORED,
    ADD COLUMN created_at timestamptz;

UPDATE tools SET created_at = classified_at;

ALTER TABLE tools
    ALTER COLUMN created_at SET DEFAULT now(),
    ALTER COLUMN created_at SET NOT NULL;
