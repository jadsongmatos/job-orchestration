# worker/main.py
from __future__ import annotations

import asyncio
import os

from temporalio.client import Client
from temporalio.worker import Worker

from ..activities.activities import process_job
from ..workflows.workflows import JobWorkflow

TEMPORAL_TARGET = os.getenv("TEMPORAL_TARGET", "temporal:7233")
TEMPORAL_NAMESPACE = os.getenv("TEMPORAL_NAMESPACE", "default")
TEMPORAL_TASK_QUEUE = os.getenv("TEMPORAL_TASK_QUEUE", "job-task-queue")


async def main() -> None:
    # Conecta no Temporal Server (gRPC)
    client = await Client.connect(TEMPORAL_TARGET, namespace=TEMPORAL_NAMESPACE)

    # Worker que registra o workflow e a activity e fica escutando a task queue
    worker = Worker(
        client,
        task_queue=TEMPORAL_TASK_QUEUE,
        workflows=[JobWorkflow],
        activities=[process_job],
    )

    print(f"[worker] conectado em {TEMPORAL_TARGET}, namespace={TEMPORAL_NAMESPACE}")
    print(f"[worker] consumindo task queue: {TEMPORAL_TASK_QUEUE}")
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())