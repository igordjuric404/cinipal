-- M02-06: hash of the exact action filed for approval; a run with other arguments is refused.
ALTER TABLE proposals ADD COLUMN IF NOT EXISTS args_hash text;
