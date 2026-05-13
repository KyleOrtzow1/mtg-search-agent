# Project Setup — Implementation Plan

This document captures the decisions and implementation plan for scaffolding the base project structure of `mtg-search-agent`. It is the source of truth for the initial setup pass; once implemented, ongoing developer instructions live in `README.md` and architectural details live in `ARCHITECTURE.md`.

## Goals

Stand up the polyglot monorepo skeleton so that future work can focus purely on application code:

- Reproducible installs (lockfiles on both sides)
- Fast linting/formatting on every commit
- Type checking and tests in CI
- One-command dev environment via Docker Compose
- A consistent task runner (`just`) so contributors don't memorize directory-specific commands

## Out of Scope (deferred until their respective code is written)

- SQLAlchemy models and the first migration
- FastAPI routes beyond a healthcheck
- React components beyond the Vite scaffold
- LLM prompts, Scryfall integration, OpenAI calls
- Google OAuth client registration / JWT secret generation
- Production deployment infrastructure (Dockerfiles will have a `prod` target, but no orchestration/hosting)
- CI badges, dependabot, security scanning
- Logging/observability configuration

---

## Decision Record

### Backend

| Concern | Choice |
|---|---|
| Package manager | `uv` |
| Python version | 3.12 (pinned via `.python-version`) |
| Project layout | Flat: `backend/app/`, `backend/tests/` |
| `pyproject.toml` location | Single file at `backend/pyproject.toml` |
| Linter / formatter | `ruff` (both) |
| Type checker | `pyright` (basic mode, CI only) |
| Test runner | `pytest` + `pytest-asyncio` (auto mode) |
| HTTP test client | `httpx.AsyncClient` with FastAPI `ASGITransport` |
| Database for tests | Real Postgres via `testcontainers` |
| Test isolation | Transaction rollback with SAVEPOINTs (function-scoped) |
| Config management | `pydantic-settings` (Pydantic v2) |
| OpenAI client | Single shared `AsyncOpenAI`, injected via FastAPI `Depends` |
| Migrations | Alembic, configured for async (`asyncpg`) |
| Scripts location | `backend/scripts/` (moved from repo root) |

### Frontend

| Concern | Choice |
|---|---|
| Package manager | `pnpm` |
| Node version | 22 LTS (pinned via `.nvmrc`) |
| Build tool / scaffold | Vite + React + TS (`pnpm create vite`) |
| Linter / formatter | `biome` (both) |
| Type checker | `tsc --noEmit` |
| Test runner | `vitest` |
| Component testing | `@testing-library/react` + `happy-dom` |
| E2E tests | None for v1 |
| TS strictness | `strict: true` + `noUncheckedIndexedAccess`, `noImplicitOverride`, `noFallthroughCasesInSwitch`, `noUnusedLocals`, `noUnusedParameters` |
| Type sharing with backend | Generated from Pydantic schemas via `scripts/gen_types.py` — run `just gen-types` after changing a schema |

### Repo Root

| Concern | Choice |
|---|---|
| Task runner | `justfile` (Compose/dev recipes invoke `scripts/*.sh` and require Bash; see README Requirements) |
| License | None |
| Pre-commit framework | `pre-commit` (Python framework) |
| Env file pattern | External `$WORKTREE_SECRET_ROOT/<repo>/.env` + checked-in `.env.example` |
| CI provider | GitHub Actions |
| Containerization | Docker Compose for everything in dev |
| Dockerfile structure | Multi-stage with `dev` and `prod` targets |
| Hot reload | Volume mounts + `uvicorn --reload` (backend) + Vite HMR (frontend) |

### Pre-commit Hooks

Run on every commit, fast only:

- `ruff check --fix`
- `ruff format`
- `biome check --write`
- Built-ins: `trailing-whitespace`, `end-of-file-fixer`, `check-yaml`, `check-added-large-files`, `check-merge-conflict`

**CI-only** (skipped in pre-commit to keep commits snappy):

- `pyright`
- `pytest`
- `vitest`
- `tsc --noEmit`

### CI Jobs (`.github/workflows/ci.yml`)

Seven parallel jobs, each with appropriate path filters:

1. `backend-lint` — `ruff check`, `ruff format --check`
2. `backend-typecheck` — `pyright`
3. `backend-test` — `pytest` (testcontainers spins up Postgres in-job)
4. `frontend-lint` — `biome ci`
5. `frontend-typecheck` — `tsc --noEmit`
6. `frontend-test` — `vitest run`
7. `generated-types-check` — regenerates `frontend/src/types/generated.ts` and fails if the committed file is stale

### `justfile` Targets

| Target | Purpose |
|---|---|
| `setup` | `uv sync` (in backend), `pnpm install` (in frontend), `pre-commit install` |
| `dev` | `docker compose --env-file <external-env> up --watch` (full stack) |
| `dev-backend` | `docker compose --env-file <external-env> up --watch backend` |
| `dev-frontend` | `docker compose --env-file <external-env> up --watch frontend` |
| `up` | `docker compose --env-file <external-env> up -d --wait` |
| `down` | `docker compose --env-file <external-env> down` |
| `logs` | `docker compose --env-file <external-env> logs -f` |
| `restart` | `docker compose --env-file <external-env> restart` |
| `ps` | `docker compose --env-file <external-env> ps` |
| `config` | `docker compose --env-file <external-env> config` |
| `lint` | `ruff check` + `biome check` (non-mutating) |
| `format` | `ruff format` + `biome format --write` (mutating) |
| `typecheck` | `pyright` + `tsc --noEmit` |
| `test` | `pytest` + `vitest run` |
| `check` | `lint` + `typecheck` + `test` (what CI runs locally) |
| `migrate` | `alembic upgrade head` |
| `migration "<msg>"` | `alembic revision --autogenerate -m "<msg>"` |

---

## Files to Create

### Repo root

```
.gitignore
.editorconfig
.python-version          # 3.12
.nvmrc                   # 22
.env.example
.pre-commit-config.yaml
docker-compose.yml
justfile
README.md                # stub: name, one-line desc, link to ARCHITECTURE.md, setup commands
.github/
  workflows/
    ci.yml
```

### Backend

```
backend/
  Dockerfile             # multi-stage: dev, prod
  pyproject.toml         # uv project, deps, ruff config, pyright config, pytest config
  uv.lock                # generated by `uv sync`
  .python-version        # 3.12 (also at repo root)
  alembic.ini
  alembic/
    env.py               # async-configured for asyncpg
    script.py.mako
    versions/            # empty, with .gitkeep
  app/
    __init__.py
    main.py              # FastAPI app, /healthz endpoint only
    config.py            # pydantic-settings Settings class
    dependencies.py      # get_settings, get_openai_client (stubs)
  tests/
    __init__.py
    conftest.py          # testcontainers Postgres fixture, SAVEPOINT session fixture
    test_smoke.py        # one passing test that hits /healthz
  scripts/
    .gitkeep             # seed_admin.py will go here later
  data/
    .gitkeep             # tags.json will go here later
```

### Frontend

```
frontend/
  Dockerfile             # multi-stage: dev, prod
  package.json
  pnpm-lock.yaml         # generated
  tsconfig.json          # strict + extras
  vite.config.ts
  vitest.config.ts       # or merged into vite.config.ts
  biome.json
  index.html
  public/
  src/
    main.tsx
    App.tsx              # placeholder
    api/.gitkeep
    auth/.gitkeep
    components/.gitkeep
    hooks/.gitkeep
    pages/.gitkeep
    types/.gitkeep
  tests/
    smoke.test.tsx       # one passing render test for App
```

---

## Implementation Order

The order matters because later steps depend on earlier ones (e.g., `just` targets reference Docker services that have to exist; pre-commit hooks reference tools that have to be installed).

1. **Repo root scaffolding**
   `.gitignore`, `.editorconfig`, `.python-version`, `.nvmrc`, `.env.example`, `README.md` stub.

2. **Backend scaffolding**
   - `uv init` inside `backend/`, write `pyproject.toml` with deps and tool configs
   - Write `app/main.py` with `/healthz`, `app/config.py` with `Settings`, `app/dependencies.py` stubs
   - `alembic init` and convert `env.py` to async (`asyncpg`)
   - Write `tests/conftest.py` with testcontainers + SAVEPOINT fixture
   - Write `tests/test_smoke.py`
   - Write `backend/Dockerfile` (multi-stage)

3. **Frontend scaffolding**
   - `pnpm create vite frontend --template react-ts`
   - Tighten `tsconfig.json`
   - Add `biome.json`, replace any default eslint/prettier configs
   - Add `vitest.config.ts` + `happy-dom` + `@testing-library/react`
   - Write `tests/smoke.test.tsx`
   - Write `frontend/Dockerfile` (multi-stage)

4. **Compose + env**
   - Write `docker-compose.yml` with `db`, `backend`, `frontend` services using `target: dev` and volume mounts
   - Write `.env.example` capturing every var compose reads

5. **Task runner**
   - Write `justfile` with all 11 targets

6. **Pre-commit**
   - Write `.pre-commit-config.yaml`
   - Document `pre-commit install` in README + `just setup`

7. **CI**
   - Write `.github/workflows/ci.yml` with the six parallel jobs and path filters

8. **ARCHITECTURE.md amendments**
   - Update line ~44: `requirements.txt` → `pyproject.toml` + `uv.lock`
   - Update tree to show `backend/scripts/` instead of root `scripts/`

9. **Smoke test the whole thing locally**
   - `just setup`
   - `just dev` (verify all three containers come up, healthcheck responds, frontend renders)
   - `just check` (verify lint + typecheck + test all pass green)

---

## Acceptance Criteria

The scaffolding pass is "done" when all of the following are true:

- [ ] `just setup` completes without errors on a fresh clone
- [ ] `just dev` brings up `db`, `backend`, `frontend` and `GET http://localhost:8000/healthz` returns `200`
- [ ] `just check` runs lint + typecheck + test and exits 0
- [ ] `pre-commit run --all-files` exits 0
- [ ] At least one passing backend test that uses the testcontainers Postgres fixture
- [ ] At least one passing frontend test that renders `App`
- [ ] CI workflow runs all six jobs green on push
- [ ] Hot reload works: editing a backend Python file or frontend TSX file updates the running container without a rebuild
- [ ] `ARCHITECTURE.md` is amended to reflect `pyproject.toml` and `backend/scripts/`

---

## Notes for Future Sessions

- The `prod` Dockerfile targets exist but are not exercised by `docker-compose.yml`. Wire them up when there's an actual deployment target.
- TypeScript types in `frontend/src/types/generated.ts` are auto-generated from Pydantic schemas via `scripts/gen_types.py`. Run `just gen-types` after changing any schema in `backend/app/schemas/`. `PaginatedResponse<T>` stays hand-written in `utils.ts` (Python generics can't be expressed in static JSON Schema).
- Pyright is intentionally in basic mode. Tighten to `strict` later if the team has the appetite.
- The `scripts/` directory under `backend/` is empty for now; `seed_admin.py` will be added when the User model exists.

---

## Azure Container Apps deployment notes

These notes capture the runtime assumptions baked into the backend's default
configuration for the closed-beta Azure deployment. They are the reasons
behind the values in `backend/app/config.py`, not policy beyond the beta.

**Topology**

- One Azure Container Apps replica running the backend `prod` Dockerfile target.
- One Azure Database for PostgreSQL Flexible Server, Burstable **B1ms** or
  **B2s** tier (~50–100 `max_connections`).
- Frontend hosted separately (Azure Static Web Apps or container-based nginx).

**Single-worker constraint**

Uvicorn is launched with `--workers 1` in `backend/Dockerfile`. WebSocket
search reconnect and cancellation state lives in process memory
(`app.state.active_searches`), so neither the worker count nor the replica
count can be raised until distributed active-search coordination is in place.

**Connection pool math**

The pool defaults are `db_pool_size=10` + `db_max_overflow=5`. The invariant
is:

```
workers × (db_pool_size + db_max_overflow) ≤ pg_max_connections
```

With `workers=1` that is 15 connections, leaving headroom on a B1ms host for
Alembic migrations on container start, observability tooling, and any
operator-driven `psql` sessions. If you scale to a higher Postgres tier,
raise the defaults via the `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` env vars rather
than editing the source defaults.

**Evaluation concurrency**

`evaluation_max_concurrency=30` is sized for a single vCPU. The semaphore
limits in-flight OpenAI calls per search; raising it on a one-CPU host
inflates tail latency rather than throughput. Override via
`EVALUATION_MAX_CONCURRENCY` once the host has more CPU.

**Migrations**

`backend/entrypoint.sh` runs `alembic upgrade head` before launching Uvicorn.
The first request to a fresh container therefore waits on migrations; this is
intentional and matches the existing Compose setup.

**Beyond the beta**

Scaling out (more replicas, more workers) requires distributed coordination
for the in-memory WebSocket state — see the parent epic at
`https://github.com/KyleOrtzow1/mtg-search-agent/issues/131`.
