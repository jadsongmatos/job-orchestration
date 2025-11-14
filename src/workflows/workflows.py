# workflows.py
from __future__ import annotations

from dataclasses import asdict
from datetime import timedelta
from typing import Optional

from temporalio import workflow
from temporalio.common import RetryPolicy

# Import "pass-through" p/ evitar problemas de sandbox do Temporal
with workflow.unsafe.imports_passed_through():
    from ..models.models import JobInput, JobState
    from ..activities.activities import process_job


@workflow.defn
class JobWorkflow:
    """Workflow que orquestra um job assíncrono."""

    def __init__(self) -> None:
        self._state: Optional[JobState] = None

    @workflow.run
    async def run(self, job: JobInput) -> JobState:
        """
        Fluxo:
        - Marca status CREATED
        - Chama activity process_job (PROCESSING)
        - Atualiza p/ DONE ou ERROR
        """
        # Estado inicial
        self._state = JobState(
            job_id=job.job_id,
            type=job.type,
            payload=job.payload,
            status="CREATED",
        )

        try:
            # Atualiza para PROCESSING antes de chamar a activity
            self._state.status = "PROCESSING"

            result = await workflow.execute_activity(
                process_job,
                job,
                start_to_close_timeout=timedelta(seconds=60),
                heartbeat_timeout=timedelta(seconds=10),
                retry_policy=RetryPolicy(
                    initial_interval=timedelta(seconds=1),
                    backoff_coefficient=2.0,
                    maximum_interval=timedelta(seconds=30),
                    maximum_attempts=5,
                    # Exemplo de erro que não deve ser retry
                    # non_retryable_error_types=["ValidationError"]
                ),
            )

            self._state.status = "DONE"
            self._state.result = result
        except Exception as exc:
            # Se der erro, marca ERROR e propaga a exceção se você quiser
            self._state.status = "ERROR"
            self._state.error = str(exc)
            raise
        finally:
            # Opcional: atualizar detalhes visíveis na UI
            workflow.set_current_details(f"Job {self._state.job_id} - {self._state.status}")

        return self._state

    @workflow.query
    def get_state(self) -> dict:
        """
        Query para o cliente consultar o estado atual do job.
        Queries não podem mutar o estado do workflow.
        """
        if self._state is None:
            # Se o workflow ainda está inicializando
            return {"status": "UNKNOWN"}
        return self._state.to_dict()

    @workflow.query
    def get_status(self) -> str:
        """Query mais leve só para o status."""
        return self._state.status if self._state else "UNKNOWN"