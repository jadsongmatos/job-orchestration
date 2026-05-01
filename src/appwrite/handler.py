import os
import time
from datetime import datetime, timedelta, timezone

from .database import SessionLocal
from .idempotency import execute_with_idempotency
from .models import Job

LOCK_DURATION_SECONDS = 120


def claim_next_job(db) -> Job | None:
    now = datetime.now(timezone.utc)
    locked_until = now + timedelta(seconds=LOCK_DURATION_SECONDS)

    result = db.execute(
        """
        UPDATE jobs
        SET status = 'PROCESSING',
            attempts = attempts + 1,
            locked_until = :locked_until,
            updated_at = :now
        WHERE id = (
            SELECT id FROM jobs
            WHERE status = 'PENDING'
              AND (locked_until IS NULL OR locked_until < :now)
              AND attempts < max_attempts
            ORDER BY created_at
            FOR UPDATE SKIP LOCKED
            LIMIT 1
        )
        RETURNING id, external_id, type, payload, status, result, error,
                  attempts, max_attempts, locked_until, created_at, updated_at
        """,
        {"now": now, "locked_until": locked_until},
    ).fetchone()

    if result is None:
        return None

    db.commit()
    job = db.query(Job).filter(Job.id == result[0]).first()
    return job


def mark_done(db, job: Job, result: dict) -> None:
    job.status = "DONE"
    job.result = result
    job.locked_until = None
    job.updated_at = datetime.now(timezone.utc)
    db.commit()


def mark_error(db, job: Job, error: str) -> None:
    if job.attempts >= job.max_attempts:
        job.status = "ERROR"
        job.error = error
        job.locked_until = None
    else:
        job.status = "PENDING"
        job.locked_until = None
        job.error = error
    job.updated_at = datetime.now(timezone.utc)
    db.commit()


def perform_external_job_effect(job: Job) -> dict:
    time.sleep(0.1)
    return {"status": "executed", "job_id": job.id, "effect_applied": True}


def process_job(job: Job) -> dict:
    db = SessionLocal()
    try:
        result = execute_with_idempotency(
            db,
            job_id=job.id,
            effect_type="job_processing",
            effect_func=perform_external_job_effect,
            job=job,
        )
        mark_done(db, job, result)
        return result
    except Exception as exc:
        mark_error(db, job, str(exc))
        raise
    finally:
        db.close()


def main() -> dict:
    db = SessionLocal()
    try:
        job = claim_next_job(db)
        if job is None:
            return {"status": "no_jobs"}
    finally:
        db.close()

    if job is None:
        return {"status": "no_jobs"}

    try:
        result = process_job(job)
        return {"status": "done", "job_id": job.id, "result": result}
    except Exception as exc:
        return {"status": "error", "job_id": job.id, "error": str(exc)}


if __name__ == "__main__":
    print(main())
