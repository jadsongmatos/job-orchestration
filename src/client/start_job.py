from __future__ import annotations

import asyncio
from typing import Any, Dict

from temporalio.client import Client
from temporalio.common import WorkflowIDConflictPolicy

import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..'))

from src.models.models import JobInput
from src.workflows.workflows import JobWorkflow


async def start_job(job_id: str, type_: str, payload: Dict[str, Any]) -> None:
    client = await Client.connect("localhost:7233", namespace="default")

    job_input = JobInput(
        job_id=job_id,
        type=type_,
        payload=payload,
    )

    # start_workflow = "fire and forget" (assíncrono)
    handle = await client.start_workflow(
        JobWorkflow.run,
        job_input,
        id=job_input.job_id,                   # chave de idempotência
        task_queue="job-task-queue",
        # Garante que chamadas repetidas com o mesmo ID
        # reutilizam o workflow existente em vez de criar outro.
        id_conflict_policy=WorkflowIDConflictPolicy.USE_EXISTING,
    )

    print(f"Workflow iniciado. workflow_id={handle.id}, run_id={handle.run_id}")


if __name__ == "__main__":
    asyncio.run(
        start_job(
            job_id="job-123",
            type_="generate-report",
            payload={"userId": "u-999", "parameters": {"foo": "bar"}},
        )
    )