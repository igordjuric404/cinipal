-- M10-06: skills (one SKILL.md each) and their supporting files.
-- The full SKILL.md text is versioned in knowledge_documents / knowledge_versions (kind 'skill').

CREATE TABLE IF NOT EXISTS skills (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    name text NOT NULL CHECK (char_length(name) <= 64 AND name ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
    description text NOT NULL CHECK (char_length(description) BETWEEN 1 AND 1024),
    body text NOT NULL,
    tier text NOT NULL DEFAULT 'org',
    team_id uuid,
    status text NOT NULL DEFAULT 'published' CHECK (status IN ('publishing', 'published')),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT skills_org_name_unique UNIQUE (org_id, name)
);

CREATE TABLE IF NOT EXISTS skill_files (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    skill_id uuid NOT NULL REFERENCES skills(id) ON DELETE CASCADE,
    path text NOT NULL,
    content bytea NOT NULL,
    size_bytes integer NOT NULL,
    sha256 char(64) NOT NULL,
    created_by text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT skill_files_skill_path_unique UNIQUE (skill_id, path)
);
