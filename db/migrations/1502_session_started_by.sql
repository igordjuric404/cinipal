-- M15-02: Track how a session was started ("alert", "human", "api") alongside owner_user_id.

ALTER TABLE sessions
    ADD COLUMN IF NOT EXISTS started_by text NOT NULL DEFAULT 'alert'
    CHECK (started_by IN ('alert', 'human', 'api'));
