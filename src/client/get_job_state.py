from __future__ import annotations

import asyncio

from temporalio.client import Client

import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..'))

from src.workflows.workflows import JobWorkflow


async def get_job_state(job_id: str) -> None:
    client = await Client.connect("localhost:7233", namespace="default")

    # Handle tipado para o workflow
    handle = client.get_workflow_handle_for(JobWorkflow.run, job_id)

    # Usa a query definida no workflow
    state = await handle.query(JobWorkflow.get_state)
    print("Estado do job:", state)


async def get_job_status(job_id: str) -> None:
    client = await Client.connect("localhost:7233", namespace="default")
    handle = client.get_workflow_handle_for(JobWorkflow.run, job_id)
    status = await handle.query(JobWorkflow.get_status)
    print("Status do job:", status)


if __name__ == "__main__":
    asyncio.run(get_job_state("job-123"))