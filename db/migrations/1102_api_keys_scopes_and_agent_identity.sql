-- M11-02: Extend api_keys with name and scopes, and record agent/approver identity on actions.

ALTER TABLE api_keys
    ADD COLUMN IF NOT EXISTS name text NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS scopes text[] NOT NULL DEFAULT '{}';

ALTER TABLE action_history
    ADD COLUMN IF NOT EXISTS proposed_by_agent text NOT NULL DEFAULT 'cinipal-agent',
    ADD COLUMN IF NOT EXISTS approved_by_user_id text NULL;
