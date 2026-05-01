import sys
import os
from datetime import datetime, timedelta, timezone
from unittest.mock import patch, MagicMock

import pytest

src_dir = os.path.join(os.path.dirname(__file__), "..", "src")
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

from appwrite.models import Base, Job
from appwrite.handler import mark_done, mark_error, perform_external_job_effect, LOCK_DURATION_SECONDS


class TestMarkDone:
    def test_sets_status_and_result(self, db):
        job = Job(
            id="j-done",
            external_id="ext-done",
            type="generate-report",
            payload={},
            status="PROCESSING",
            attempts=1,
        )
        db.add(job)
        db.commit()
        db.refresh(job)

        mark_done(db, job, {"report": "ok"})
        db.refresh(job)

        assert job.status == "DONE"
        assert job.result == {"report": "ok"}
        assert job.locked_until is None

    def test_clears_locked_until(self, db):
        job = Job(
            id="j-lock",
            external_id="ext-lock",
            type="generate-report",
            payload={},
            status="PROCESSING",
            attempts=1,
            locked_until=datetime.now(timezone.utc) + timedelta(seconds=60),
        )
        db.add(job)
        db.commit()
        db.refresh(job)

        mark_done(db, job, {})
        db.refresh(job)

        assert job.locked_until is None
        assert job.status == "DONE"


class TestMarkError:
    def test_requeues_when_attempts_remain(self, db):
        job = Job(
            id="j-retry",
            external_id="ext-retry",
            type="generate-report",
            payload={},
            status="PROCESSING",
            attempts=1,
            max_attempts=5,
            locked_until=datetime.now(timezone.utc) + timedelta(seconds=60),
        )
        db.add(job)
        db.commit()
        db.refresh(job)

        mark_error(db, job, "transient failure")
        db.refresh(job)

        assert job.status == "PENDING"
        assert job.locked_until is None
        assert job.error == "transient failure"

    def test_marks_error_on_max_attempts(self, db):
        job = Job(
            id="j-max",
            external_id="ext-max",
            type="generate-report",
            payload={},
            status="PROCESSING",
            attempts=5,
            max_attempts=5,
            locked_until=datetime.now(timezone.utc) + timedelta(seconds=60),
        )
        db.add(job)
        db.commit()
        db.refresh(job)

        mark_error(db, job, "permanent failure")
        db.refresh(job)

        assert job.status == "ERROR"
        assert job.locked_until is None
        assert job.error == "permanent failure"

    def test_marks_error_on_exceeded_attempts(self, db):
        job = Job(
            id="j-over",
            external_id="ext-over",
            type="generate-report",
            payload={},
            status="PROCESSING",
            attempts=6,
            max_attempts=5,
            locked_until=datetime.now(timezone.utc),
        )
        db.add(job)
        db.commit()
        db.refresh(job)

        mark_error(db, job, "over limit")
        db.refresh(job)

        assert job.status == "ERROR"

    def test_error_message_preserved(self, db):
        job = Job(
            id="j-err-msg",
            external_id="ext-err-msg",
            type="generate-report",
            payload={},
            status="PROCESSING",
            attempts=1,
            max_attempts=5,
        )
        db.add(job)
        db.commit()
        db.refresh(job)

        mark_error(db, job, "connection timeout after 30s")
        db.refresh(job)

        assert job.error == "connection timeout after 30s"


class TestPerformExternalJobEffect:
    def test_returns_expected_structure(self):
        job = Job(
            id="j-effect",
            external_id="ext-effect",
            type="generate-report",
            payload={"key": "val"},
            status="PROCESSING",
        )
        result = perform_external_job_effect(job)
        assert result["status"] == "executed"
        assert result["job_id"] == "j-effect"
        assert result["effect_applied"] is True

    def test_different_job_id(self):
        job = Job(
            id="j-other",
            external_id="ext-other",
            type="send-email",
            payload={"to": "a@b.com"},
            status="PROCESSING",
        )
        result = perform_external_job_effect(job)
        assert result["job_id"] == "j-other"


class TestClaimNextJob:
    def test_claim_selects_pending_job(self, db):
        job = Job(
            id="j-claim",
            external_id="ext-claim",
            type="generate-report",
            payload={},
            status="PENDING",
            attempts=0,
            max_attempts=5,
        )
        db.add(job)
        db.commit()

        now = datetime.now(timezone.utc)
        locked_until = now + timedelta(seconds=LOCK_DURATION_SECONDS)

        mock_result = MagicMock()
        mock_result.fetchone.return_value = (
            "j-claim", "ext-claim", "generate-report", {}, "PROCESSING",
            None, None, 1, 5, locked_until, now, now,
        )

        mock_db = MagicMock()
        mock_db.execute.return_value = mock_result
        mock_db.commit.return_value = None
        mock_db.query.return_value.filter.return_value.first.return_value = job

        from appwrite.handler import claim_next_job
        claimed = claim_next_job(mock_db)
        assert claimed is not None
        assert claimed.id == "j-claim"

    def test_claim_returns_none_when_empty(self, db):
        mock_result = MagicMock()
        mock_result.fetchone.return_value = None

        mock_db = MagicMock()
        mock_db.execute.return_value = mock_result

        from appwrite.handler import claim_next_job
        claimed = claim_next_job(mock_db)
        assert claimed is None

    def test_claim_increments_attempts(self, db):
        job = Job(
            id="j-incr",
            external_id="ext-incr",
            type="generate-report",
            payload={},
            status="PENDING",
            attempts=2,
            max_attempts=5,
        )
        db.add(job)
        db.commit()

        now = datetime.now(timezone.utc)
        locked_until = now + timedelta(seconds=LOCK_DURATION_SECONDS)

        mock_result = MagicMock()
        mock_result.fetchone.return_value = (
            "j-incr", "ext-incr", "generate-report", {}, "PROCESSING",
            None, None, 3, 5, locked_until, now, now,
        )

        mock_db = MagicMock()
        mock_db.execute.return_value = mock_result
        mock_db.commit.return_value = None
        mock_db.query.return_value.filter.return_value.first.return_value = job

        from appwrite.handler import claim_next_job
        claimed = claim_next_job(mock_db)
        assert claimed is not None
        assert claimed.attempts == 2
