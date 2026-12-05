# FTEC5510 · Duplicate Financing Detection (LLM + read-only SQL tools)

A full-stack, auditable duplicate-financing screener for a simulated Hong Kong / Singapore trade-finance
registry. Bank B receives a six-field structured commercial invoice; the backend runs a deterministic
registry baseline **and** an LLM agent with real tool calling against PostgreSQL, then records the flags,
SQL trace, verification result and human decision.

The scenario, the 12 Bank A records, the Bank B queue and the hidden receivable ledger are inherited from
`FTEC5510_Offline_Demo.html`. Two extra OCR cases (B-713, B-714) cover the interim-report failure mode.

---

## Architecture

```
Bank B invoice (6 fields)
        │
        ├── LEFT TRACK  core/baseline.py ── SHA-256 EXCT + strict PART ──► DFIN / REDU / PDNG / REGU
        │                                                     └── simulated SWIFT receipts
        │
        └── RIGHT TRACK core/llm_agent.py
                │  OpenAI-compatible Chat Completions with real tool calling (max 5 rounds)
                ├── query_records_by_amount_date ──┐
                ├── search_records_by_keyword      ├─ read-only PostgreSQL transaction,
                ├── get_record_details             │  role llm_readonly, trade_records only
                └── run_readonly_sql ──────────────┘
                │
                ├── strict JSON: candidates[] + evidence[] + contrast
                └── core/verify.py ── every id and every quoted field checked byte-for-byte
                                      └── on failure: feedback + one corrective retry
        │
        └── core/tagger.py → review_flags (baseline, llm, tool_calls, verification, decision)
                          → human release → INSERT into trade_records (Bank B)
```

### Directory

```
.
├── Makefile                      # db-*, migrate-*, seed*, backend/frontend/dev/test
├── docker-compose.yml            # dev: postgres:16-alpine only, named volume pgdata, host port 5433
├── docker-compose.prod.yml       # prod: db + backend + nginx frontend, single published port ${APP_PORT}
├── .dockerignore                 # keeps .env*, .venv, node_modules, PDFs, SWIFT spec out of images
├── .env.prod.example             # template for the git-ignored .env.prod
├── deploy/deploy.sh              # guarded one-shot production deploy (secrets + port checks, health wait)
├── docker/postgres/init/
│   └── 01_readonly_role.sql      # llm_readonly login role, default_transaction_read_only
├── backend/
│   ├── alembic.ini / alembic/    # schema migrations (env.py reads config.settings)
│   │   └── versions/0001_initial_schema.py
│   ├── Dockerfile / entrypoint.sh # prod image (python:3.12-slim, non-root) + migrate/grant/seed on start
│   ├── bootstrap.py              # pre/post-migrate steps used by entrypoint.sh
│   ├── main.py                   # FastAPI routes
│   ├── config.py                 # pydantic-settings, .env driven
│   ├── db.py                     # engine, sessions, create_all, read-only grants
│   ├── models.py                 # trade_records / applications / review_flags / ground_truth_ledger
│   ├── schemas.py                # Pydantic v2 request models
│   ├── seed.py                   # idempotent reset + seed
│   ├── seed_data.py              # 12 Bank A records, 14 applications (B-701..B-714), truth ledger
│   ├── core/
│   │   ├── normalize.py          # NFKC normalization, Decimal amounts, SHA-256 fingerprint
│   │   ├── baseline.py           # EXCT / PART, DFIN / REDU / PDNG / REGU, SWIFT receipts
│   │   ├── sql_tools.py          # tool schemas, validator, ToolSession execution trace
│   │   ├── llm_agent.py          # multi-round tool calling + corrective retry
│   │   ├── verify.py             # deterministic anti-hallucination checks
│   │   ├── tagger.py             # tag_invoice() / screen_and_persist()
│   │   └── evaluate.py           # ground-truth metrics
│   ├── tests/                    # 36 pytest checks
│   ├── requirements.txt
│   └── .env.example
└── frontend/                     # React 18 + Vite + TypeScript + Tailwind + react-router-dom 6
    ├── Dockerfile / nginx.conf   # multi-stage build → nginx:alpine, SPA fallback, /api reverse proxy
    ├── src/views/ReviewView.tsx  # queue, verdict cards, SQL trace, decision drawer
    ├── src/views/RegisterView.tsx
    ├── src/views/EvaluationView.tsx
    └── ...
```

---

## Quick start

### Prerequisites

Make sure the following are installed and running on your machine:

- **Docker Desktop** (running, with `docker compose`)
- **Python 3.10+**
- **Node.js 18+** (with `npm`)

### Fastest path (Fresh clone via Makefile)

```bash
# 1. Clone the repository and enter the project directory
git clone <your-github-repo-url>
cd <repo-directory>

# 2. Create local environment config and add your LLM API key
cp backend/.env.example backend/.env
# Open backend/.env and set LLM_API_KEY=<your-deepseek-or-openai-key>
# (Leave it empty if you only want to run the deterministic baseline)

# 3. Create backend/.venv and install both backend & frontend dependencies
make install

# 4. Start Docker PostgreSQL, create tables (Alembic), and load initial demo data
make db-up
make migrate-up
make seed

# 5. Start backend (:8000) and frontend (:5173) together (Ctrl+C stops both)
make dev
```

Once running, open **<http://localhost:5173>** in your browser (FastAPI OpenAPI docs: **<http://127.0.0.1:8000/docs>**).
To restore the initial 12 Bank A records and 14 Bank B applications at any time, run `make seed-reset` (or click **Reset** in the UI). Run `make test` to execute the backend test suite.

Run `make help` for the full bilingual target list. Every target uses `backend/.venv/bin/*`
directly, so no virtualenv activation is needed.

| Group | Targets |
|---|---|
| Database container | `db-up`, `db-down`, `db-reset` (drops the volume), `db-logs` |
| Alembic migrations | `migrate-up`, `migrate-down`, `migrate-base`, `migrate-new MSG="..."`, `migrate-current`, `migrate-history`, `migrate-stamp`, `migrate-check` |
| Seed data | `seed`, `seed-reset` |
| Run & test | `backend`, `frontend`, `dev`, `test` |

### Manual path

#### 1. PostgreSQL (Docker)

```bash
docker compose up -d
docker compose ps            # wait for "healthy"
```

The container creates database `ftec5510_trade_finance` (user `ftec`, password `ftec_dev_password`) on host
port **5433** to avoid clashing with a local Postgres. Override with `POSTGRES_PORT=5434 docker compose up -d`.

#### 2. Backend

```bash
cd backend
python3.12 -m venv .venv          # any Python 3.10+
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # add LLM_API_KEY
alembic upgrade head              # or: make migrate-up
uvicorn main:app --reload --port 8000
```

OpenAPI docs: <http://127.0.0.1:8000/docs>. The app seeds demo data on first start when the tables are
empty (`AUTO_SEED=true`). Reset at any time with `make seed-reset`, `POST /api/reset`, or the **Reset**
button in the queue.

#### 3. Frontend

```bash
cd frontend
npm install
npm run dev                       # http://localhost:5173, /api proxied to :8000
```

### Environment (`backend/.env`)

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | SQLAlchemy URL for PostgreSQL (`postgresql+psycopg://...`) |
| `LLM_READONLY_DATABASE_URL` | Optional dedicated read-only role URL used by SQL tools |
| `LLM_API_KEY` | OpenAI-compatible key. Empty ⇒ baseline-only mode, clearly labelled in the UI |
| `LLM_BASE_URL` | Default `https://api.deepseek.com`; also `https://api.openai.com/v1`, `http://localhost:11434/v1` |
| `LLM_MODEL` | Default `deepseek-flash`; DeepSeek also offers `deepseek-v4-pro` |
| `LLM_TEMPERATURE` | Default `0`; omitted when thinking mode is enabled |
| `LLM_THINKING` | `true` sends DeepSeek `extra_body {"thinking": {"type": "enabled"}}` |
| `LLM_REASONING_EFFORT` | Optional `low` / `high` / `max`, forwarded with thinking mode |
| `LLM_MAX_TOOL_ROUNDS` | Tool-call budget per screening (default 5) |
| `AUTO_SEED` | Seed on startup when the database is empty |

**Provider notes:** the default provider is the DeepSeek official API (`deepseek-flash`), and the same
code path still works with OpenAI (`gpt-4o-mini`) and Ollama's OpenAI shim. In DeepSeek thinking mode
every assistant tool-call turn is replayed with its original `reasoning_content`, which the API
requires on follow-up requests; temperature is omitted in that mode. No offline replay exists:
without a key the UI states `LLM not configured` and the LLM track is skipped.

---

## Production Deployment (Docker)

A self-contained production stack for a single Linux server that may already host other Docker
projects. It publishes **one** host port and nothing else:

```
Internet ──► :${APP_PORT} (default 8080)
                 │
          ftec5510-prod-frontend   nginx:alpine, serves dist/, proxies /api/ → backend:8000
                 │  (network ftec5510_prod_web)
          ftec5510-prod-backend    python:3.12-slim, non-root `appuser`, uvicorn :8000 (not published)
                 │  (network ftec5510_prod_data, internal: no internet)
          ftec5510-prod-db         postgres:16-alpine, volume ftec5510_prod_pgdata (not published)
```

* Project name `ftec5510-prod`, container names `ftec5510-prod-*`, networks `ftec5510_prod_*` and volume
  `ftec5510_prod_pgdata` are all distinct from the dev `docker-compose.yml` and from any other project, so
  `5432`, `5433` and `8000` on the host are never touched.
* The frontend is served **without a login prompt** (demo-friendly). Instead Nginx applies a gentle
  per-IP rate limit on `/api/` (30 requests/minute, burst 15 → HTTP 429) so a scraper cannot burn
  LLM quota, plus `server_tokens off`, `client_max_body_size 1m`, `X-Content-Type-Options`,
  `X-Frame-Options`, `Referrer-Policy`, SPA fallback for deep links and a 180 s proxy read timeout for
  batch LLM evaluation.
* On every backend start `entrypoint.sh` runs `python bootstrap.py pre-migrate` (wait for PostgreSQL,
  then `ALTER ROLE llm_readonly WITH PASSWORD …` from `LLM_READONLY_PASSWORD`, quoted with
  `psycopg.sql.Literal`), `alembic upgrade head`, `python bootstrap.py post-migrate`
  (`grant_readonly_role()` + idempotent `seed_if_empty()`), then `uvicorn` without `--reload`.
* All three services use `restart: unless-stopped`, health checks and capped JSON log files.

### 1. Prepare the server

```bash
git clone <your-github-repo-url> ftec5510 && cd ftec5510
cp .env.prod.example .env.prod
chmod 600 .env.prod            # secrets are readable by your user only
nano .env.prod                 # set APP_PORT, POSTGRES_PASSWORD, LLM_READONLY_PASSWORD, LLM_API_KEY
```

`.env.prod` is listed in `.gitignore` and `.dockerignore`; it is never committed or copied into an image.

| Variable | Purpose |
|---|---|
| `APP_PORT` | The only host port published (default `8080`). Choose one that is free on the server. |
| `POSTGRES_PASSWORD` | App database superuser password. Must not be `CHANGE_ME…` or the dev default. |
| `LLM_READONLY_PASSWORD` | Password for the `llm_readonly` role; applied with `ALTER ROLE` on every start. |
| `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, `LLM_THINKING` | Same meaning as in `backend/.env`. Empty key ⇒ baseline-only mode. |

### 2. Deploy

```bash
./deploy/deploy.sh
```

The script:

1. refuses to run if `.env.prod` is missing, still contains `CHANGE_ME`, or reuses the development
   passwords `ftec_dev_password` / `llm_readonly_pw`;
2. checks whether `APP_PORT` is already listening on the host. If another process or container owns it,
   the script exits with instructions to change `APP_PORT` in `.env.prod`. It never stops or restarts
   anything that is not part of this stack (a redeploy of this stack on its own port is allowed);
3. runs `docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build`;
4. waits for the backend and frontend health checks, then `curl`s
   `http://127.0.0.1:${APP_PORT}/api/health` and requires HTTP 200.

Open the firewall only for that port, e.g. with ufw:

```bash
sudo ufw allow 8080/tcp        # replace 8080 with your APP_PORT
```

Then open `http://<server-ip>:8080/` in a browser. No password prompt; the demo loads directly.

### 3. Day-2 operations

```bash
PROD="docker compose -p ftec5510-prod -f docker-compose.prod.yml --env-file .env.prod"
$PROD ps                              # status + health
$PROD logs -f backend                 # LLM / SQL trace logs
git pull && ./deploy/deploy.sh        # redeploy with new code (database kept)
./deploy/deploy.sh --no-build         # restart without rebuilding images
$PROD down                            # stop; keeps volume ftec5510_prod_pgdata
$PROD down -v                         # stop AND delete the production database
$PROD exec db psql -U ftec -d ftec5510_trade_finance -c '\dt'
```

Resetting demo data is the same as in dev: the **Reset** button in the UI or `POST /api/reset`.

**Rotating secrets.** Change the value in `.env.prod` and run `./deploy/deploy.sh --no-build`.
`LLM_READONLY_PASSWORD` is re-applied by `ALTER ROLE` on start. `POSTGRES_PASSWORD` is only read by the
PostgreSQL image on first initialisation; to change it later run
`$PROD exec db psql -U ftec -d ftec5510_trade_finance -c "ALTER ROLE ftec WITH PASSWORD '<new>'"` first,
then update `.env.prod` and redeploy.

### Validate the compose file locally

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod.example config
```

---

## Frontend routes

| Path | View |
|---|---|
| `/applications/:appId` | Review workspace with that case selected, e.g. `/applications/B-702` |
| `/`, `/applications` | Review workspace; redirects (`replace`) to the first open application |
| `/register` | Live registry |
| `/evaluate` | Evaluation dashboard |
| anything else | Redirects to `/applications` |

The URL is the source of truth for the selected case: a refresh keeps the `appId`, queue clicks and
new custom invoices navigate to their own URL, and an `appId` that no longer exists (after **Reset**)
falls back to the first open case with `replace: true` so the dead link is not kept in history.

---

## Database

| Table | Contents |
|---|---|
| `trade_records` | Bank A `FINANCED` history and Bank B `REGISTERED_ONLY` releases; 6 fields, normalized fields, `sha256_fingerprint`, `registered_by_application` |
| `applications` | 14 seeded applications plus custom ones; status machine `UNSCREENED / NEEDS_REVIEW / READY_TO_REGISTER / DECLINED / REGISTERED / REGISTRY_REVIEW / ALREADY_FINANCED` |
| `review_flags` | One row per screening: baseline JSONB, LLM JSONB, full `tool_calls` JSONB (tool, arguments, executed SQL, params, row count, rows, latency), verification JSONB, human decision + mandatory reason |
| `ground_truth_ledger` | Hidden `AR-*` receivable, `DN-*` delivery note, outstanding balance. Never exposed by the SQL tools or any API endpoint |

### Database-level read-only isolation

* `docker/postgres/init/01_readonly_role.sql` creates login role `llm_readonly` with
  `default_transaction_read_only = on`.
* `db.grant_readonly_role()` grants `SELECT` on `trade_records` only and revokes everything else.
* Every tool execution also issues `SET TRANSACTION READ ONLY` and `SET LOCAL statement_timeout = '5000ms'`
  and rolls back afterwards. SQL is validated by `validate_readonly_sql`: single `SELECT`/`WITH`, no
  comments or semicolons, `trade_records` as the only table, write keywords and hidden tables rejected,
  `LIMIT` capped at 20.
* `ground_truth_ledger` is read only by `core/evaluate.py`.

---

## Schema migrations (Alembic)

Schema changes are versioned under `backend/alembic/`. `alembic/env.py` reads the connection string from
`config.settings.database_url` (so `backend/.env` and the `DATABASE_URL` environment variable both work)
and binds `models.Base.metadata` for autogenerate.

| Command | Purpose |
|---|---|
| `make migrate-up` | `alembic upgrade head`, then re-applies the `llm_readonly` grants |
| `make migrate-down` | `alembic downgrade -1` |
| `make migrate-base` | `alembic downgrade base` (drops all four tables) |
| `make migrate-new MSG="add x"` | `alembic revision --autogenerate`; fails fast when `MSG` is missing |
| `make migrate-current` / `make migrate-history` | Inspect the database revision and history |
| `make migrate-stamp` | `alembic stamp head` for databases created earlier with `create_all()` |
| `make migrate-check` | Fails if `models.py` has drifted from the migration chain |

**Existing local database.** Earlier versions created the tables through `Base.metadata.create_all()` on
startup. If your `ftec5510_trade_finance` already has the four tables, run `make migrate-stamp` once so
Alembic records revision `0001` instead of trying to recreate them. From then on use `make migrate-up`.
`init_db()` still calls `create_all()` on startup, which is a no-op on migrated databases and keeps
`pytest`'s SQLite fixtures working.

**Read-only role.** Revision `0001` grants `SELECT` on `trade_records` to `llm_readonly` and revokes the
other tables when that role exists; `make migrate-up` additionally calls `db.grant_readonly_role()` so the
grants survive any later migration.

---

## Matching logic

* **EXCT** — SHA-256 over the canonical six values (`invoice_number, seller, buyer, amount, currency,
  issue_date`) is identical.
* **PART** — `Decimal` amount, currency and issue date equal, and either both parties normalize equal, or the
  normalized invoice number matches with at least one party equal.
* **Status** (official `TradeFinancingStatusCode`) — `DFIN` if an exact hit is already `FINANCED`; `REDU` if an exact hit is
  `REGISTERED_ONLY`; `PDNG` if only partial hits; otherwise `REGU`. Receipts follow the Swift Trade Financing
  Validation OpenAPI 1.0.0 schemas and are validated against the spec in `tests/test_baseline.py`.
* Normalization is NFKC + lowercase + whitespace collapse. Names are **not** stemmed, which is why the
  translated B-702, the `c/o` B-704, the `INV`/`PO` B-705 and the OCR B-713/B-714 are baseline misses.

### Cases worth demoing

| Case | What it proves |
|---|---|
| B-701 | Exact SHA-256 hit → `DFIN` / auto `ALREADY_FINANCED` |
| B-702 | Chinese↔English translation: baseline `REGU`, LLM finds A-44 and rules out A-25 |
| B-704 | `c/o` receiving role and site qualifier |
| B-705 | `INV` vs `PO` single-reference semantics |
| B-706 | One-day date drift defeats strict PART |
| B-708 → B-712 | Release B-708, then screen B-712: the new Bank B record is visible immediately |
| B-713 / B-714 | Pure OCR confusions (`1→I`, `0→O`) with a one-day drift, invisible to the baseline |

---

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/applications` | Queue |
| POST | `/api/applications` | Create a custom 6-field application (`B-715`+) |
| GET | `/api/applications/{id}` | Application + latest flag |
| POST | `/api/applications/{id}/screen` | `tag_invoice()` and persist to `review_flags` |
| POST | `/api/applications/{id}/decision` | `{action: release|stop, reason}`; release INSERTs into `trade_records` |
| POST | `/api/applications/{id}/reopen` | Reopen; a release is rolled back |
| GET | `/api/applications/{id}/export` | Full JSON audit report (no ground truth) |
| GET | `/api/records` | Live registry |
| POST | `/api/evaluate` | `{rerun_llm: bool}`; Precision / Recall / F1 / missed / false positives |
| POST | `/api/reset` | Restore the seed snapshot |
| GET | `/api/config` | LLM configured / model / read-only role |

### Evaluation semantics

Truth for an application is every registry record whose hidden `AR-*` equals the application's, is still
outstanding or `REGISTERED_ONLY`, excluding the application's own release. Metrics are computed over record
ids per case. The baseline is recomputed live. The LLM column uses the latest stored flag unless
`rerun_llm` is true; unscreened applications are shown as `unscreened` and excluded from LLM metrics.
False positives are reported separately because a shared buyer/amount must never be flagged as a duplicate.

---

## Tests

```bash
make test                          # or: cd backend && ./.venv/bin/python -m pytest -q
```

36 tests cover:

* `EXCT` exact hashing (including `29400` vs `29400.00`), strict `PART`, date drift, OCR invisibility,
  shared-buyer rejection, deterministic SWIFT receipts.
* SQL guard: `DELETE` / `UPDATE` / `INSERT` / `DROP` / `TRUNCATE`, CTE writes, multi-statement, comments,
  `ground_truth_ledger`, `applications`, `review_flags`, `information_schema`, UNION injection, `LIMIT`
  clamping and `OFFSET`.
* Anti-hallucination: valid evidence, altered `current`, altered `registered`, unknown/duplicate ids,
  contrast colliding with a candidate, empty evidence.
* LLM agent (mocked client): DeepSeek thinking-mode `reasoning_content` replay across tool rounds,
  temperature-only requests in normal mode, `first_errors` and usage accounting on the corrective retry.

---

## Troubleshooting

* **Port 5433 busy** — set `POSTGRES_PORT` and matching `DATABASE_URL`.
* **Schema not created** — run `make migrate-up` (startup also runs `create_all()`). Inspect with
  `docker compose exec db psql -U ftec -d ftec5510_trade_finance -c '\dt'`.
* **`alembic upgrade` says a table already exists** — the database predates Alembic; run `make migrate-stamp`.
* **LLM 400 on tools** — the provider/model does not support function calling or `tool_choice: "none"`.
  Switch to `gpt-4o-mini`, `deepseek-chat`, or a local tool-capable model.
* **`LLM not configured`** — set `LLM_API_KEY` in `backend/.env` and restart uvicorn.
* **Full reset** — `make db-reset` (drops the volume), then `make migrate-up && make seed`.
* **`deploy.sh` says the port is in use** — another service (e.g. the `hackathon` project) listens on
  `APP_PORT`. Change `APP_PORT` in `.env.prod`; the script never stops other containers.
* **HTTP 429 from `/api/`** — the Nginx rate limit (30 req/min per IP, burst 15) was hit. Wait a few
  seconds; tune `limit_req_zone` in `frontend/nginx.conf` if your demo really needs more.
* **504 on `/api/evaluate`** — the batch LLM run exceeded `proxy_read_timeout 180s`; raise it in
  `frontend/nginx.conf` or evaluate with `rerun_llm=false`.
