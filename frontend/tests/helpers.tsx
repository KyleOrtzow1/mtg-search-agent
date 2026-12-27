import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import App from '../src/App';
import { takeGoogleReturn } from '../src/auth/googleRedirect';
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
	return { api, ...render(<App googleReturn={takeGoogleReturn()} />) };
}

/** Taps "Continue with Google" and gives back the address the browser was sent to. */
export async function leaveForGoogle(): Promise<URL> {
	vi.stubEnv('VITE_GOOGLE_CLIENT_ID', 'test-client');
	const assign = vi.spyOn(window.location, 'assign').mockImplementation(() => {});
	await userEvent
		.setup()
		.click(await screen.findByRole('button', { name: 'Continue with Google' }));
	const [address] = assign.mock.lastCall ?? [];
	assign.mockRestore();
	return new URL(String(address));
}

/** Signs in with Google and comes back with its answer, which opens the site afresh. */
export async function signInWithGoogle(
	api: ReturnType<typeof fakeApi>,
	answer: Record<string, string> = { code: 'code' }
) {
	const google = await leaveForGoogle();
	cleanup();
	const state = google.searchParams.get('state') ?? '';
	return renderApp(`/signed-in?${new URLSearchParams({ state, ...answer })}`, api);
}
