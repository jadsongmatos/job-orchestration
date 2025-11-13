# models.py
from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import Any, Dict, Optional


@dataclass
class JobInput:
    job_id: str
    type: str
    payload: Dict[str, Any]


@dataclass
class JobState:
    job_id: str
    type: str
    payload: Dict[str, Any]
    status: str
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)