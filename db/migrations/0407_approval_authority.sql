-- M04-07: approval authority outcome and mapped approver identity on approval requests.

ALTER TABLE approval_requests
    ADD COLUMN IF NOT EXISTS approval_denied_reason text NULL,
    ADD COLUMN IF NOT EXISTS approved_by_user_id text NULL;
ALTER TABLE tools
    ADD COLUMN IF NOT EXISTS metadata jsonb NOT NULL DEFAULT '{}'::jsonb;

DO $$
BEGIN
    ALTER TABLE approval_requests
        ADD CONSTRAINT approval_requests_denial_reason_check
        CHECK (approval_denied_reason IN ('not_linked', 'bot', 'no_run_right', 'missing_action_rights'));
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;
