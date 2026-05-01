# AGENTS.md — effusis

## Project status

`job-orchestration/` has migrated from Temporal to a **Supabase Edge + Appwrite + PostgreSQL** architecture with a **Rust WASM validation layer**. The Temporal code has been removed — git history has the old code if needed.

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
                              re-enqueues stuck PENDING / expired PROCESSING
```

- **No long-running worker.** Appwrite is stateless — every crash-safety guarantee comes from `locked_until` + sweep, not from process memory.
- **Validation is non-Turing-complete.** Rego policies (Datalog) guarantee termination. Policies live in `.rego` files, are embedded into the WASM binary at compile time via `include_str!`, and cannot be modified at runtime.
- **Edge Functions are V8 isolates.** No native binaries. Rust must compile to `wasm32-unknown-unknown` via `wasm-pack`.

## Build pipeline (Rust WASM → Edge Function)

1. `cd src/validator && wasm-pack build --target web`
2. Output in `src/validator/pkg/` — Edge Function imports from `../validator/pkg/job_validator.js`
3. Deno calls `validate(payload_json_string)` — returns `{ "status": "valid" }` or `{ "status": "invalid", "errors": [...] }`
4. Rego policy files (`.rego`) are embedded at Rust compile time — no separate policy files in runtime

## Directory structure

```
src/
├── validator/            Rust WASM crate (Cargo.toml, src/lib.rs, policies/job.rego)
├── edge-function/        Supabase Edge Function (Deno/TypeScript, index.ts)
├── appwrite/             Job processor + sweep (Python)
│   ├── handler.py        Claims and processes jobs
│   ├── sweep.py          Recovers stuck jobs every 60s
│   ├── idempotency.py    SHA-256 keyed idempotency (ported from Temporal v1)
│   ├── database.py       SQLAlchemy connection pool
│   ├── models.py         Job + IdempotencyRecord ORM models
│   ├── Dockerfile
│   ├── Dockerfile.sweep
│   └── requirements.txt
└── db/migrations/        SQL schema (auto-run by docker-entrypoint-initdb.d)
deployments/
└── docker-compose.yml    Postgres + Appwrite handler + sweep (no Temporal)
```

## Job state machine

```
PENDING → PROCESSING → DONE
  ↑          │
  └──────────┘  (locked_until expired — container killed)
                 → ERROR (when attempts = max_attempts)
```

Client idempotency: `INSERT ... ON CONFLICT (external_id) DO NOTHING`.

## Environment variables

| Variable | Default | Used by |
|---|---|---|
| `DB_HOST` | `localhost` | Edge Function, Appwrite |
| `DB_PORT` | `5432` | Edge Function, Appwrite |
| `DB_USER` | `postgres` | Edge Function, Appwrite |
| `DB_PASSWORD` | — | Edge Function, Appwrite |
| `DB_NAME` | `postgres` | Edge Function, Appwrite |
| `APPWRITE_WEBHOOK_URL` | — | Edge Function |

## Key constraints

- **`guia.md`** at repo root describes the original SonataFlow/Quarkus architecture — **historical only**, do not treat it as current.
- The `regorus` crate must be used with `default-features = false` to disable any HTTP resolver that could allow remote `$ref` and break the termination guarantee.
- The Edge Function must persist to DB **before** responding 202 and **before** firing the Appwrite webhook. If the webhook fails, the job is still in the DB and the sweep recovers it.
- `SELECT FOR UPDATE SKIP LOCKED` is the only safe way to claim a job — no application-level locking.
- `locked_until` timeout is 120s (2 minutes). `max_attempts` default is 5 — same values as the Temporal `RetryPolicy` from v1.
