-- M03-11: confirmation time for a Slack identity used to approve an action.
-- This migration predates 0406 in fresh installs, so every statement is conditional there;
-- 0406 creates the column for a fresh database. Existing databases already have the table.

ALTER TABLE IF EXISTS slack_identities
    ADD COLUMN IF NOT EXISTS slack_confirmed_at timestamptz;

DO $$
BEGIN
    IF to_regclass('public.slack_identities') IS NOT NULL THEN
        -- Explicit link codes and admin links already prove control of the Slack account.
        -- Email-domain matches stay unconfirmed until the person completes the signed-in link flow.
        UPDATE slack_identities
        SET slack_confirmed_at = linked_at
        WHERE slack_confirmed_at IS NULL
          AND linked_by IN ('explicit_link', 'admin');
    END IF;
END $$;
