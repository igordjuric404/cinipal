ALTER TABLE evidence
    ALTER COLUMN result_sha256 DROP NOT NULL,
    ADD COLUMN refused boolean NOT NULL DEFAULT false,
    ADD CONSTRAINT evidence_refusal_no_result_hash CHECK (
        NOT refused OR (result_sha256 IS NULL AND result_hash = '')
    );
