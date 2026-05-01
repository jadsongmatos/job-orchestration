import sys
import os
import pytest

src_dir = os.path.join(os.path.dirname(__file__), "..", "src")
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

from appwrite.idempotency import (
    generate_idempotency_key,
    check_idempotency,
    record_idempotency,
    get_idempotency_result,
    execute_with_idempotency,
)
from appwrite.models import IdempotencyRecord


class TestGenerateIdempotencyKey:
    def test_basic_key(self):
        key = generate_idempotency_key("job-1", "email")
        assert len(key) == 64
        assert key == generate_idempotency_key("job-1", "email")

    def test_different_effect_types(self):
        k1 = generate_idempotency_key("job-1", "email")
        k2 = generate_idempotency_key("job-1", "payment")
        assert k1 != k2

    def test_different_job_ids(self):
        k1 = generate_idempotency_key("job-1", "email")
        k2 = generate_idempotency_key("job-2", "email")
        assert k1 != k2

    def test_with_payload(self):
        k1 = generate_idempotency_key("job-1", "email", {"to": "a@b.com"})
        k2 = generate_idempotency_key("job-1", "email", {"to": "c@d.com"})
        assert k1 != k2

    def test_payload_order_invariant(self):
        k1 = generate_idempotency_key("job-1", "email", {"a": 1, "b": 2})
        k2 = generate_idempotency_key("job-1", "email", {"b": 2, "a": 1})
        assert k1 == k2

    def test_no_payload_same_as_none(self):
        k1 = generate_idempotency_key("job-1", "email")
        k2 = generate_idempotency_key("job-1", "email", None)
        assert k1 == k2


class TestCheckIdempotency:
    def test_not_exists(self, db):
        assert check_idempotency(db, "nonexistent") is False

    def test_exists_after_record(self, db):
        record_idempotency(db, "key-1", "job-1", "email", {}, {"sent": True})
        assert check_idempotency(db, "key-1") is True


class TestRecordIdempotency:
    def test_creates_record(self, db):
        record_idempotency(db, "key-1", "job-1", "email", {"to": "x"}, {"sent": True})
        record = db.query(IdempotencyRecord).filter_by(idempotency_key="key-1").first()
        assert record is not None
        assert record.job_id == "job-1"
        assert record.effect_type == "email"
        assert record.result == {"sent": True}

    def test_updates_existing(self, db):
        record_idempotency(db, "key-1", "job-1", "email", {}, {"sent": True})
        record_idempotency(db, "key-1", "job-1", "email", {}, {"sent": False})
        record = db.query(IdempotencyRecord).filter_by(idempotency_key="key-1").first()
        assert record.result == {"sent": False}


class TestGetIdempotencyResult:
    def test_returns_none_when_absent(self, db):
        assert get_idempotency_result(db, "nonexistent") is None

    def test_returns_stored_result(self, db):
        record_idempotency(db, "key-1", "job-1", "email", {}, {"sent": True})
        assert get_idempotency_result(db, "key-1") == {"sent": True}


class TestExecuteWithIdempotency:
    def test_first_execution(self, db):
        call_count = 0

        def effect():
            nonlocal call_count
            call_count += 1
            return {"done": True}

        result = execute_with_idempotency(db, "job-1", "email", effect)
        assert result == {"done": True}
        assert call_count == 1

    def test_second_execution_returns_cached(self, db):
        call_count = 0

        def effect():
            nonlocal call_count
            call_count += 1
            return {"done": True}

        execute_with_idempotency(db, "job-1", "email", effect)
        result = execute_with_idempotency(db, "job-1", "email", effect)
        assert result == {"done": True}
        assert call_count == 1

    def test_different_effect_type_executes_again(self, db):
        call_count = 0

        def effect():
            nonlocal call_count
            call_count += 1
            return {"done": True}

        execute_with_idempotency(db, "job-1", "email", effect)
        execute_with_idempotency(db, "job-1", "payment", effect)
        assert call_count == 2
