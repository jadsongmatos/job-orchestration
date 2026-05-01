CREATE TABLE IF NOT EXISTS idempotency_records (
    idempotency_key CHAR(64) PRIMARY KEY,
    job_id          TEXT NOT NULL,
    effect_type     TEXT NOT NULL,
    payload         JSONB,
    result          JSONB,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_idempotency_job_id ON idempotency_records (job_id);
