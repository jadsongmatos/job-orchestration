# Job Orchestration — v2

Transactional outbox pattern with Supabase Edge Functions + Appwrite + PostgreSQL. No Temporal dependency.

## Architecture

```
Client → Supabase Edge Function (Deno)
                │
                ├── Rust WASM (regorus) — validates payload against Rego policies
                │
                └── PostgreSQL
                        ├── jobs (outbox table, locked_until for crash safety)
                        └── idempotency_records (SHA-256 key)

        Edge Function → Appwrite handler (fire-and-forget HTTP)
                              │
                              └── SELECT FOR UPDATE SKIP LOCKED → process → mark DONE
                                                                    │
                              Sweep CRON (1min) ←──────────────────┘
```

### Crash safety without a long-running worker

- **locked_until** — when the handler claims a job, it sets `locked_until = now() + 2min`. If the container is killed, the lock expires naturally.
- **Sweep CRON** — runs every 60s, re-enqueues `PENDING` jobs older than 2 minutes and `PROCESSING` jobs with expired locks.
- **Idempotency records** — SHA-256 key per external effect. If a job is reprocessed after a crash, already-applied effects return their cached result.

### Validation (non-Turing-complete)

Rust compiles to WASM (`wasm32-unknown-unknown`) via `wasm-pack`. Rego policies (Datalog) guarantee termination — no loops, no remote `$ref`. Policies are embedded at compile time via `include_str!`.

## Directory Structure

```
src/
├── validator/            Rust WASM crate (regorus + Rego policies)
│   ├── Cargo.toml
│   ├── src/lib.rs
│   └── policies/job.rego
├── edge-function/        Supabase Edge Function (Deno/TypeScript)
│   └── index.ts
├── appwrite/             Job processor + sweep (Python)
│   ├── handler.py
│   ├── sweep.py
│   ├── idempotency.py
│   ├── database.py
│   ├── models.py
│   ├── Dockerfile
│   ├── Dockerfile.sweep
│   └── requirements.txt
└── db/
    └── migrations/
        ├── 001_create_jobs.sql
        └── 002_create_idempotency_records.sql
deployments/
└── docker-compose.yml    Postgres + Appwrite handler + sweep
```

## Build & Run

### 1. Rust WASM validator

```bash
cd src/validator
rustup target add wasm32-unknown-unknown
wasm-pack build --target web
```

The output goes to `src/validator/pkg/` — the Edge Function imports from there.

### 2. Start infrastructure

```bash
docker compose -f deployments/docker-compose.yml up -d
```

This starts:
- **Postgres** on `:5432` (migrations run automatically via `docker-entrypoint-initdb.d`)
- **Appwrite handler** — processes claimed jobs
- **Appwrite sweep** — re-enqueues stuck jobs every 60s

### 3. Deploy Edge Function

```bash
supabase functions deploy job-submit
```

Or run locally:

```bash
supabase functions serve job-submit --env-file .env.local
```

### 4. Submit a job

```bash
curl -X POST http://localhost:54321/functions/v1/job-submit \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $ANON_KEY" \
  -d '{
    "external_id": "job-001",
    "type": "generate-report",
    "payload": {"userId": "u-999"}
  }'
```

Returns `202` with `{ "id": "...", "external_id": "job-001", "status": "PENDING" }`.

### 5. Check job status

```bash
psql -h localhost -U postgres -d jobdb \
  -c "SELECT id, external_id, status, attempts, locked_until FROM jobs WHERE external_id = 'job-001'"
```

## Job State Machine

```
PENDING → PROCESSING → DONE
  ↑          │
  └──────────┘  (locked_until expired — container killed)
                 → ERROR (when attempts = max_attempts)
```

## Environment Variables

| Variable | Default | Used by |
|---|---|---|
| `DB_HOST` | `localhost` | Edge Function, Appwrite |
| `DB_PORT` | `5432` | Edge Function, Appwrite |
| `DB_USER` | `postgres` | Edge Function, Appwrite |
| `DB_PASSWORD` | — | Edge Function, Appwrite |
| `DB_NAME` | `postgres` | Edge Function, Appwrite |
| `APPWRITE_WEBHOOK_URL` | — | Edge Function |

## Rego Policies

Edit `src/validator/policies/job.rego` to add validation rules. Rebuild the WASM crate after changes:

```bash
cd src/validator && wasm-pack build --target web
```

Rules are evaluated at request time — no separate policy server.

## Migrating from v1 (Temporal)

| Temporal concept | v2 equivalent |
|---|---|
| Workflow state | `jobs` table columns |
| `IdempotencyRecord` | Same table, same schema |
| `execute_with_idempotency` | Same function, ported to `src/appwrite/idempotency.py` |
| Worker long-polling | HTTP handler (`handler.py`) |
| `activity.heartbeat` | `locked_until` column + sweep |
| `RetryPolicy` values | `max_attempts` column (default 5), lock timeout 120s |
| `start_workflow` | `INSERT ... ON CONFLICT DO NOTHING` |
| `query(get_state)` | `SELECT` on `jobs` |
