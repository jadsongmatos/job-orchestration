# Temporal-based Job Orchestration System

Production-ready asynchronous job orchestration system using Temporal, PostgreSQL, and Python with strong consistency guarantees.

## Architecture

- **Temporal Server**: Central orchestration service
- **PostgreSQL**: Persistence for Temporal workflow state 
- **Worker Service**: Python service that processes jobs using Temporal SDK
- **Client Interface**: Python interface for job creation and status queries

## Production Features

### Strong Consistency
- **Workflow as Source of Truth**: The workflow state is the authoritative source of job status
- **Query Consistency**: Queries return the most recent state after all pending events are applied
- **No Eventual Consistency**: No separate data store for job state that could fall out of sync

### Durability & Resilience
- **Explicit Retry Policies**: Workflows define retry behavior with exponential backoff
- **Activity Heartbeats**: Detect failed workers and enable progress tracking
- **Idempotency Protection**: External effects are protected against duplicate execution
- **Production-Grade Configuration**: PostgreSQL configured with durability settings

## Directory Structure

```
job-orchestration/
├── src/                      # Source code
│   ├── activities/          # Activity definitions
│   ├── workflows/           # Workflow definitions
│   ├── models/              # Data models
│   ├── utils/               # Utility functions
│   ├── worker/              # Worker implementation
│   └── client/              # Client interface
├── config/                  # Temporal configuration
├── deployments/             # Production deployment
└── requirements.txt         # Dependencies
```

## Deployment

1. Deploy the services:
   ```bash
   docker compose -f deployments/docker-compose.yml up -d
   ```

2. The system is now ready to accept jobs via the client interface.

## Usage

### Submit a Job
```bash
cd src/client
python start_job.py
```

### Check Job Status
```bash
cd src/client
python get_job_state.py
```

### Programmatic Usage
```python
from src.client.start_job import start_job
from src.client.get_job_state import get_job_state
import asyncio

# Start a job
await start_job('job-id', 'job-type', {'param': 'value'})

# Check status
await get_job_state('job-id')
```

## Production Configuration

### Services
- Temporal Server with production-grade settings
- PostgreSQL with synchronous commit and fsync for durability
- Worker service with restart policies
- Temporal UI for monitoring (optional)

### Security Considerations
- Network restrictions between services
- Proper resource limits and monitoring
- Regular backup procedures for PostgreSQL

## Components

- `src/models/models.py`: Job input/output models
- `src/workflows/workflows.py`: JobWorkflow definition with retry policies
- `src/activities/activities.py`: Job processing logic with heartbeats and idempotency
- `src/utils/idempotency.py`: Idempotency utilities for external effects
- `src/worker/main.py`: Production worker implementation
- `deployments/docker-compose.yml`: Production service orchestration
- `config/development-sql.yaml`: Temporal dynamic configuration