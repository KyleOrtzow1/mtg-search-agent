# Spellseek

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
- [ ] `OPEN_SIGNUP=true` lets in anyone with a Google account. Otherwise `BETA_WHITELIST_EMAILS` is a comma-separated list of who may use the site, and an empty list blocks everyone. Removing someone also ends their session.
- [ ] The OpenRouter key is used only for this site and has a credit limit set at OpenRouter. The app's own [spending limits](#spending-limits-and-blocking-people) go by what each search reports it cost, so they are not a guarantee.
- [ ] Database migrations run automatically via `alembic upgrade head` in `entrypoint.sh` before the server starts.
- [ ] The frontend production image (`target: prod`) is a static Nginx build; `VITE_*` variables are **build-time** values baked into `dist/` — they cannot be changed at runtime without rebuilding the image.

### Hosting it yourself

`docker-compose.prod.yml` runs the whole site on one machine at one address. nginx serves the
website and passes `/api` and `/ws` to the backend, and limits requests per visitor. The
backend runs without root on a read-only disk, and the database can't be reached from outside.

1. Put these in the env file described in [Quick Start](#quick-start): `DB_USER`,
   `DB_PASSWORD`, `JWT_SECRET`, `DECISION_API_KEY`, `GOOGLE_CLIENT_ID`,
   `GOOGLE_CLIENT_SECRET`, `SITE_DOMAIN` (such as `cards.example.com`), `CONTACT_EMAIL` (shown
   on the privacy page) and `OPEN_SIGNUP` or `BETA_WHITELIST_EMAILS`. Use new secrets, not the ones from development, and a separate
   OpenRouter key so testing doesn't use up the site's credit. Run `chmod 600` on the file.
2. In the Google console, add `https://<SITE_DOMAIN>/signed-in` to the OAuth client's authorized redirect
   URIs. For development, add `http://localhost:3000/signed-in` to the client you use there.
3. Create a Cloudflare Tunnel whose public hostname points at `http://web:80`, and set
   `TUNNEL_TOKEN` to its token. The tunnel connects outward, so no router port is opened.
4. Run `just prod-up-tunnel`. The images are built on the machine itself, so this also works
   on a Raspberry Pi.

To use a different HTTPS proxy, run `just prod-up` and point it at `127.0.0.1:8080`
(`WEB_PORT`). It must send the visitor's address in a `CF-Connecting-IP` header, replacing any
the visitor sent, or everyone shares one visitor's request limits.

Compose can't stop the containers from reaching the machine itself or the rest of your home
network. On Linux with nftables, install the firewall rules that do:

```bash
sudo install -m 644 deploy/firewall.nft /etc/mtg-firewall.nft
sudo install -m 644 deploy/mtg-firewall.service /etc/systemd/system/
sudo systemctl enable --now mtg-firewall
```

### Updating automatically

`dev` is where work is collected and `main` is what the public site runs. To release, open a pull
request from `dev` to `main` and merge it with **Create a merge commit**. (Squashing would make
the two branches drift apart.)

The machine hosting the site checks `main` every two minutes and updates itself, so GitHub needs
no access to it. A commit that doesn't build leaves the running site alone, but one that builds
and then doesn't start takes the site down until a fix is merged. It never goes back to the old
version by itself, because old code can't start once the database has been migrated. A failed
update is tried three times, then waits for a new commit.

Do this once `main` holds the version you want live. Edit `User` and `WorkingDirectory` in the
service first if yours differ. It always starts the Cloudflare Tunnel too.

```bash
git fetch origin main:main
git switch main
bash scripts/deploy.sh
sudo install -m 644 deploy/mtg-deploy.service deploy/mtg-deploy.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now mtg-deploy.timer
```

- See what it did: `journalctl -u mtg-deploy`
- Pause it: `sudo systemctl stop mtg-deploy.timer`
- Rebuild after editing the env file: `bash scripts/deploy.sh --force`

Changes to the files in `deploy/` are not picked up; install those again by hand. An update that
changes the backend restarts it, which stops any searches running at that moment.

### Visitor counts

If the site is behind Cloudflare, its free Web Analytics shows page views, visits, countries and
which sites link to yours, without cookies. Turn it on in Cloudflare; nginx already allows its
script. Ad blockers often stop it, so real numbers are somewhat higher. The privacy page says
visits are counted, so change that if you leave it off.

### Spending limits and blocking people

Every search is paid for with your OpenRouter key. A typical one costs about $0.02. A new
search is refused when:

- that person has made `SEARCHES_PER_USER_PER_DAY` searches in the last 24 hours. Stopped and
  failed ones count, unless they failed before spending anything. People listed in
  `BETA_WHITELIST_EMAILS` don't have this limit
- the whole site has spent `SITE_DAILY_BUDGET_USD` in the last 24 hours
- `MAX_RUNNING_SEARCHES` searches are running, or that person already has one running

The public site (`docker-compose.prod.yml`) starts with 3 searches a person and $0.20 a day,
which is about 8 searches in all. That spreads out an OpenRouter key capped at $5 a month. Raise
them in the env file if you raise the cap.

To see who is searching, and block or unblock someone:

```bash
just prod-admin usage
just prod-admin ban someone@example.com
just prod-admin unban someone@example.com
```

Blocking takes effect from their next request; a search already running finishes. They could still come back with another Google account,
which is what the site-wide budget is for.

People can delete their own account in Settings, which removes everything saved under it. What
their searches cost in the last 24 hours still counts towards both limits, so deleting an account
doesn't reset them. A blocked account can't delete itself. `frontend/src/pages/PrivacyPage.tsx`
tells visitors all this: keep it true when you change what is stored or who it is sent to.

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
| `OPEN_SIGNUP` | no | `false` | `true` lets in anyone with a Google account, not only the list below |
| `BETA_WHITELIST_EMAILS` | no | `""` (blocks all) | Comma-separated email addresses that may sign in. They have no `SEARCHES_PER_USER_PER_DAY` limit, even when `OPEN_SIGNUP` is `true` |
| `SEARCHES_PER_USER_PER_DAY` | no | `20`, public site `3` | Searches one person can make in 24 hours, unless they are in `BETA_WHITELIST_EMAILS` |
| `SITE_DAILY_BUDGET_USD` | no | `5`, public site `0.20` | What the whole site may spend on searches in 24 hours |
| `MAX_RUNNING_SEARCHES` | no | `3` | Searches that can run at once, across everyone |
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
| `SEARCH_COST_RESERVE_USD` | `0.05` | What a running search is assumed to cost until it finishes |
| `SEARCH_MAX_SECONDS` | `300` | Stop a search that takes this long |
| `CARD_DATA_DIR` | `data/cards` | Where the card copy is kept. Compose uses a named volume |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | Access token lifetime |
| `JWT_REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Refresh token lifetime |

### Static hosting

`frontend/nginx.conf` is used by the `prod` Docker stage. It configures the SPA fallback
(`try_files $uri $uri/ /index.html`), so direct loads of routes such as `/history` return
`index.html`, and a strict Content-Security-Policy plus `X-Content-Type-Options`,
`Referrer-Policy`, `frame-ancestors`, `object-src`, and `base-uri`. The `${API_ORIGIN}` and
`${WS_ORIGIN}` placeholders are filled in at container start by the official `nginx:alpine`
envsubst entrypoint, sourced from the `VITE_API_URL` and `VITE_WS_URL` build args.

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
| `just prod-up` | Build and start the public site ([Hosting it yourself](#hosting-it-yourself)) |
| `just prod-up-tunnel` | The same, plus a Cloudflare Tunnel |
| `just prod-down` | Stop the public site |
| `just prod-logs` | Tail the public site's logs |
| `just prod-admin ...` | `usage`, `ban <email>` or `unban <email>` |
| `just worktree-init` | Prepare a linked worktree environment without blocking the terminal |
| `just worktree-start` | Prepare a linked worktree, then run the full dev stack |
| `just worktree-clean` | Clean up linked-worktree resources |
