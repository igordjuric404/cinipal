ALTER TABLE users ADD COLUMN slack_email_link_disabled boolean NOT NULL DEFAULT false;
ALTER TABLE users ADD COLUMN display_timezone text NOT NULL DEFAULT 'UTC',
    ADD COLUMN display_hour24 boolean NOT NULL DEFAULT true;

CREATE TABLE backend_daily_turns (
    org_id uuid NOT NULL REFERENCES orgs(id),
    backend text NOT NULL,
    usage_day date NOT NULL,
    turns integer NOT NULL CHECK (turns > 0),
    PRIMARY KEY (org_id, backend, usage_day)
);

ALTER TABLE sessions ADD COLUMN api_time_window jsonb, ADD COLUMN api_thinking_mode text,
    ADD COLUMN api_creator_key_id uuid REFERENCES api_keys(id) ON DELETE SET NULL;

CREATE TABLE api_session_requests (
    org_id uuid NOT NULL REFERENCES orgs(id),
    user_id uuid NOT NULL REFERENCES users(id),
    caller text NOT NULL,
    request_key text NOT NULL,
    fingerprint text NOT NULL,
    session_id uuid NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    PRIMARY KEY (org_id, user_id, caller, request_key)
);


CREATE TABLE knowledge_api_files (
    org_id uuid NOT NULL REFERENCES orgs(id),
    path text NOT NULL,
    id uuid NOT NULL UNIQUE,
    content_type text NOT NULL,
    bytes integer NOT NULL,
    etag text NOT NULL,
    content bytea NOT NULL,
    key_id text,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (org_id, path)
);
