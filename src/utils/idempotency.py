"""
Módulo para garantir idempotência em efeitos externos.
"""
from typing import Any, Dict
import json
import hashlib

# Em um sistema real, isso estaria em um banco de dados ou Redis
# Armazenando os job_ids que já tiveram seus efeitos aplicados
_idempotency_store = set()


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


def check_idempotency(key: str) -> bool:
    """
    Verifica se uma operação com esta chave já foi executada.
    
    Args:
        key: Chave de idempotência gerada
    
    Returns:
        bool: True se já foi executada, False caso contrário
    """
    return key in _idempotency_store


def record_idempotency(key: str) -> None:
    """
    Registra que uma operação com esta chave foi executada.
    
    Args:
        key: Chave de idempotência para registrar
    """
    _idempotency_store.add(key)


def execute_with_idempotency(job_id: str, effect_type: str, 
                           effect_func, *args, **kwargs) -> Any:
    """
    Executa uma função de efeito externo com garantia de idempotência.
    
    Args:
        job_id: ID do job
        effect_type: Tipo do efeito externo
        effect_func: Função que executa o efeito externo
        *args, **kwargs: Argumentos para a função de efeito
    
    Returns:
        Resultado da função de efeito ou o resultado prévio se já executada
    """
    # Gerar chave de idempotência
    key = generate_idempotency_key(job_id, effect_type, kwargs.get('payload', {}))
    
    # Verificar se já foi executada
    if check_idempotency(key):
        # Em um sistema real, poderíamos retornar o resultado anterior armazenado
        return {"status": "already_executed", "key": key}
    
    # Executar a função de efeito
    result = effect_func(*args, **kwargs)
    
    # Registrar que foi executada
    record_idempotency(key)
    
    return result