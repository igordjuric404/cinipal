CREATE TABLE tool_calls (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    call_id uuid NOT NULL,
    investigation_id uuid NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    turn text NOT NULL,
    tool text NOT NULL,
    args jsonb NOT NULL,
    started_at timestamptz NOT NULL,
    ended_at timestamptz NOT NULL,
    result_hash text NOT NULL,
    row_count integer NOT NULL CHECK (row_count >= 0),
    org_id uuid NOT NULL REFERENCES orgs(id),
    UNIQUE (org_id, investigation_id, call_id)
);

CREATE INDEX idx_tool_calls_investigation_page ON tool_calls (org_id, investigation_id, id);
