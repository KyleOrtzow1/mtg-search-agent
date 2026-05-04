import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../src/App';
import type { SearchResultItem, SearchSessionSummary } from '../src/types/generated';

const DEFAULT_USER = {
	id: 'user-1',
	email: 'beta@example.com',
	name: 'Beta Tester',
	avatar_url: null,
};

interface PaginatedData<T> {
	items: T[];
	total: number;
}

interface FetchMockConfig {
	historyErrors?: Set<number>;
	historyPages?: Record<number, PaginatedData<SearchSessionSummary>>;
	cardErrors?: Set<string>;
	cardPages?: Record<string, PaginatedData<SearchResultItem>>;
	cardResponses?: Record<string, Promise<Response>>;
}

function jsonResponse(body: unknown, init?: ResponseInit): Response {
	return new Response(JSON.stringify(body), {
		headers: { 'Content-Type': 'application/json' },
		status: 200,
		...init,
	});
}

function deferredResponse() {
	let resolve!: (response: Response) => void;
	let reject!: (error?: unknown) => void;
	const promise = new Promise<Response>((res, rej) => {
		resolve = res;
		reject = rej;
	});

	return { promise, resolve, reject };
}

function makePreviewCard(
	overrides: Partial<SearchSessionSummary['top_card_previews'][number]> = {}
): SearchSessionSummary['top_card_previews'][number] {
	return {
		id: 'preview-1',
		name: 'Shadow-Core Infiltrator',
		mana_cost: '{1}{U}',
		type_line: 'Creature - Rogue',
		oracle_text: 'Flash',
		colors: ['U'],
		color_identity: ['U'],
		cmc: 2,
		power: null,
		toughness: null,
		loyalty: null,
		image_uris: { small: 'https://example.com/preview-1-small.jpg' },
		card_faces: undefined,
		power_score: 9.4,
		relevant: true,
		reasoning: 'Strong fit.',
		...overrides,
	};
}

function makeSession(overrides: Partial<SearchSessionSummary> = {}): SearchSessionSummary {
	return {
		id: 'session-1',
		query_text: 'Aggro Dimir synergies',
		filters: {
			colors: [],
			format: null,
			maxCmc: null,
			cardTypes: [],
			colorFilterMode: 'identity',
		},
		status: 'completed',
		created_at: '2026-04-21T20:00:00.000Z',
		completed_at: '2026-04-21T20:05:00.000Z',
		loops_completed: 3,
		total_cards_evaluated: 28,
		top_card_previews: [makePreviewCard()],
		total_tokens: 1450,
		total_cost_usd: 0.1234,
		...overrides,
	};
}

function makeHistoryCard(overrides: Partial<SearchResultItem> = {}): SearchResultItem {
	return {
		card_id: 'card-1',
		name: 'Shadow-Core Infiltrator',
		mana_cost: '{1}{U}',
		type_line: 'Creature - Rogue',
		oracle_text: 'Flash',
		colors: ['U'],
		color_identity: ['U'],
		cmc: 2,
		power: null,
		toughness: null,
		loyalty: null,
		image_uris: null,
		card_faces: undefined,
		power_score: 9.4,
		relevant: true,
		reasoning: 'Strong fit.',
		...overrides,
	};
}

function buildFetchMock({
	historyErrors = new Set<number>(),
	historyPages = {},
	cardErrors = new Set<string>(),
	cardPages = {},
	cardResponses = {},
}: FetchMockConfig = {}) {
	return vi.fn(async (input: RequestInfo | URL) => {
		const url = new URL(input.toString());

		if (url.pathname.endsWith('/api/auth/refresh'))
			return jsonResponse({ access_token: 'token-123' });
		if (url.pathname.endsWith('/api/auth/me')) return jsonResponse(DEFAULT_USER);

		if (url.pathname.endsWith('/api/search/history')) {
			const offset = Number(url.searchParams.get('offset') ?? '0');
			if (historyErrors.has(offset)) return new Response('Server error', { status: 500 });

			const page = historyPages[offset] ?? { items: [], total: 0 };
			return jsonResponse({ items: page.items, total: page.total, limit: 20, offset });
		}

		const cardsMatch = url.pathname.match(/\/api\/search\/([^/]+)\/cards$/);
		if (cardsMatch) {
			const sessionId = cardsMatch[1];
			const offset = Number(url.searchParams.get('offset') ?? '0');
			const key = `${sessionId}:${offset}`;

			if (cardResponses[key]) return cardResponses[key];
			if (cardErrors.has(key)) return new Response('Server error', { status: 500 });

			const page = cardPages[key] ?? { items: [], total: 0 };
			return jsonResponse({ items: page.items, total: page.total, limit: 50, offset });
		}

		return new Response('Not Found', { status: 404 });
	});
}

function renderHistory(fetchMock: ReturnType<typeof buildFetchMock>) {
	vi.stubGlobal('fetch', fetchMock);
	window.history.replaceState({}, '', '/history');
	return render(<App />);
}

describe('History page', () => {
	beforeEach(() => {
		localStorage.clear();
		window.history.replaceState({}, '', '/');
	});

	afterEach(() => {
		localStorage.clear();
		vi.unstubAllGlobals();
	});

	it('renders the empty history state alongside the idle viewing prompt', async () => {
		renderHistory(buildFetchMock());

		expect(await screen.findByRole('heading', { name: 'Search history' })).toBeInTheDocument();
		expect(await screen.findByText('No searches yet')).toBeInTheDocument();
		expect(screen.getByRole('heading', { name: 'Select a session' })).toBeInTheDocument();
		expect(screen.getByText('Nothing loaded yet')).toBeInTheDocument();
	});

	it('renders the history failure state when the initial fetch fails', async () => {
		renderHistory(buildFetchMock({ historyErrors: new Set([0]) }));

		expect(await screen.findByRole('alert')).toHaveTextContent('Failed to load search history.');
		expect(screen.getByRole('heading', { name: 'Select a session' })).toBeInTheDocument();
	});

	it('renders compact session rows with thumbnails and without session metadata chips', async () => {
		const session = makeSession({
			top_card_previews: [
				makePreviewCard({
					id: 'preview-1',
					name: 'Shadow-Core Infiltrator',
					image_uris: {
						small: 'https://example.com/shadow-core-small.jpg',
						normal: 'https://example.com/shadow-core-normal.jpg',
					},
				}),
				makePreviewCard({
					id: 'preview-2',
					name: 'Mana-Vault Siphon',
					image_uris: { small: 'https://example.com/mana-vault-small.jpg' },
				}),
				makePreviewCard({
					id: 'preview-3',
					name: 'Spectral Galleon',
					image_uris: { small: 'https://example.com/spectral-galleon-small.jpg' },
				}),
				makePreviewCard({
					id: 'preview-4',
					name: 'Fourth Card',
					image_uris: { small: 'https://example.com/fourth-card-small.jpg' },
				}),
			],
		});

		renderHistory(
			buildFetchMock({
				historyPages: {
					0: { items: [session], total: 1 },
				},
			})
		);

		const row = await screen.findByRole('button', { name: /Aggro Dimir synergies/i });
		const thumbnails = Array.from(row.querySelectorAll('img'));

		expect(thumbnails).toHaveLength(3);
		expect(thumbnails[0]).toHaveAttribute('src', 'https://example.com/shadow-core-small.jpg');
		expect(thumbnails[1]).toHaveAttribute('src', 'https://example.com/mana-vault-small.jpg');
		expect(thumbnails[2]).toHaveAttribute('src', 'https://example.com/spectral-galleon-small.jpg');
		expect(screen.queryByText('Completed')).not.toBeInTheDocument();
		expect(screen.queryByText('3 loops')).not.toBeInTheDocument();
		expect(screen.queryByText('28 cards')).not.toBeInTheDocument();
		expect(screen.queryByText(/Leads:/i)).not.toBeInTheDocument();
		expect(screen.queryByText('Shadow-Core Infiltrator')).not.toBeInTheDocument();
	});

	it('loads more sessions and more cards for the selected session', async () => {
		const firstSession = makeSession({ id: 'session-a', query_text: 'Aggro Dimir synergies' });
		const secondSession = makeSession({ id: 'session-b', query_text: 'Control-heavy artifacts' });
		const thirdSession = makeSession({ id: 'session-c', query_text: 'Mono-Green Ramp Utility' });
		const fetchMock = buildFetchMock({
			historyPages: {
				0: { items: [firstSession, secondSession], total: 3 },
				20: { items: [thirdSession], total: 3 },
			},
			cardPages: {
				'session-a:0': {
					items: [
						makeHistoryCard({ card_id: 'card-1', name: 'Shadow-Core Infiltrator' }),
						makeHistoryCard({ card_id: 'card-2', name: 'Mana-Vault Siphon', power_score: 8.8 }),
					],
					total: 3,
				},
				'session-a:50': {
					items: [
						makeHistoryCard({ card_id: 'card-3', name: 'Spectral Galleon', power_score: 8.1 }),
					],
					total: 3,
				},
			},
		});

		renderHistory(fetchMock);
		const user = userEvent.setup();

		expect(
			await screen.findByRole('button', { name: /Aggro Dimir synergies/i })
		).toBeInTheDocument();

		await user.click(screen.getByRole('button', { name: 'Load more sessions' }));
		expect(
			await screen.findByRole('button', { name: /Mono-Green Ramp Utility/i })
		).toBeInTheDocument();

		await user.click(screen.getByRole('button', { name: /Aggro Dimir synergies/i }));
		expect(
			await screen.findByRole('heading', { name: 'Aggro Dimir synergies' })
		).toBeInTheDocument();
		expect(
			await screen.findByRole('heading', { name: 'Shadow-Core Infiltrator' })
		).toBeInTheDocument();
		expect(screen.getByRole('heading', { name: 'Mana-Vault Siphon' })).toBeInTheDocument();

		await user.click(screen.getByRole('button', { name: 'Load more cards' }));
		expect(await screen.findByRole('heading', { name: 'Spectral Galleon' })).toBeInTheDocument();
	});

	it('keeps the selected session open while more history pages load', async () => {
		const firstSession = makeSession({ id: 'session-a', query_text: 'Aggro Dimir synergies' });
		const secondSession = makeSession({ id: 'session-b', query_text: 'Control-heavy artifacts' });
		const thirdSession = makeSession({ id: 'session-c', query_text: 'Mono-Green Ramp Utility' });
		const fetchMock = buildFetchMock({
			historyPages: {
				0: { items: [firstSession, secondSession], total: 3 },
				20: { items: [thirdSession], total: 3 },
			},
			cardPages: {
				'session-b:0': {
					items: [makeHistoryCard({ card_id: 'card-7', name: 'Control Prism' })],
					total: 1,
				},
			},
		});

		renderHistory(fetchMock);
		const user = userEvent.setup();

		expect(
			await screen.findByRole('button', { name: /Control-heavy artifacts/i })
		).toBeInTheDocument();
		await user.click(screen.getByRole('button', { name: /Control-heavy artifacts/i }));

		expect(
			await screen.findByRole('heading', { name: 'Control-heavy artifacts' })
		).toBeInTheDocument();
		expect(await screen.findByRole('heading', { name: 'Control Prism' })).toBeInTheDocument();

		await user.click(screen.getByRole('button', { name: 'Load more sessions' }));

		expect(
			await screen.findByRole('button', { name: /Mono-Green Ramp Utility/i })
		).toBeInTheDocument();
		expect(screen.getByRole('heading', { name: 'Control-heavy artifacts' })).toBeInTheDocument();
		expect(screen.getByRole('heading', { name: 'Control Prism' })).toBeInTheDocument();
	});

	it('ignores stale card responses when switching sessions quickly', async () => {
		const firstSession = makeSession({ id: 'session-a', query_text: 'Aggro Dimir synergies' });
		const secondSession = makeSession({ id: 'session-b', query_text: 'Control-heavy artifacts' });
		const firstDeferred = deferredResponse();
		const secondDeferred = deferredResponse();
		const fetchMock = buildFetchMock({
			historyPages: {
				0: { items: [firstSession, secondSession], total: 2 },
			},
			cardResponses: {
				'session-a:0': firstDeferred.promise,
				'session-b:0': secondDeferred.promise,
			},
		});

		renderHistory(fetchMock);
		const user = userEvent.setup();

		expect(
			await screen.findByRole('button', { name: /Aggro Dimir synergies/i })
		).toBeInTheDocument();

		await user.click(screen.getByRole('button', { name: /Aggro Dimir synergies/i }));
		await user.click(screen.getByRole('button', { name: /Control-heavy artifacts/i }));

		secondDeferred.resolve(
			jsonResponse({
				items: [makeHistoryCard({ card_id: 'card-b-1', name: 'Control Prism' })],
				total: 1,
				limit: 50,
				offset: 0,
			})
		);

		expect(
			await screen.findByRole('heading', { name: 'Control-heavy artifacts' })
		).toBeInTheDocument();
		expect(await screen.findByRole('heading', { name: 'Control Prism' })).toBeInTheDocument();

		firstDeferred.resolve(
			jsonResponse({
				items: [makeHistoryCard({ card_id: 'card-a-1', name: 'Shadow-Core Infiltrator' })],
				total: 1,
				limit: 50,
				offset: 0,
			})
		);

		await waitFor(() => {
			expect(screen.getByRole('heading', { name: 'Control-heavy artifacts' })).toBeInTheDocument();
			expect(screen.getByRole('heading', { name: 'Control Prism' })).toBeInTheDocument();
			expect(
				screen.queryByRole('heading', { name: 'Shadow-Core Infiltrator' })
			).not.toBeInTheDocument();
		});
	});
});
