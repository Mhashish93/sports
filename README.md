# Sports

Sports team scheduling: **FastAPI** API + **Postgres**, **Supabase** auth, **Vite/React** SPA, and a **voice → Gemini → event** pipeline over **Redis Streams** (separate **AI wrapper** and **output worker** processes).

**Repository:** [github.com/Mhashish93/sports](https://github.com/Mhashish93/sports)

---

## How the pieces fit together

| Piece | Code / command | Role |
|--------|------------------|------|
| **Backend** | `app/`, `uvicorn app.main:app` | REST API, JWT auth, uploads voice blobs, enqueues **`ai:input`**, CRUD for teams / events / athletes / coaches / voice jobs |
| **Frontend** | `frontend/`, `npm run dev` | SPA: login/register, dashboard, scheduling UI, voice upload, admin invites |
| **AI wrapper** | `ai_wrapper/`, `python -m ai_wrapper.main` | Consumes **`ai:input`**, loads audio (local disk or S3), calls **Gemini**, publishes **`ai:output`** (success or error); retries failed jobs then DLQ |
| **Output worker** | `app/worker_output.py`, `python -m app.worker_output` | Consumes **`ai:output`**, inserts **events** idempotently, updates **voice_jobs**, sends **email** notifications |

```text
  [Browser] ──HTTPS──► FastAPI (app)
                           │
                           ├─► Postgres (events, voice_jobs, …)
                           │
                           └─► Redis XADD "ai:input"
                                      │
                    ┌─────────────────┴─────────────────┐
                    ▼                                   ▼
            ai_wrapper.main                    (optional: same Redis)
            reads ai:input                     app.worker_output
            Gemini / errors                  reads ai:output
                    │                                   │
                    └──────── Redis XADD "ai:output" ───┘
```

Default stream names (override with env if needed): **`ai:input`**, **`ai:output`**, dead-letter **`ai:input:dlq`**.

---

## Prerequisites

- **Python 3.11+** (repo `pyproject.toml`; Compose workers use 3.12 image)
- **Node 20+** (frontend)
- **Docker** — Postgres, Redis, Mailpit (`docker-compose.yml`)

---

## Backend (`app/`)

- **Stack:** FastAPI, SQLAlchemy 2 async + **asyncpg**, Alembic, Pydantic Settings, PyJWT (JWKS / HS256), **redis** client for streams, **google-genai** (types shared with wrapper), optional **boto3** for S3 voice storage.
- **Entry:** `app/main.py` — mounts routers under `/api/v1/…`.
- **Config:** `.env` from repo root; see **`.env.example`** (`DATABASE_URL`, `REDIS_URL`, Supabase/Gemini/AWS/SMTP, stream names, voice limits, etc.).
- **Migrations:** `alembic/` — run `alembic upgrade head`.
- **Seed:** `python -m app.seed` — demo coaches, teams, athletes (destructive reset of seed-related data; read script output for admin email hints).
- **Run API locally:**

  ```bash
  pip install -e .
  alembic upgrade head
  python -m app.seed   # optional
  uvicorn app.main:app --reload
  ```

- **Health / docs:** `GET /health`, `GET /health/db`, OpenAPI at **`http://127.0.0.1:8000/docs`**.

Protected routes expect **`Authorization: Bearer <Supabase access_token>`**. Link `persons.auth_subject` to the JWT `sub` (auto-link when a `person` row exists for the JWT email and email is verified).

---

## Frontend (`frontend/`)

- **Stack:** React 18, TypeScript, Vite, React Router, Supabase JS client.
- **Env:** copy **`frontend/.env.example`** → **`frontend/.env`**. Set **`VITE_SUPABASE_URL`** and **`VITE_SUPABASE_ANON_KEY`**. By default Vite proxies **`/api`** to `http://127.0.0.1:8000`; set **`VITE_API_BASE_URL`** to call a remote API instead.
- **Run:**

  ```bash
  cd frontend
  npm install
  npm run dev
  ```

- **Main areas:** auth (login/register), coach dashboard, **teams**, **events**, **athletes**, **coaches**, **voice** memos (upload + job status), **admin invites** (platform admin). The SPA attaches the Supabase session token to API requests.

---

## AI wrapper (`ai_wrapper/`)

- **Run (repo root, after `pip install -e .`):** `python -m ai_wrapper.main`
- **Behavior:** Redis consumer group on **`REDIS_STREAM_AI_INPUT`** (default `ai:input`). For each message: resolve voice file from **`bucket` + `object_key`** (local **`var/voice_uploads`** tree or S3 when `VOICE_S3_BUCKET` matches), run **`extract_voice_to_output_payload`** in `gemini_client.py` (Gemini structured JSON → event fields). Publishes one JSON payload per job to **`REDIS_STREAM_AI_OUTPUT`** (default `ai:output`).
- **API key:** `GEMINI_API_KEY` or `GOOGLE_API_KEY` (see `Settings.resolved_gemini_api_key`). Without a key, dev mode may emit **stub** placeholder events when `GEMINI_ALLOW_STUB_WITHOUT_KEY` is true — run only one consumer with a real key in production.
- **Failures:** error payloads on `ai:output`; same input message can be **re-queued** to `ai:input` up to **3** attempts, then an envelope goes to **`REDIS_STREAM_AI_INPUT_DLQ`** (default `ai:input:dlq`). See logs for `job_id`, `error_code`, and `message`.
- **Compose:** service **`ai-wrapper`** under profile **`workers`** (`docker compose --profile workers up -d`).

---

## Output worker (`app/worker_output.py`)

- **Run:** `python -m app.worker_output` (repo root, same `.env` / `DATABASE_URL` / `REDIS_URL` as the API).
- **Behavior:** Consumer group on **`REDIS_STREAM_AI_OUTPUT`** (default `ai:output`). **`status: success`** → idempotent **Event** insert (by `idempotency_key`), mark **voice job** completed, notify players by email. **`status: error`** → match **voice job** by `idempotency_key` vs `object_key`, set status **failed**, **append** `last_error` from `error_code` + `message`.
- **Important:** If this process is not running, the API and **ai_wrapper** logs can look healthy while **`voice_jobs.last_error`** / UI do not update from the latest `ai:output` message.
- **Compose:** service **`worker-output`** under profile **`workers`**.

---

## End-to-end: voice → event

1. **Infra:** `docker compose up -d` (Postgres, Redis, Mailpit).
2. **`.env`:** `DATABASE_URL`, `REDIS_URL`, Supabase JWT settings, **`GEMINI_API_KEY`**, and (if using S3) **`VOICE_S3_BUCKET`** + AWS credentials — **same values** for API, **ai_wrapper**, and **worker_output** (or use Compose `env_file` + overridden URLs like in `docker-compose.yml`).
3. **Processes:** API + **`python -m ai_wrapper.main`** + **`python -m app.worker_output`** (or Compose **`--profile workers`**).
4. **App:** coach uploads audio from **Voice** page → API stores blob and enqueues **`ai:input`** → wrapper runs Gemini → **`ai:output`** → output worker creates **Event** and emails athletes.

---

## Docker Compose

| Service | Ports / notes |
|---------|----------------|
| `postgres` | `5432`, DB `sport_db`, user `sport_user` |
| `redis` | `6379` |
| `mailpit` | UI `8025`, SMTP `1025` |
| `worker-output` | profile **`workers`** — installs package and runs `python -m app.worker_output` |
| `ai-wrapper` | profile **`workers`** — runs `python -m ai_wrapper.main` |

---

## Postman

Import **`postman/Sports-Scheduling-API.postman_collection.json`**. Configure collection variables for Supabase access tokens (seeded coaches), then run health and coach flows.

---

## Platform admin & invites

- After **`python -m app.seed`**, a platform admin **person** exists (see seed console output).
- **`python -m app.set_platform_admin you@example.com`** sets `is_platform_admin` without re-seeding.
- Invites: admin/coach creates token → invitee registers with **`/register?invite=…`** → **`POST /api/v1/invites/redeem`**.

---

## License

Private / assessment use unless otherwise stated by the authors.
