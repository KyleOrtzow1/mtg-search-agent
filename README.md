# MTG Search Agent

A web application that finds the best Magic: The Gathering cards for a request written in
plain English. It ranks every card in its own copy of the game's cards, has a decision model
judge the most promising ones, and keeps looking until no new card reaches the top.

See [ARCHITECTURE.md](./ARCHITECTURE.md) for system design and
[SETUP.md](./SETUP.md) for tooling decisions.

## Requirements

- [Docker](https://docs.docker.com/get-docker/) + Docker Compose
- [uv](https://docs.astral.sh/uv/) — Python package manager
- [pnpm](https://pnpm.io/) — Node package manager
- [just](https://just.systems/) — task runner
- [pre-commit](https://pre-commit.com/) — git hook manager
- **Bash** — required for `just dev`, `just up`, `just down`, `just logs`, `just restart`, `just ps`, `just config`, `just worktree-*`, and `just clean`, which all invoke shell scripts under `scripts/`. On Windows, use [Git Bash](https://git-scm.com/downloads) or [WSL](https://learn.microsoft.com/en-us/windows/wsl/). The `just` recipes for `lint`, `format`, `typecheck`, `test`, `migrate`, `migration`, `setup`, and `gen-types` do not require Bash and work in cmd.exe or PowerShell.

## Quick Start

```bash
mkdir -p "$HOME/.config/worktree-secrets/mtg-search-agent"
cp .env.example "$HOME/.config/worktree-secrets/mtg-search-agent/.env"
$EDITOR "$HOME/.config/worktree-secrets/mtg-search-agent/.env"
just setup
just dev
```

Docker Compose reads secrets from `$WORKTREE_SECRET_ROOT/mtg-search-agent/.env`,
defaulting to `$HOME/.config/worktree-secrets/mtg-search-agent/.env` when
`WORKTREE_SECRET_ROOT` is unset. This keeps secrets outside the repo and lets all
linked worktrees share the same env file.

## Secret Hygiene

Never keep real `.env` files inside the checkout. If a real OpenRouter key, Google
OAuth secret, JWT secret, database password, access token, or refresh token is
ever pasted into the repo, wiki, logs, issue, or PR, rotate it immediately at the
source and assume the old value is compromised.

Secret scanning runs in CI with Gitleaks and locally through pre-commit. To scan
before committing, run:

```bash
pre-commit run gitleaks --all-files
```

Backend: http://localhost:8000 | Frontend: http://localhost:3000

## Production Deployment

### Pre-flight checklist

- [ ] `APP_ENV=production` — enables strict startup validation; the backend refuses to start if any required secret is missing, `AUTH_COOKIE_SECURE` is false, or CORS origins include localhost.
- [ ] All required secrets are set (see [Environment variables](#environment-variables) below).
- [ ] `AUTH_COOKIE_SECURE=true` — required for HTTPS deployments; `APP_ENV=production` rejects `false` at startup. Cookies are `Secure` and `SameSite=Lax`.
- [ ] `CORS_ALLOW_ORIGINS` lists every public origin that will hit the API as a comma-separated string (REST and WebSocket handshakes share the same allowlist). Production rejects localhost origins.
- [ ] `JWT_SECRET` is a random value of at least 32 characters; the backend rejects the committed sentinel value and any value shorter than 32 characters at startup.
- [ ] `BETA_WHITELIST_EMAILS` is set to a comma-separated list of allowed email addresses, or left empty to block all logins.
- [ ] Database migrations run automatically via `alembic upgrade head` in `entrypoint.sh` before the server starts.
- [ ] The frontend production image (`target: prod`) is a static Nginx build; `VITE_*` variables are **build-time** values baked into `dist/` — they cannot be changed at runtime without rebuilding the image.

### Card data

On first start the backend downloads Scryfall's daily card and tag files and pays once,
roughly $0.06, to embed every card. Searches wait until that is done. Later starts reuse the
saved copy, and a daily check pays only for new or reworded cards. Put `CARD_DATA_DIR` on
storage that survives restarts, or every start downloads and pays again.

### Single-worker constraint

The production backend image runs Uvicorn with `--workers 1`. WebSocket search
reconnect and cancellation state is stored in process memory, so increasing the
worker count or adding horizontal replicas requires distributed active-search
coordination first. Do not raise the worker count until that work is done.

### Environment variables

| Variable | Required | Default | Notes |
|---|---|---|---|
| `APP_ENV` | no | `development` | Set to `production` to enable strict startup validation |
| `DB_USER` | yes | — | Postgres username |
| `DB_PASSWORD` | yes | — | Postgres password |
| `DB_PORT` | no | `5432` | Host-side port mapping in Compose |
| `DECISION_API_KEY` | yes | — | [OpenRouter key](https://openrouter.ai/settings/keys) for every model a search uses; required when `APP_ENV=production` |
| `GOOGLE_CLIENT_ID` | yes | — | Google OAuth 2.0 client ID; required when `APP_ENV=production` |
| `GOOGLE_CLIENT_SECRET` | yes | — | Google OAuth 2.0 client secret; required when `APP_ENV=production` |
| `JWT_SECRET` | yes | — | Min 32-char random string; must not be the sentinel default |
| `AUTH_COOKIE_SECURE` | no | `true` | Must be `true` when `APP_ENV=production`; set `false` only for local HTTP dev |
| `CORS_ALLOW_ORIGINS` | no | `http://localhost:3000` | Comma-separated list of allowed origins; production rejects localhost entries |
| `BETA_WHITELIST_EMAILS` | no | `""` (blocks all) | Comma-separated allowed email addresses |
| `BACKEND_PORT` | no | `8000` | Host-side port for the backend container |
| `FRONTEND_PORT` | no | `3000` | Host-side port for the frontend container |

Backend tuning variables (all optional, defaults shown in `backend/app/config.py`):

| Variable | Default | Notes |
|---|---|---|
| `DECISION_MODEL` | `typesafe/jev-1.16` | Judges whether each card fits |
| `RANKING_MODEL` | `google/gemini-decision-2` | Rates the cards that fit, checks the best ones again and orders them |
| `WRITER_MODEL` | `deepseek/deepseek-v4.1-flash-1214` | Plans where to look and writes the reasons |
| `WRITER_ROUTING` | `fastest` | Quickest host under `WRITER_MAX_INPUT_PRICE` and `WRITER_MAX_OUTPUT_PRICE`. `balanced` leaves the choice to OpenRouter |
| `EMBEDDING_MODEL` | `openai/text-embedding-3-small` | Matches cards by meaning |
| `CARD_SEARCH_MAX_ROUNDS` | `10` | Most rounds one search can take |
| `CARD_DATA_DIR` | `data/cards` | Where the card copy is kept. Compose uses a named volume |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | Access token lifetime |
| `JWT_REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Refresh token lifetime |

### Static hosting

The frontend ships with two parallel hosting configurations, both committed to
`frontend/`:

- `frontend/nginx.conf` — used by the `prod` Docker stage when serving from a
  container. Configures the SPA fallback (`try_files $uri $uri/ /index.html`)
  and a strict Content-Security-Policy plus `X-Content-Type-Options`,
  `Referrer-Policy`, `frame-ancestors`, `object-src`, and `base-uri`. The
  `${API_ORIGIN}` and `${WS_ORIGIN}` placeholders are filled in at container
  start by the official `nginx:alpine` envsubst entrypoint, sourced from the
  `VITE_API_URL` and `VITE_WS_URL` build args.
- `frontend/staticwebapp.config.json` — used when hosting on Azure Static Web
  Apps. Provides the same SPA fallback (`navigationFallback.rewrite`) and the
  same security header set via `globalHeaders`. The `__API_ORIGIN__` and
  `__WS_ORIGIN__` tokens in the `Content-Security-Policy` must be replaced
  with the deployment's public API and WebSocket origins before the file is
  uploaded to Static Web Apps. (Static Web Apps does not interpret env
  placeholders, so this is a manual or build-pipeline substitution.)

Direct loads of SPA routes (`/history`, `/settings`) return `index.html` under
both configurations.

### Vite / frontend runtime behavior

`VITE_*` environment variables are embedded into the JavaScript bundle at `pnpm build`
time and are not available as runtime environment variables inside the running
container. If you need to point the frontend at a different backend URL after the
image is built, you must rebuild the frontend image with the correct `VITE_API_URL`,
`VITE_WS_URL`, and `VITE_GOOGLE_CLIENT_ID` values. Never put secrets in `VITE_*`
variables — they are visible in the browser.

When building the production image, pass each value as a `--build-arg`:

```bash
docker build --target prod \
    --build-arg VITE_API_URL=https://api.example.com \
    --build-arg VITE_WS_URL=wss://api.example.com \
    --build-arg VITE_GOOGLE_CLIENT_ID=your-id.apps.googleusercontent.com \
    -t frontend:prod ./frontend
```

A production build that is missing any required value, or whose values point
at `localhost`/`127.0.0.1`, throws at app boot via `assertProductionEnv()` in
`src/main.tsx`. See `frontend/.env.example` for the full list.

### Database migrations

Migrations run automatically on container start via `backend/entrypoint.sh`
(`alembic upgrade head`). To run them manually outside Docker:

```bash
just migrate
```

To generate a new migration after changing a SQLAlchemy model:

```bash
just migration "describe the change"
```

### Health check

The `db` service has a built-in Compose health check (`pg_isready`). The backend
container waits for it before starting. There is no dedicated HTTP health endpoint
on the backend beyond the process startup itself.

### Rollback

Alembic supports downgrade migrations. To roll back one revision:

```bash
cd backend && alembic downgrade -1
```

Restore the previous image tag and restart the service after downgrading the schema.

## Commands

| Command | Description |
|---|---|
| `just dev` | Start full stack (Docker Compose) |
| `just dev-backend` | Tail backend logs only |
| `just dev-frontend` | Tail frontend logs only |
| `just up` | Start full stack in the background |
| `just down` | Stop the full stack |
| `just logs` | Tail Docker Compose logs |
| `just restart` | Restart Docker Compose services |
| `just ps` | Show Docker Compose service status |
| `just config` | Render resolved Docker Compose config |
| `just lint` | Run all linters (non-mutating) |
| `just format` | Run all formatters (mutating) |
| `just typecheck` | Run all type checkers |
| `just test` | Run all tests |
| `just check` | lint + typecheck + test (mirrors CI) |
| `just migrate` | Apply pending DB migrations |
| `just migration "message"` | Generate a new autogenerated migration |
| `just worktree-init` | Prepare a linked worktree environment without blocking the terminal |
| `just worktree-start` | Prepare a linked worktree, then run the full dev stack |
| `just worktree-clean` | Clean up linked-worktree resources |
