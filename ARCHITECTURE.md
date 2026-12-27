# Spellseek — Architecture Document

## Overview

A web application that finds the best Magic: The Gathering cards for a request in plain English. It searches its own copy of every card, so each round can rank the whole game for free and spend model calls only on the most promising cards.

### Key Principles

- **Model calls, not agents.** Plain HTTP calls to OpenRouter with typed answers. No agent frameworks.
- **Best in the game, not good enough.** A search stops when no new card can reach the top, never because it has found enough.
- **Fit first, then quality.** Every card that does the job ranks above every card that only helps. Between cards that fit, less mana, extra value and general strength win. Card prices in money play no part.
- **Designed for human-in-the-loop.** WebSocket-first architecture supports bidirectional communication, even though v1 only implements cancel.

---

## Tech Stack

| Layer | Technology |
|---|---|
| **Frontend** | React + TypeScript |
| **Backend** | FastAPI (Python, async) |
| **Database** | PostgreSQL |
| **ORM** | SQLAlchemy (async) |
| **Models** | OpenRouter: a decision model, a writing model and embeddings |
| **HTTP Client** | httpx (async) |
| **Auth** | Google OAuth 2.0 |
| **Real-time** | WebSocket |
| **Containerization** | Docker + docker-compose |
| **Card index** | numpy, in memory, saved to disk |

---

## Project Structure (Monorepo)

```
mtg-search-agent/
├── docker-compose.yml
├── .env.example
├── README.md
├── ARCHITECTURE.md
│
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml              # uv project, deps, ruff/pyright/pytest config
│   ├── uv.lock                     # lockfile (committed)
│   ├── alembic/                    # Database migrations
│   │   └── versions/
│   ├── app/
│   │   ├── main.py                 # FastAPI app entrypoint
│   │   ├── config.py               # All configuration / tunables
│   │   ├── dependencies.py         # FastAPI dependency injection
│   │   │
│   │   ├── admin.py                # Owner's commands: usage, ban, unban
│   │   ├── auth/
│   │   │   ├── access.py           # Who may use the site
│   │   │   ├── router.py           # Google OAuth endpoints
│   │   │   ├── google.py           # Google OAuth client logic
│   │   │   └── jwt.py              # JWT session token utilities
│   │   │
│   │   ├── models/                 # SQLAlchemy ORM models
│   │   │   ├── user.py
│   │   │   ├── search_session.py
│   │   │   └── user_preferences.py
│   │   │
│   │   ├── schemas/                # Pydantic models (API + LLM)
│   │   │   ├── card.py             # Card data model
│   │   │   ├── search.py           # SearchQuery, SearchResult
│   │   │   ├── evaluation.py       # CardEvaluation, EvalStats
│   │   │   ├── filters.py          # UserFilters (color, format, cmc)
│   │   │   └── websocket.py        # WebSocket message types
│   │   │
│   │   ├── cards/                  # Our own copy of the cards
│   │   │   ├── store.py            # Hold the cards in memory, refresh daily
│   │   │   ├── update.py           # Download and embed, in its own process
│   │   │   ├── saved.py            # The copy on disk
│   │   │   ├── files.py            # Read Scryfall's bulk files
│   │   │   ├── index.py            # Rank every card by tags, words and meaning
│   │   │   └── embeddings.py       # Embedding calls
│   │   │
│   │   ├── search/                 # Core search logic
│   │   │   ├── orchestrator.py     # Runs one search and saves it
│   │   │   ├── limits.py           # Caps on what searches may cost
│   │   │   ├── card_search.py      # The search loop
│   │   │   ├── writer.py           # Writing model: where to look, and reasons
│   │   │   ├── scorer.py           # Decision model: fit, quality, final order
│   │   │   ├── decision_client.py  # Decision endpoint client
│   │   │   ├── model_api.py        # Shared request and retry code
│   │   │   └── stats.py            # Statistical computation module
│   │   │
│   │   ├── api/                    # REST API routes
│   │   │   ├── search.py           # Search endpoints
│   │   │   ├── preferences.py      # User preferences CRUD
│   │   │   └── history.py          # Search history endpoints
│   │   │
│   │   └── ws/                     # WebSocket handlers
│   │       └── search.py           # Search progress streaming
│   │
│   ├── data/                       # The card copy, not in git
│   ├── evals/                      # Labelled test searches
│   └── scripts/
│       ├── compare_scorers.py  # Compare decision models
│       └── try_card_search.py  # Run the whole search from the command line
│
├── frontend/
│   ├── Dockerfile
│   ├── package.json
│   ├── tsconfig.json
│   ├── public/
│   └── src/
│       ├── App.tsx
│       ├── main.tsx
│       │
│       ├── api/                    # API client + WebSocket hooks
│       │   ├── client.ts
│       │   └── websocket.ts
│       │
│       ├── assets/cards/           # Stand-in art for the landing page cards
│       │
│       ├── auth/                   # Google OAuth components
│       │   ├── AuthProvider.tsx
│       │   └── SignInPrompt.tsx    # Sign-in pop-up, opened from any page
│       │
│       ├── search/
│       │   ├── SearchProvider.tsx  # Query, filters and running search, kept across pages
│       │   ├── constants.ts
│       │   ├── focusSearchBox.ts
│       │   └── demoCards.ts        # The 12 landing page cards
│       │
│       ├── components/
│       │   ├── AppShell.tsx         # Header, search box, page frame
│       │   ├── ResultsWorkspace.tsx # Cards that fit and the chosen card, side by side
│       │   ├── FilterRail.tsx       # Filters down the left of a search
│       │   ├── FilterBar.tsx        # The same filters in a row, on the landing page
│       │   ├── LastSearches.tsx     # The last search and the ones before it
│       │   ├── ExampleSearches.tsx  # Searches to try
│       │   ├── ResultsTable.tsx     # Sortable table of cards that fit
│       │   ├── ResultsPictures.tsx  # The same cards as pictures
│       │   ├── CardPreview.tsx      # The chosen card, beside the list
│       │   ├── CardView.tsx         # One card opened large
│       │   ├── CardPicture.tsx      # A card's picture, or a drawing of it
│       │   ├── CardHand.tsx         # Up to five cards held like a hand
│       │   ├── LeftOutCards.tsx     # Cards read but judged not to fit
│       │   ├── SearchLog.tsx        # Closed drop-down with what each round looked for
│       │   ├── TextCard.tsx         # A card drawn from its text
│       │   └── ManaText.tsx         # Text with mana symbols
│       │
│       ├── hooks/
│       │   ├── useSearch.ts
│       │   ├── useFilters.ts
│       │   └── useOpenCard.ts       # The opened card, kept in the address
│       │
│       ├── lib/                     # Card links, filter and date helpers
│       │
│       ├── types/                   # Shared TypeScript types
│       │   ├── generated.ts         # AUTO-GENERATED — run `just gen-types` to update
│       │   └── utils.ts             # Hand-maintained: PaginatedResponse<T>, ColorFilterMode
│       │
│       └── pages/
│           ├── LandingPage.tsx      # /
│           ├── SearchPage.tsx       # /search
│           ├── HistoryPage.tsx      # /history
│           ├── PastSearchPage.tsx   # /history/:sessionId
│           └── SettingsPage.tsx     # /settings
│
└── justfile                        # Task runner (setup, dev, test, lint, migrate…)
```

---

## Configuration

All tunables live in `backend/app/config.py`, loaded from environment variables with sensible defaults.

The search settings are grouped there by decision model, ranking, writing model, card copy and search loop.

---

## Core Architecture

### The card copy

`app/cards/update.py` downloads Scryfall's daily `oracle_cards` and `oracle_tags` files and embeds
new or reworded cards, the only ones that are paid for. `app/cards/store.py` runs it every
`CARD_REFRESH_HOURS` and builds an index in memory of every card that one of the supported formats
has ever allowed. The update is a separate process, and the store lets go of the old cards before it
loads the new ones, because the server would otherwise keep about 200 MB more memory after each
update. Searches that start during the swap wait about ten seconds for it.
If embedding fails, searches still work on tags and words, and it tries again later.

### The search loop

```
request + filters
      |
      v
RANK      every allowed card is ranked by the newest angles, and by likeness to the cards that
      |   already fit. No model calls except embedding the angles.
      v
JUDGE     the decision model labels the most promising unjudged cards "does", "helps" or
      |   "neither", then rates how good the fitting ones are.
      v
AGAIN     back to RANK. The first round uses the player's own words.

          Meanwhile the writing model, which is much slower, works in the background. It
          first plans up to 6 angles: a meaning, rules-text wordings, tags, card names, and
          limits such as card type or mana value. Each time its angles have been judged, it
          sees the best cards and the near misses and writes new ones. Rounds in between go on
          for as long as they bring new cards into the top 20.

STOP      when the writing model's newest angles, after at least one rethink, add nothing to
      |   the top 20 and neither do 60 random cards the search passed over. At most 10 rounds.
      v
FINISH    a more careful decision model checks the top 60 again, because the cheap one lets in
          some cards that only look right. The top 40 are compared side by side for the final order, and the writing model
          writes a short reason for each.
```

Likeness is learned from scratch in every search (`CardIndex.rank_learned`): which words, word
pairs and tags the fitting cards share more than other cards do, plus their meaning. It costs
nothing and finds cards that no angle described.

If the filters leave 1,500 cards or fewer, all of them are judged and there is no plan.

### Models

| Job | Model | Code |
|---|---|---|
| Judge which cards fit | `typesafe/jev-1.16` | `scorer.py`, `decision_client.py` |
| Rate the cards that fit, check the best 60 again, order the top 40 | `google/gemini-decision-2` | `scorer.py`, `decision_client.py` |
| Plan, rethink, write reasons | `deepseek/deepseek-v4.1-flash-1214` | `writer.py` |
| Match by meaning | `openai/text-embedding-3-small` | `embeddings.py` |

One OpenRouter key, `DECISION_API_KEY`, pays for all of them.

- `score_cards` labels each card. Cards it can't judge are returned separately, never dropped silently.
- `model_api.py` sends a second copy of a request that is slow to answer (3 s for judging, 5 s for writing) and uses whichever finishes first.
- `rank_finalists` compares the best cards side by side. Fit decides which cards belong, and quality for the job decides their order.
- `RANKING_DOES_BEFORE_HELPS=false` lets a great helper beat a weak card that does the job.

`backend/evals/` holds the labelled test searches and explains how to compare models.

---

## User Filters

Persistent dropdowns on the frontend that apply to every search.

Cards outside the filters are removed before anything is ranked, so no angle can bring them back. The writing model is also told the filters, so it doesn't waste angles on them. Choosing several card types means a card must have all of them.

### Supported Filters (v1)

- **Color Identity**: Multi-select (W, U, B, R, G, Colorless)
- **Format**: Dropdown (Commander, Standard, Modern, Pioneer, Legacy, Vintage, Pauper, etc. — all Scryfall-supported formats)
- **Max CMC**: Number input or dropdown
- **Card Type**: Multi-select (Creature, Instant, Sorcery, Enchantment, Artifact, Planeswalker, Land)

### Input Bounds

Search requests are validated before any model call:

- Query text is trimmed, must be non-empty, and is capped by `SEARCH_QUERY_MAX_LENGTH` (`500` by default).
- `max_cmc` must be non-negative.
- Color and card type lists cannot exceed the supported enum sizes; duplicate values are normalized.

---

## Authentication

### Google OAuth 2.0 Flow

1. The frontend opens a sign-in pop-up when a signed-out visitor searches or opens History or Settings, and sends them from it to Google's own page. No Google script runs on the site, so content blockers can't break sign-in. What they were doing is kept in `sessionStorage`, with a random `state` value
2. User authenticates with Google, which sends them back to `/signed-in` with an auth code. The frontend checks the `state`, then picks up where they left off
3. Frontend sends auth code to `POST /api/auth/google/callback`
4. Backend exchanges code with Google for user info (ID, email, name, avatar)
5. Backend creates or finds user in `users` table, unless they are blocked (`banned_at`) or signup is invite-only and they aren't invited. Every later request checks this again
6. Backend issues a short-lived access token and an HTTP-only refresh cookie
7. Frontend keeps the access token in memory for REST bearer-token requests
8. WebSocket search authenticates with the HTTP-only refresh cookie, not a URL token
9. The landing page is open to everyone. Searching, History and Settings need a signed-in user, and the API enforces this for every route that reads or writes user data

### JWT Session Management

- Access token: short-lived (30 minutes), stored only in frontend memory
- Refresh token: longer-lived (7 days), stored as an HTTP-only cookie
- Refresh endpoint: `POST /api/auth/refresh`
- Each refresh token carries a `jti` (JWT ID) claim; its SHA-256 hash is stored in the `refresh_tokens` table.
- On refresh, the presented token is verified against the stored hash, the old row is revoked, and a replacement token is issued and persisted (rotation).
- On logout, the presented refresh token is revoked server-side before the cookie is cleared.
- Tokens without a stored `jti` backing row (e.g. pre-migration cookies) are rejected and require re-login.

---

## Database Schema

### users

| Column | Type | Notes |
|---|---|---|
| id | UUID | Primary key |
| google_id | VARCHAR | Unique, from Google OAuth |
| email | VARCHAR | Unique |
| name | VARCHAR | Display name from Google |
| avatar_url | VARCHAR | Profile picture URL |
| created_at | TIMESTAMP | |
| updated_at | TIMESTAMP | |

### deleted_account_searches

Cost and time of searches from the last 24 hours by accounts that have since been deleted, under
a keyed hash of the Google account ID. The spending limits count these too, so deleting an account
doesn't reset them. Older rows are removed whenever someone searches or deletes an account.

### user_preferences

| Column | Type | Notes |
|---|---|---|
| id | UUID | Primary key |
| user_id | UUID | FK -> users.id |
| default_colors | JSONB | Default color identity filter |
| default_format | VARCHAR | Default format filter |
| default_max_cmc | INTEGER | Default CMC cap |
| created_at | TIMESTAMP | |
| updated_at | TIMESTAMP | |

### refresh_tokens

| Column | Type | Notes |
|---|---|---|
| id | UUID | Primary key |
| user_id | UUID | FK -> users.id (CASCADE DELETE) |
| token_hash | VARCHAR(64) | SHA-256 hex digest of the `jti` claim; unique index |
| expires_at | TIMESTAMP | Mirrors JWT `exp`; used to prune stale rows |
| created_at | TIMESTAMP | |
| revoked_at | TIMESTAMP | NULL = active; set on logout or rotation |

### search_sessions

| Column | Type | Notes |
|---|---|---|
| id | UUID | Primary key |
| user_id | UUID | FK -> users.id |
| query_text | TEXT | Original natural language query |
| filters | JSONB | Filters applied to this search |
| loops_completed | INTEGER | How many iterations ran |
| total_cards_evaluated | INTEGER | |
| top_cards | JSONB | Final ranked results (card IDs + scores) |
| status | VARCHAR | completed, cancelled, error |
| created_at | TIMESTAMP | |
| completed_at | TIMESTAMP | |

---

## WebSocket Protocol

### Connection

```
ws://host/ws/search
```

### Client -> Server Messages

```typescript
// v1: only cancel is implemented
// Future: feedback, card_vote, override_decision

{ type: "start_search", query: string, filters: FilterState }
{ type: "cancel" }

// Future human-in-the-loop messages:
// { type: "feedback", content: string }
// { type: "card_vote", card_id: string, vote: "up" | "down" }
// { type: "override_decision", action: "continue" | "stop" }
```

### Server -> Client Messages

```typescript
{ type: "search_started", max_loops: number }
{ type: "loop_started", iteration: number }
{ type: "query_generated", query: string, explanation: string }
{ type: "cards_found", total_returned: number, new_cards: number, cached: number }
{ type: "evaluation_progress", cards_evaluated: number, total_cards: number }
{ type: "evaluation_complete", stats: EvalStats }
{ type: "decision", should_continue: boolean, reasoning: string }
{ type: "search_complete", top_cards: CardResult[], total_loops: number }
{ type: "error", message: string, recoverable: boolean }
{ type: "cancelled" }
```

---

## Error Handling (v1)

| Scenario | Behavior |
|---|---|
| Scryfall down | Keep using the saved card copy, retry in 15 minutes |
| No card copy yet | Wait up to 3 minutes, then tell the visitor the cards are still loading |
| Planning or rethinking fails | Search the player's own words, or carry on with earlier angles |
| Some cards can't be judged | Leave them out and judge the rest |
| A whole round can't be judged | Surface error to user, stop search, keep what was found |
| Rate limits and server errors | Retry with exponential backoff, honoring `Retry-After` |
| Writing reasons fails | Show a one-line reason from the judgment instead |
| Multiple simultaneous searches | Blocked — one active search per user |

---

## Docker Setup

`docker-compose.prod.yml` runs the public site on one machine; see "Hosting it yourself" in
README.md. The file below is for development.

### docker-compose.yml

Three services:

```yaml
services:
  db:
    image: postgres:16
    environment:
      POSTGRES_DB: mtg_search
      POSTGRES_USER: ${DB_USER}
      POSTGRES_PASSWORD: ${DB_PASSWORD}
    volumes:
      - pgdata:/var/lib/postgresql/data
    ports:
      - "127.0.0.1:${DB_PORT:-5432}:5432"

  backend:
    build: ./backend
    environment:
      DATABASE_URL: postgresql+asyncpg://${DB_USER}:${DB_PASSWORD}@db:5432/mtg_search
      DECISION_API_KEY: ${DECISION_API_KEY:-}
      CARD_DATA_DIR: /var/lib/mtg-cards
      GOOGLE_CLIENT_ID: ${GOOGLE_CLIENT_ID}
      GOOGLE_CLIENT_SECRET: ${GOOGLE_CLIENT_SECRET}
      JWT_SECRET: ${JWT_SECRET}
    volumes:
      - carddata:/var/lib/mtg-cards
    ports:
      - "8000:8000"
    depends_on:
      - db

  frontend:
    build: ./frontend
    environment:
      VITE_API_URL: http://localhost:8000
      VITE_WS_URL: ws://localhost:8000
      VITE_GOOGLE_CLIENT_ID: ${GOOGLE_CLIENT_ID}
    ports:
      - "3000:3000"
    depends_on:
      - backend

volumes:
  pgdata:
  carddata:
```

### Environment Variables

Local secrets live outside the repo. Docker Compose is always invoked through
`scripts/compose.sh`, which passes `--env-file` pointing at
`$WORKTREE_SECRET_ROOT/mtg-search-agent/.env`. If `WORKTREE_SECRET_ROOT` is not
set, it defaults to `$HOME/.config/worktree-secrets`.

Gitleaks runs in CI and as a pre-commit hook to catch committed secrets. Scanner
findings must be treated as leaked credentials: rotate the value at the provider
or secret source, then remove the unsafe text from the repository surface. Do not
commit real `.env` files, tokens, database URLs with passwords, or screenshots
containing credentials.

```
# Database
DB_USER=mtg_search
DB_PASSWORD=<secure_password>

# OpenRouter
DECISION_API_KEY=<your_key>

# Google OAuth
GOOGLE_CLIENT_ID=<from_google_console>
GOOGLE_CLIENT_SECRET=<from_google_console>

# Who may sign in: everyone, or only these
OPEN_SIGNUP=false
BETA_WHITELIST_EMAILS=<comma_separated_emails>

# JWT
JWT_SECRET=<random_256bit_secret>
AUTH_COOKIE_SECURE=true
```

---

## API Endpoints

### Auth

| Method | Path | Description |
|---|---|---|
| POST | `/api/auth/google/callback` | Exchange Google auth code for JWT |
| POST | `/api/auth/refresh` | Refresh access token |
| POST | `/api/auth/logout` | Delete refresh cookie |
| GET | `/api/auth/me` | Get current user info |
| DELETE | `/api/auth/me` | Delete the account and everything saved under it. 409 while a search is running |

### Search

| Method | Path | Description |
|---|---|---|
| GET | `/api/search/history` | Get user's search history |
| GET | `/api/search/{session_id}` | Get a specific search session's results |

Search initiation happens over WebSocket, not REST.

### Preferences

| Method | Path | Description |
|---|---|---|
| GET | `/api/preferences` | Get user's default filters |
| PUT | `/api/preferences` | Update user's default filters |

---

## Frontend Architecture

### Key Components

- **LandingPage**: Open to everyone. Large search box beside 12 sample cards that light up when they match what is typed and filtered. Signed-in users skip it and get the search page.
- **AppShell**: On every other page, the search box stays at the top. Searches, new or saved, and History also have `FilterRail` on the left. The site name opens an empty search page.
- **SignInPrompt**: Pop-up that asks for Google sign-in, then carries on with what the visitor was doing.
- **SearchPage**: The running or latest search, shown in a `ResultsWorkspace`. Before a search, it shows the last search with its top cards and links to earlier ones, or example searches when there are none.
- **ResultsWorkspace**: The cards that fit, as a sortable table (score, name, cost, why it fits) or as pictures. The chosen card stays in view on the right while the list scrolls. During a search that place shows the card just found. A card can be opened large (`?card=<id>` in the address), and on phones a tap does so. Picked cards can be copied as a deck list. Shared by live and past searches.
- **FilterRail / FilterBar**: Color, card type, mana cost and format, down the left of a search or in a row on the landing page. They fold behind a button in narrow windows. Edits are saved to user preferences and apply to the next search, never to the cards on screen.
- **SearchLog**: Closed drop-down listing what each round of a live search looked for. Past searches do not store this.
- **HistoryPage / PastSearchPage**: Finished searches grouped by day, and the saved cards of one of them.

### State Management

- WebSocket connection state managed via custom hook (`useSearch`)
- Filter state managed via custom hook (`useFilters`), syncs with backend preferences
- `SearchProvider` holds both, so a search keeps running while the user moves between pages
- Auth state managed via context provider (`AuthProvider`)

### Type Generation

TypeScript types are generated from Pydantic schemas via `scripts/gen_types.py`. The script calls `TypeAdapter(T).json_schema(mode="serialization")` on every type in `backend/app/schemas/`, merges the results into a single JSON Schema document, and pipes it through `json-schema-to-typescript` to produce `frontend/src/types/generated.ts`. Run `just gen-types` after modifying any backend schema. A pre-commit hook (scoped to `backend/app/schemas/`) and a dedicated CI job enforce that `generated.ts` stays in sync.

---

## Future Considerations (Not v1)

These are explicitly out of scope for v1 but the architecture accommodates them:

- **Human-in-the-loop**: WebSocket protocol already defines message types for feedback, card voting, and decision overrides. Backend orchestrator can be extended to pause and wait for user input between loops.
- **Commander input**: Store commander card in search session, enrich evaluation prompt with commander synergy context.
- **Public user registration**: Open up Google OAuth to new signups, add onboarding flow.
- **Additional OAuth providers**: Discord (popular in MTG community), GitHub.
- **Saved card lists / deck building**: Users bookmark cards from search results.
- **Search analytics**: Track which queries and filters produce the best results, use for prompt improvement.
