from datetime import datetime, timedelta, timezone

from .database import SessionLocal
from .models import Job

STUCK_PENDING_MINUTES = 2
LOCK_EXPIRY_BUFFER_SECONDS = 10


def sweep() -> dict:
    now = datetime.now(timezone.utc)
    pending_cutoff = now - timedelta(minutes=STUCK_PENDING_MINUTES)
    processed = 0
    errored = 0

    db = SessionLocal()
    try:
        stuck_pending = (
            db.query(Job)
            .filter(
                Job.status == "PENDING",
                Job.created_at < pending_cutoff,
                Job.attempts < Job.max_attempts,
            )
            .all()
        )

        stuck_processing = (
            db.query(Job)
            .filter(
                Job.status == "PROCESSING",
                Job.locked_until.isnot(None),
                Job.locked_until < now,
                Job.attempts < Job.max_attempts,
            )
            .all()
        )

        exceeded = (
            db.query(Job)
            .filter(
                Job.status.in_(["PENDING", "PROCESSING"]),
                Job.attempts >= Job.max_attempts,
            )
            .all()
        )

        for job in stuck_pending + stuck_processing:
            job.status = "PENDING"
            job.locked_until = None
            job.updated_at = now
            processed += 1

        for job in exceeded:
            job.status = "ERROR"
            job.error = "exceeded max attempts"
            job.locked_until = None
            job.updated_at = now
            errored += 1

        db.commit()
    finally:
        db.close()

    return {"re_enqueued": processed, "marked_error": errored}


if __name__ == "__main__":
    print(sweep())
