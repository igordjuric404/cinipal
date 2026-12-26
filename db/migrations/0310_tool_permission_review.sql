-- M03-10: the review that must precede Always allow on a write action (REQ-VIS-164).
ALTER TABLE tool_policy
    ADD COLUMN IF NOT EXISTS reviewed_by text,
    ADD COLUMN IF NOT EXISTS reviewed_at timestamptz;
