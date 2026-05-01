import { Pool } from "https://deno.land/x/postgres@v0.17.0/mod.ts";
import { validate } from "../validator/pkg/job_validator.js";

const pool = new Pool(
  {
    database: Deno.env.get("DB_NAME") ?? "postgres",
    hostname: Deno.env.get("DB_HOST") ?? "localhost",
    user: Deno.env.get("DB_USER") ?? "postgres",
    port: parseInt(Deno.env.get("DB_PORT") ?? "5432"),
    password: Deno.env.get("DB_PASSWORD") ?? "",
  },
  3,
);

const APPWRITE_WEBHOOK_URL = Deno.env.get("APPWRITE_WEBHOOK_URL") ?? "";

Deno.serve(async (req: Request) => {
  if (req.method !== "POST") {
    return json({ error: "method not allowed" }, 405);
  }

  let body: Record<string, unknown>;
  try {
    body = await req.json();
  } catch {
    return json({ error: "invalid json" }, 400);
  }

  const validation = validate(JSON.stringify(body));
  const result = JSON.parse(validation);

  if (result.status === "invalid") {
    return json({ error: "validation failed", details: result.errors }, 422);
  }

  const externalId = body.external_id as string;
  const type = body.type as string;
  const payload = body.payload ?? {};

  const conn = await pool.connect();
  try {
    await conn.queryObject`
      INSERT INTO jobs (external_id, type, payload, status)
      VALUES (${externalId}, ${type}, ${JSON.stringify(payload)}, 'PENDING')
      ON CONFLICT (external_id) DO NOTHING
    `;

    const row = await conn.queryObject<{
      id: string;
      status: string;
    }>`
      SELECT id, status FROM jobs WHERE external_id = ${externalId}
    `;

    const job = row.rows[0];

    fireAndForget(APPWRITE_WEBHOOK_URL, { job_id: job.id });

    return json(
      { id: job.id, external_id: externalId, status: job.status },
      202,
    );
  } catch (err) {
    console.error("db error:", err);
    return json({ error: "internal error" }, 500);
  } finally {
    conn.release();
  }
});

function json(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function fireAndForget(url: string, payload: Record<string, unknown>) {
  if (!url) return;
  fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  }).catch((err) => console.error("webhook fire-and-forget failed:", err));
}
