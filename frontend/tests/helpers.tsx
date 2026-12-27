import { render } from '@testing-library/react';
import { vi } from 'vitest';
import App from '../src/App';
import type {
	CardResult,
	FilterState,
	SearchResultItem,
	SearchSessionSummary,
	UsageSummary,
} from '../src/types/generated';

export const USER = {
	id: 'user-1',
	email: 'player@example.com',
	name: 'Test Player',
	avatar_url: null,
};

export const NO_FILTERS: FilterState = {
	colors: [],
	format: null,
	maxCmc: null,
	cardTypes: [],
	colorFilterMode: 'identity',
};

const NO_USAGE = { total_tokens: 0, total_cost_usd: 0 };
export const USAGE: UsageSummary = {
	all_time: NO_USAGE,
	last_30_days: NO_USAGE,
	last_7_days: NO_USAGE,
	last_24_hours: NO_USAGE,
};

export function makeCard(id: string, overrides: Partial<CardResult> = {}): CardResult {
	return {
		id,
		name: `Card ${id}`,
		mana_cost: '{1}{B}',
		type_line: 'Creature — Zombie',
		oracle_text: 'Sacrifice a creature: Scry 1.',
		colors: ['B'],
		color_identity: ['B'],
		cmc: 2,
		power: '1',
		toughness: '1',
		loyalty: null,
		image_uris: {
			art_crop: `https://img.example/${id}-art.jpg`,
			normal: `https://img.example/${id}.jpg`,
		},
		card_faces: [],
		power_score: 7,
		relevant: true,
		reasoning: `Reason for ${id}.`,
		...overrides,
	};
}

export function toSavedCard({ id, ...card }: CardResult): SearchResultItem {
	return {
		...card,
		card_id: id,
		mana_cost: card.mana_cost ?? '',
		oracle_text: card.oracle_text ?? '',
		power: card.power ?? null,
		toughness: card.toughness ?? null,
		loyalty: card.loyalty ?? null,
		image_uris: card.image_uris ?? null,
	};
}

export function makeSession(
	id: string,
	overrides: Partial<SearchSessionSummary> = {}
): SearchSessionSummary {
	return {
		id,
		query_text: `Search ${id}`,
		filters: NO_FILTERS,
		status: 'completed',
		created_at: new Date().toISOString(),
		completed_at: null,
		loops_completed: 1,
		total_cards_evaluated: 12,
		top_card_previews: [makeCard('preview')],
		...overrides,
	};
}

export function pageOf<T>(items: T[], total = items.length) {
	return { items, total, limit: 50, offset: 0 };
}

export function json(body: unknown, status = 200): Response {
	return new Response(JSON.stringify(body), {
		headers: { 'Content-Type': 'application/json' },
		status,
	});
}

type Handler = (url: URL, init?: RequestInit) => Response | Promise<Response>;

interface FakeApiOptions {
	signedIn?: boolean;
	/** Answers by "METHOD /path", used before the defaults. */
	routes?: Record<string, Handler>;
}

/** A stand-in for the backend that remembers whether the user is signed in. */
export function fakeApi({ signedIn = false, routes = {} }: FakeApiOptions = {}) {
	let isSignedIn = signedIn;
	const defaults: Record<string, Handler> = {
		'POST /api/auth/refresh': () =>
			isSignedIn ? json({ access_token: 'token' }) : json({ detail: 'No refresh token' }, 401),
		'GET /api/auth/me': () => json(USER),
		'POST /api/auth/google/callback': () => {
			isSignedIn = true;
			return json({ access_token: 'token', user: USER });
		},
		'POST /api/auth/logout': () => {
			isSignedIn = false;
			return json(null);
		},
		'GET /api/preferences': () => json(NO_FILTERS),
		'PUT /api/preferences': () => json(NO_FILTERS),
		'GET /api/search/history': () => json(pageOf([])),
		'GET /api/usage/summary': () => json(USAGE),
	};
	return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
		const url = new URL(input.toString());
		const key = `${init?.method ?? 'GET'} ${url.pathname}`;
		const handler = routes[key] ?? defaults[key];
		return handler ? handler(url, init) : json({ detail: 'Not found' }, 404);
	});
}

export function renderApp(path: string, api = fakeApi()) {
	vi.stubGlobal('fetch', api);
	window.history.replaceState({}, '', path);
	return { api, ...render(<App />) };
}

/** Makes the Google pop-up answer at once, with a code or with an error type. */
export function installGoogle({ failWith }: { failWith?: string } = {}) {
	vi.stubEnv('VITE_GOOGLE_CLIENT_ID', 'test-client');
	window.google = {
		accounts: {
			oauth2: {
				initCodeClient: ({ callback, error_callback }) => ({
					requestCode: () =>
						failWith ? error_callback?.({ type: failWith }) : callback({ code: 'code' }),
				}),
			},
		},
	};
}

/** Collects Google's script tags without requesting them, so a test decides how each one ends. */
export function holdGoogleScript(): HTMLScriptElement[] {
	vi.stubEnv('VITE_GOOGLE_CLIENT_ID', 'test-client');
	const scripts: HTMLScriptElement[] = [];
	vi.spyOn(document.head, 'append').mockImplementation((...nodes) => {
		scripts.push(...(nodes as HTMLScriptElement[]));
	});
	return scripts;
}
