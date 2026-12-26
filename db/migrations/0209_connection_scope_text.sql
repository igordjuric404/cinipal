-- M02-09: the exact scope or role a connection needs, written by its plugin (REQ-DEP-221).
ALTER TABLE connections ADD COLUMN IF NOT EXISTS scope_text text NOT NULL DEFAULT '';
