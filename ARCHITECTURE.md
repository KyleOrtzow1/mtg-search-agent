# MTG Search Agent v2 — Architecture Document

## Overview

A web application that converts natural language queries into Scryfall API searches, iteratively refining results using LLM-powered evaluation. Users describe what kind of Magic: The Gathering cards they want in plain English, and the system finds the most relevant, highest-quality cards through an intelligent search loop.

### Key Principles

- **LLM calls, not agents.** Use the OpenAI SDK directly with Pydantic structured outputs. No agent frameworks (no PydanticAI, LangChain, or LangGraph).
- **Statistical feedback over vibes.** The refinement loop is driven by computed metrics, not vague LLM summaries.
- **LLM-based stop/continue decisions.** No hard thresholds — an LLM reasons about whether the search is complete using stats + query context.
- **Designed for human-in-the-loop.** WebSocket-first architecture supports bidirectional communication, even though v1 only implements cancel.

---

## Tech Stack

| Layer | Technology |
|---|---|
| **Frontend** | React + TypeScript |
| **Backend** | FastAPI (Python, async) |
| **Database** | PostgreSQL |
| **ORM** | SQLAlchemy (async) |
| **LLM Provider** | OpenAI (raw SDK, structured outputs) |
| **HTTP Client** | httpx (async) |
| **Auth** | Google OAuth 2.0 |
| **Real-time** | WebSocket |
| **Containerization** | Docker + docker-compose |
| **Tag Matching** | thefuzz (fuzzy string matching) |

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
│   │   ├── auth/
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
│   │   ├── search/                 # Core search logic
│   │   │   ├── orchestrator.py     # Main search loop
│   │   │   ├── query_generator.py  # LLM: natural language -> Scryfall syntax
│   │   │   ├── evaluator.py        # LLM: card relevance + power scoring
│   │   │   ├── decision.py         # LLM: stop/continue decision
│   │   │   └── stats.py            # Statistical computation module
│   │   │
│   │   ├── scryfall/               # Scryfall API integration
│   │   │   ├── client.py           # Async httpx client with rate limiting
│   │   │   └── tag_search.py       # Fuzzy tag matching tool
│   │   │
│   │   ├── api/                    # REST API routes
│   │   │   ├── search.py           # Search endpoints
│   │   │   ├── preferences.py      # User preferences CRUD
│   │   │   └── history.py          # Search history endpoints
│   │   │
│   │   └── ws/                     # WebSocket handlers
│   │       └── search.py           # Search progress streaming
│   │
│   ├── data/
│   │   └── tags.json               # Static fallback tag list
│   └── scripts/
│       └── seed_admin.py           # Create initial admin user (dev setup)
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
│       │   ├── SearchLog.tsx        # Closed drop-down with the Scryfall queries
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

```python
# LLM Models
QUERY_GENERATOR_MODEL = "gpt-5.4"            # Query generation + stop/continue
EVALUATION_MODEL = "gpt-5.4-nano"             # Card evaluation (high volume)

# Search Loop
MAX_SEARCH_LOOPS = 5                          # Hard cap on refinement iterations

# Evaluation
EVALUATION_BATCH_SIZE = 10                    # Cards per LLM batch
EVALUATION_MAX_CONCURRENCY = 100              # Concurrent evaluation LLM calls
MAX_EVALUATED_CARDS_PER_LOOP = 2000           # Max new cards evaluated per loop
EVALUATION_MAX_RETRIES = 1                    # Retry attempts per evaluation batch
EVALUATION_RETRY_BACKOFF_SECONDS = 1.0        # Base retry delay; Retry-After wins
MAX_RESULTS_PER_SEARCH = 10000                # Max cards fetched from Scryfall

# Scryfall
SCRYFALL_RATE_LIMIT_MS = 100                  # Minimum ms between Scryfall requests
SCRYFALL_MAX_PAGES = 10                       # Max pagination pages per query

# Results
TOP_CARDS_TO_DISPLAY = 10                     # Cards shown in final results

# Tag Search
TAG_FUZZY_THRESHOLD = 60                      # Minimum fuzzy match score (0-100)
TAG_MAX_RESULTS = 10                          # Max tag suggestions per lookup
```

---

## Core Architecture

### The Search Loop

```
User submits: natural language query + filters (color, format, cmc, etc.)
                          |
                          v
              ┌───────────────────────┐
              │   QUERY GENERATOR     │
              │   (gpt-5.4-mini)      │
              │                       │
              │ Inputs:               │
              │ - User query          │
              │ - Fixed filters       │
              │ - Previous queries    │
              │ - Stats feedback      │
              │                       │
              │ Tool: tag_search      │
              │                       │
              │ Output: Scryfall      │
              │ query syntax          │
              └───────────┬───────────┘
                          |
                          v
              ┌───────────────────────┐
              │   FILTER INJECTION    │
              │   (deterministic)     │
              │                       │
              │ Prepend user filters  │
              │ to LLM-generated      │
              │ query string          │
              │ e.g. "ci<=wr cmc<=3"  │
              │ + LLM query           │
              └───────────┬───────────┘
                          |
                          v
              ┌───────────────────────┐
              │   SCRYFALL SEARCH     │
              │   (async httpx)       │
              │                       │
              │ - Rate limited        │
              │ - Paginated           │
              │ - Max 500 results     │
              └───────────┬───────────┘
                          |
                          v
              ┌───────────────────────┐
              │   CACHE CHECK         │
              │   (deterministic)     │
              │                       │
              │ Separate new cards    │
              │ from already-scored   │
              │ cards                 │
              └───────────┬───────────┘
                          |
                          v
              ┌───────────────────────┐
              │   CARD EVALUATOR      │
              │   (gpt-5.4-nano)      │
              │                       │
              │ Parallel batches of   │
              │ 10 cards              │
              │                       │
              │ Per card output:      │
              │ - relevant: bool      │
              │ - power_score: 1-10   │
              │ - reasoning: string   │
              └───────────┬───────────┘
                          |
                          v
              ┌───────────────────────┐
              │   STATS COMPUTATION   │
              │   (deterministic)     │
              │                       │
              │ Compute metrics from  │
              │ evaluation results    │
              │ (see Stats Payload)   │
              └───────────┬───────────┘
                          |
                          v
              ┌───────────────────────┐
              │   STOP/CONTINUE       │
              │   DECISION            │
              │   (gpt-5.4-mini)      │
              │                       │
              │ Inputs:               │
              │ - Original query      │
              │ - Stats payload       │
              │ - Loop iteration #    │
              │ - What changed since  │
              │   last loop           │
              │                       │
              │ Output:               │
              │ - continue: bool      │
              │ - reasoning: string   │
              │ - refinement_hints:   │
              │   list[str]           │
              └───────────┬───────────┘
                          |
                    ┌─────┴─────┐
                    |           |
                 CONTINUE      STOP
                    |           |
                    v           v
              Loop back to    Return top
              Query Generator cards ranked
              with stats +    by power_score
              hints           (relevant only)
```

### Stats Payload

Computed after each evaluation pass. Fed to both the stop/continue decision and the query generator.

```python
class EvalStats(BaseModel):
    # Volume metrics
    total_returned: int           # Raw Scryfall result count
    new_cards_evaluated: int      # Cards not previously in cache
    cache_hit_count: int          # Cards already scored from prior loops

    # Relevance metrics
    relevant_count: int           # Cards marked relevant=True
    relevant_percentage: float    # relevant_count / total evaluated

    # Score metrics (relevant cards only)
    avg_score_relevant: float     # Average power score of relevant cards
    avg_score_top_10_pct: float   # Average power score of top 10% relevant
    score_distribution: dict      # {"1-3": n, "4-6": n, "7-10": n}

    # Card characteristic metrics (relevant cards only)
    avg_cmc_relevant: float       # Average mana value
    color_distribution: dict      # {"W": n, "U": n, "B": n, "R": n, "G": n, "C": n}
    type_breakdown: dict          # {"Creature": n, "Instant": n, "Sorcery": n, ...}
```

---

## LLM Calls

All LLM interactions use the OpenAI Python SDK with Pydantic structured outputs. No agent frameworks.

### 1. Query Generator

```python
# Model: gpt-5.4-mini
# Tool: tag_search (fuzzy matching against Scryfall tags)
# Input: user query + filters context + previous queries + stats feedback
# Output: structured Scryfall query syntax

class GeneratedQuery(BaseModel):
    query: str                    # Scryfall search syntax
    explanation: str              # Why this query was chosen
```

**Prompt context includes:**
- The user's natural language query
- Fixed filters (already applied, do not duplicate in query)
- List of previous queries tried this session
- Stats from last evaluation (if not first loop)
- Refinement hints from stop/continue decision (if not first loop)

### 2. Card Evaluator

```python
# Model: gpt-5.4-nano
# No tools
# Input: card data + original user query
# Output: batch of evaluations

class CardEvaluation(BaseModel):
    card_id: str
    card_name: str
    relevant: bool                # Does this card match the user's intent?
    power_score: int              # 1-10, how good is this card FOR THIS QUERY
    reasoning: str                # Brief explanation

class BatchEvaluationResult(BaseModel):
    evaluations: list[CardEvaluation]
```

**Evaluation criteria:**
- `relevant`: Does this card match what the user asked for?
- `power_score`: How good is this card *in the context of the user's query*? Not generic power level — a card's score depends on what the user is trying to do.

### Decision-model scorer (built, not used by live searches yet)

`app/search/scorer.py` replaces the evaluator in the planned search loop. It asks a decision
model typed questions and gets probabilities back, with no written text.

- `score_cards` labels each card `does`, `helps` or `neither` for the search and answers a few
  yes/no checks. Cards it can't judge are returned separately, never dropped silently.
- `rank_finalists` compares the best cards side by side. Fit decides which cards belong, and
  quality for the job decides their order. Card prices in money play no part.
- `app/search/decision_client.py` calls OpenRouter's `/decisions` endpoint.
  `DECISION_PROVIDER=fal` sends the same requests through fal.

`backend/evals/` holds the labelled test searches and explains how to compare models.

### 3. Stop/Continue Decision

```python
# Model: gpt-5.4-mini
# No tools
# Input: original query + stats + loop history
# Output: decision

class SearchDecision(BaseModel):
    should_continue: bool
    reasoning: str
    refinement_hints: list[str]   # Suggestions for query generator (if continuing)
```

**Decision context includes:**
- The original user query (so LLM understands specificity/niche-ness)
- Full stats payload
- Current loop iteration number
- Delta from previous loop (new good cards found? or just rehashing?)

---

## User Filters

Persistent dropdowns on the frontend that apply to every search. Filters are handled at two levels:

### 1. Deterministic injection into Scryfall query

User filter selections map directly to Scryfall syntax and are prepended to the LLM-generated query:

| Filter | Scryfall Syntax |
|---|---|
| Color Identity: W, R | `ci<=wr` |
| Format: Commander | `legal:commander` |
| CMC: <= 3 | `cmc<=3` |
| Type: Creature | `t:creature` |

### 2. Context in LLM prompt

The query generator is told which filters are already applied so it doesn't duplicate them and understands the constraints when refining:

```
Fixed filters (already applied to every search, do not duplicate):
  - Color identity: White, Red
  - Format: Commander
  - CMC: <= 3
Generate only the additional Scryfall search terms.
```

### Supported Filters (v1)

- **Color Identity**: Multi-select (W, U, B, R, G, Colorless)
- **Format**: Dropdown (Commander, Standard, Modern, Pioneer, Legacy, Vintage, Pauper, etc. — all Scryfall-supported formats)
- **Max CMC**: Number input or dropdown
- **Card Type**: Multi-select (Creature, Instant, Sorcery, Enchantment, Artifact, Planeswalker, Land)

### Input Bounds

Search requests are validated before query generation, Scryfall requests, or LLM evaluation:

- Query text is trimmed, must be non-empty, and is capped by `SEARCH_QUERY_MAX_LENGTH` (`500` by default).
- `max_cmc` must be non-negative.
- Color and card type lists cannot exceed the supported enum sizes; duplicate values are normalized.

---

## Authentication

### Google OAuth 2.0 Flow

1. The frontend opens a sign-in pop-up when a signed-out visitor searches or opens History or Settings, and starts Google sign-in from it (Google Identity Services SDK)
2. User authenticates with Google, frontend receives auth code
3. Frontend sends auth code to `POST /api/auth/google/callback`
4. Backend exchanges code with Google for user info (ID, email, name, avatar)
5. Backend creates or finds user in `users` table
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
{ type: "scryfall_results", total_returned: number, new_cards: number, cached: number }
{ type: "evaluation_progress", cards_evaluated: number, total_cards: number }
{ type: "evaluation_complete", stats: EvalStats }
{ type: "decision", should_continue: boolean, reasoning: string }
{ type: "search_complete", top_cards: CardResult[], total_loops: number }
{ type: "error", message: string, recoverable: boolean }
{ type: "cancelled" }
```

---

## Tag Search

### Startup Behavior

1. On backend startup, fetch `https://scryfall.com/docs/tagger-tags`
2. Parse oracle tag slugs from anchor hrefs (regex: `oracletag%3A|otag%3A`)
3. Store in memory as the active tag list
4. If fetch fails (Scryfall down, page format changed), fall back to bundled `data/tags.json`
5. Log which source was used

### Fuzzy Matching

- Library: `thefuzz` (maintained fork of `fuzzywuzzy`)
- Algorithm: `token_sort_ratio` for multi-word tag matching
- Threshold: configurable (default 60)
- Max results: configurable (default 10)
- Exposed to query generator LLM as a function call tool via OpenAI SDK

---

## Error Handling (v1)

| Scenario | Behavior |
|---|---|
| Scryfall down mid-search | Return cards collected so far, surface error via WebSocket |
| Scryfall returns no results | Feed "no results" as feedback to query generator, continue loop |
| OpenAI evaluation batch fails | Skip that batch, evaluate remaining, note in stats |
| OpenAI rate limit (429) | Retry with exponential backoff (3 attempts) |
| OpenAI query gen fails | Surface error to user, stop search |
| Multiple simultaneous searches | Blocked — one active search per user |

---

## Docker Setup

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
      OPENAI_API_KEY: ${OPENAI_API_KEY}
      GOOGLE_CLIENT_ID: ${GOOGLE_CLIENT_ID}
      GOOGLE_CLIENT_SECRET: ${GOOGLE_CLIENT_SECRET}
      JWT_SECRET: ${JWT_SECRET}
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

# OpenAI
OPENAI_API_KEY=<your_key>

# Google OAuth
GOOGLE_CLIENT_ID=<from_google_console>
GOOGLE_CLIENT_SECRET=<from_google_console>

# Closed beta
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
- **SearchLog**: Closed drop-down listing the Scryfall queries of a live search. Past searches do not store their queries.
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
- **Own card database**: Cache evaluated cards in Postgres. Hybrid search using local DB + Scryfall.
- **Public user registration**: Open up Google OAuth to new signups, add onboarding flow.
- **Additional OAuth providers**: Discord (popular in MTG community), GitHub.
- **Saved card lists / deck building**: Users bookmark cards from search results.
- **Search analytics**: Track which queries and filters produce the best results, use for prompt improvement.
