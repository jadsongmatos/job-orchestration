"""
Módulo para garantir idempotência em efeitos externos.
Armazena registros de idempotência no PostgreSQL usando SQLAlchemy.
"""
from typing import Any, Dict
import json
import hashlib
from sqlalchemy.orm import Session
from ..db.models import IdempotencyRecord
from ..db.database import SessionLocal


def generate_idempotency_key(job_id: str, effect_type: str, payload: Dict[str, Any] = None) -> str:
    """
    Gera uma chave de idempotência baseada no job_id, tipo de efeito e payload.
    
    Args:
        job_id: ID do job
        effect_type: Tipo do efeito externo (ex: "email", "payment", "notification")
        payload: Dados relevantes para o efeito (opcional)
    
    Returns:
        str: Chave de idempotência única
    """
    key_input = f"{job_id}:{effect_type}"
    if payload:
        # Adiciona o payload à chave para garantir que diferentes payloads
        # para o mesmo job_id sejam tratados separadamente
        key_input += ":" + json.dumps(payload, sort_keys=True)
    
    # Retorna hash para ter uma chave de tamanho fixo
    return hashlib.sha256(key_input.encode()).hexdigest()


def check_idempotency(db: Session, key: str) -> bool:
    """
    Verifica se uma operação com esta chave já foi executada.
    """
    record = db.query(IdempotencyRecord).filter(IdempotencyRecord.idempotency_key == key).first()
    return record is not None


def record_idempotency(db: Session, key: str, job_id: str, effect_type: str, payload: Dict[str, Any], result: Any) -> None:
    """
    Registra que uma operação com esta chave foi executada,
    armazenando o resultado para reaproveitar em futuras chamadas.
    """
    # Check if record already exists to avoid duplicate insertion
    existing_record = db.query(IdempotencyRecord).filter(IdempotencyRecord.idempotency_key == key).first()
    
    if existing_record:
        # Update the existing record if needed
        existing_record.result = result
    else:
        # Create a new record
        record = IdempotencyRecord(
            idempotency_key=key,
            job_id=job_id,
            effect_type=effect_type,
            payload=payload,
            result=result
        )
        db.add(record)
    
    db.commit()

def get_idempotency_result(db: Session, key: str) -> Any:
    """
    Recupera o resultado de uma operação idempotente já executada.
    """
    record = db.query(IdempotencyRecord).filter(IdempotencyRecord.idempotency_key == key).first()
    return record.result if record else None


async def execute_with_idempotency(
    job_id: str,
    effect_type: str,
    effect_func,
    *args,
    **kwargs,
) -> Any:
    """
    Executa uma função de efeito externo (assíncrona) com garantia de idempotência.

    Args:
        job_id: ID do job
        effect_type: Tipo do efeito externo
        effect_func: Função async que executa o efeito externo
        *args, **kwargs: Argumentos para a função de efeito

    Returns:
        Resultado da função de efeito ou o resultado prévio se já executada
    """
    payload = kwargs.get("payload", {})

    # Gerar chave de idempotência
    key = generate_idempotency_key(job_id, effect_type, payload)

    # Obter sessão de banco de dados
    db = SessionLocal()
    try:
        # Verificar se já foi executada
        if check_idempotency(db, key):
            return get_idempotency_result(db, key)

        # Executar a função de efeito (assumindo que é async)
        result = await effect_func(*args, **kwargs)

        # Registrar que foi executada e guardar resultado
        record_idempotency(db, key, job_id, effect_type, payload, result)

        return result
    finally:
        db.close()