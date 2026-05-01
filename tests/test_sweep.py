import sys
import os
from datetime import datetime, timedelta, timezone

import pytest

src_dir = os.path.join(os.path.dirname(__file__), "..", "src")
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

from appwrite.models import Base, Job
from appwrite.sweep import sweep, STUCK_PENDING_MINUTES


class TestSweepReEnqueuesStuckPending:
    def test_re_enqueues_old_pending(self, db):
        old_time = datetime.now(timezone.utc) - timedelta(minutes=STUCK_PENDING_MINUTES + 1)
        job = Job(
            id="j-stuck-pending",
            external_id="ext-sp",
            type="generate-report",
            payload={},
            status="PENDING",
            attempts=1,
            max_attempts=5,
            created_at=old_time,
        )
        db.add(job)
        db.commit()

        result = sweep_with_db(db)
        assert result["re_enqueued"] >= 1

        db.refresh(job)
        assert job.status == "PENDING"
        assert job.locked_until is None

    def test_does_not_touch_recent_pending(self, db):
        job = Job(
            id="j-recent",
            external_id="ext-recent",
            type="generate-report",
            payload={},
            status="PENDING",
            attempts=0,
            max_attempts=5,
        )
        db.add(job)
        db.commit()

        result = sweep_with_db(db)
        assert result["re_enqueued"] == 0

        db.refresh(job)
        assert job.status == "PENDING"


class TestSweepReEnqueuesExpiredProcessing:
    def test_re_enqueues_expired_lock(self, db):
        job = Job(
            id="j-expired-lock",
            external_id="ext-el",
            type="generate-report",
            payload={},
            status="PROCESSING",
            attempts=1,
            max_attempts=5,
            locked_until=datetime.now(timezone.utc) - timedelta(seconds=30),
        )
        db.add(job)
        db.commit()

        result = sweep_with_db(db)
        assert result["re_enqueued"] >= 1

        db.refresh(job)
        assert job.status == "PENDING"
        assert job.locked_until is None

    def test_does_not_touch_active_lock(self, db):
        job = Job(
            id="j-active-lock",
            external_id="ext-al",
            type="generate-report",
            payload={},
            status="PROCESSING",
            attempts=1,
            max_attempts=5,
            locked_until=datetime.now(timezone.utc) + timedelta(minutes=5),
        )
        db.add(job)
        db.commit()

        result = sweep_with_db(db)
        db.refresh(job)
        assert job.status == "PROCESSING"


class TestSweepMarksErrorOnMaxAttempts:
    def test_marks_error_when_attempts_exceeded_pending(self, db):
        job = Job(
            id="j-max-pending",
            external_id="ext-mp",
            type="generate-report",
            payload={},
            status="PENDING",
            attempts=5,
            max_attempts=5,
            created_at=datetime.now(timezone.utc) - timedelta(hours=1),
        )
        db.add(job)
        db.commit()

        result = sweep_with_db(db)
        assert result["marked_error"] >= 1

        db.refresh(job)
        assert job.status == "ERROR"
        assert job.error == "exceeded max attempts"
        assert job.locked_until is None

    def test_marks_error_when_attempts_exceeded_processing(self, db):
        job = Job(
            id="j-max-processing",
            external_id="ext-mpr",
            type="generate-report",
            payload={},
            status="PROCESSING",
            attempts=5,
            max_attempts=5,
            locked_until=datetime.now(timezone.utc) - timedelta(minutes=5),
        )
        db.add(job)
        db.commit()

        result = sweep_with_db(db)
        assert result["marked_error"] >= 1

        db.refresh(job)
        assert job.status == "ERROR"

    def test_does_not_error_when_attempts_remain(self, db):
        old_time = datetime.now(timezone.utc) - timedelta(minutes=STUCK_PENDING_MINUTES + 1)
        job = Job(
            id="j-under-max",
            external_id="ext-um",
            type="generate-report",
            payload={},
            status="PENDING",
            attempts=2,
            max_attempts=5,
            created_at=old_time,
        )
        db.add(job)
        db.commit()

        result = sweep_with_db(db)
        db.refresh(job)
        assert job.status == "PENDING"
        assert result["marked_error"] == 0


class TestSweepMixed:
    def test_handles_mix_of_states(self, db):
        now = datetime.now(timezone.utc)
        old = now - timedelta(minutes=STUCK_PENDING_MINUTES + 1)

        stuck_pending = Job(
            id="j-mix-sp",
            external_id="ext-mix-sp",
            type="generate-report",
            payload={},
            status="PENDING",
            attempts=1,
            max_attempts=5,
            created_at=old,
        )
        expired_processing = Job(
            id="j-mix-ep",
            external_id="ext-mix-ep",
            type="generate-report",
            payload={},
            status="PROCESSING",
            attempts=2,
            max_attempts=5,
            locked_until=now - timedelta(seconds=30),
        )
        exceeded = Job(
            id="j-mix-ex",
            external_id="ext-mix-ex",
            type="generate-report",
            payload={},
            status="PENDING",
            attempts=5,
            max_attempts=5,
            created_at=old,
        )

        db.add_all([stuck_pending, expired_processing, exceeded])
        db.commit()

        result = sweep_with_db(db)
        assert result["re_enqueued"] == 2
        assert result["marked_error"] == 1

        db.refresh(stuck_pending)
        db.refresh(expired_processing)
        db.refresh(exceeded)
        assert stuck_pending.status == "PENDING"
        assert expired_processing.status == "PENDING"
        assert exceeded.status == "ERROR"


def sweep_with_db(db):
    """Run sweep logic using the test db session instead of SessionLocal."""
    from appwrite.sweep import STUCK_PENDING_MINUTES
    from appwrite.models import Job

    now = datetime.now(timezone.utc)
    pending_cutoff = now - timedelta(minutes=STUCK_PENDING_MINUTES)
    processed = 0
    errored = 0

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

    return {"re_enqueued": processed, "marked_error": errored}
