# activities.py
from __future__ import annotations

import asyncio
from typing import Any, Dict

from temporalio import activity

from ..models.models import JobInput
from ..utils.idempotency import execute_with_idempotency


@activity.defn
async def process_job(job: JobInput) -> Dict[str, Any]:
    """
    Aqui roda a lógica real do job.
    Pode fazer chamadas externas, IO, DB, etc.
    """
    activity.logger.info("Processando job %s do tipo %s", job.job_id, job.type)

    # Registra heartbeat para detectar falhas e permitir retomada
    activity.heartbeat({"job_id": job.job_id, "step": "start"})

    # Aplica efeito externo com idempotência garantida
    # Isso simula uma chamada a um sistema externo que deve ser idempotente
    effect_result = await execute_with_idempotency(
        job_id=job.job_id,
        effect_type="job_processing",
        effect_func=perform_external_job_effect,
        job=job
    )

    # Simula trabalho dividido em etapas com heartbeat
    total_steps = 10
    for step in range(total_steps):
        # Simula trabalho para cada etapa
        await asyncio.sleep(0.3)  # Ajustado para ser mais rápido em testes
        
        # Registra progresso a cada etapa
        activity.heartbeat({
            "job_id": job.job_id, 
            "step": f"processing_{step + 1}_of_{total_steps}",
            "progress": f"{step + 1}/{total_steps}"
        })

    # Exemplo de resultado
    return {
        "ok": True,
        "echo": job.payload,
        "processed_at": "activity_with_heartbeat",
        "external_effect": effect_result
    }


async def perform_external_job_effect(job: JobInput) -> Dict[str, Any]:
    """
    Simula uma operação de efeito externo que deve ser idempotente.
    Em um sistema real, isso poderia ser uma chamada a uma API externa,
    escrita em banco de dados externo, envio de email, etc.
    """
    # Simula uma operação que tem efeito colateral
    # Em um sistema real, esta operação seria idempotente por design
    # usando o job_id como chave de deduplicação
    import asyncio
    await asyncio.sleep(0.1)  # Simula I/O
    
    return {
        "status": "executed",
        "job_id": job.job_id,
        "effect_applied": True
    }