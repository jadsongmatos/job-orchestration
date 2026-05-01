import hashlib
import json
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from .models import IdempotencyRecord


def generate_idempotency_key(
    job_id: str, effect_type: str, payload: Optional[Dict[str, Any]] = None
) -> str:
    key_input = f"{job_id}:{effect_type}"
    if payload:
        key_input += ":" + json.dumps(payload, sort_keys=True)
    return hashlib.sha256(key_input.encode()).hexdigest()


def check_idempotency(db: Session, key: str) -> bool:
    return (
        db.query(IdempotencyRecord)
        .filter(IdempotencyRecord.idempotency_key == key)
        .first()
        is not None
    )


def get_idempotency_result(db: Session, key: str) -> Any:
    record = (
        db.query(IdempotencyRecord)
        .filter(IdempotencyRecord.idempotency_key == key)
        .first()
    )
    return record.result if record else None


def record_idempotency(
    db: Session,
    key: str,
    job_id: str,
    effect_type: str,
    payload: Dict[str, Any],
    result: Any,
) -> None:
    existing = (
        db.query(IdempotencyRecord)
        .filter(IdempotencyRecord.idempotency_key == key)
        .first()
    )
    if existing:
        existing.result = result
    else:
        db.add(
            IdempotencyRecord(
                idempotency_key=key,
                job_id=job_id,
                effect_type=effect_type,
                payload=payload,
                result=result,
            )
        )
    db.commit()


def execute_with_idempotency(
    db: Session,
    job_id: str,
    effect_type: str,
    effect_func,
    *args,
    **kwargs,
) -> Any:
    payload = kwargs.get("payload", {})
    key = generate_idempotency_key(job_id, effect_type, payload)

    if check_idempotency(db, key):
        return get_idempotency_result(db, key)

    result = effect_func(*args, **kwargs)
    record_idempotency(db, key, job_id, effect_type, payload, result)
    return result
