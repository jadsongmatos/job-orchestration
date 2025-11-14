"""
Database models for the job orchestration system.
"""
from sqlalchemy import Column, String, Text, DateTime, JSON
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime

Base = declarative_base()


class IdempotencyRecord(Base):
    """
    Model for storing idempotency keys and their results.
    """
    __tablename__ = 'idempotency_records'

    idempotency_key = Column(String(64), primary_key=True, index=True)  # SHA-256 hash
    job_id = Column(String(256), nullable=False, index=True)
    effect_type = Column(String(100), nullable=False)
    payload = Column(JSON, nullable=True)  # Store the original payload
    result = Column(JSON, nullable=True)  # Store the result of the operation
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)