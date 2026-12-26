CREATE TABLE instructions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    layer text NOT NULL CHECK (layer IN ('org_guidance', 'personal', 'channel', 'worker')),
    owner_id uuid,
    channel_id text,
    worker_id uuid,
    body text NOT NULL,
    size_chars integer NOT NULL CHECK (size_chars = char_length(body)),
    created_by text,
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (layer <> 'org_guidance' OR size_chars <= 10000),
    CHECK (layer <> 'worker' OR size_chars <= 5000),
    CHECK ((owner_id IS NOT NULL) = (layer = 'personal')),
    CHECK ((channel_id IS NOT NULL) = (layer = 'channel')),
    CHECK ((worker_id IS NOT NULL) = (layer = 'worker'))
);

CREATE UNIQUE INDEX instructions_org_guidance ON instructions (org_id) WHERE layer = 'org_guidance';
CREATE UNIQUE INDEX instructions_personal ON instructions (org_id, owner_id) WHERE layer = 'personal';
CREATE UNIQUE INDEX instructions_channel ON instructions (org_id, channel_id) WHERE layer = 'channel';
CREATE UNIQUE INDEX instructions_worker ON instructions (org_id, worker_id) WHERE layer = 'worker';
