import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../src/App';
import { createSearchWebSocket } from '../src/api/websocket';
import type {
	ClientMessage,
	FilterState,
	ServerMessage,
	UsageSummary,
} from '../src/types/generated';

vi.mock('../src/api/websocket', () => ({
	createSearchWebSocket: vi.fn(),
}));

const DEFAULT_USER = {
	id: 'user-1',
	email: 'beta@example.com',
	name: 'Beta Tester',
	avatar_url: null,
};

const DEFAULT_FILTERS: FilterState = {
	colors: [],
	format: null,
	maxCmc: null,
	cardTypes: [],
	colorFilterMode: 'identity',
};

const DEFAULT_USAGE: UsageSummary = {
	all_time: { total_tokens: 0, total_cost_usd: 0 },
	last_30_days: { total_tokens: 0, total_cost_usd: 0 },
	last_7_days: { total_tokens: 0, total_cost_usd: 0 },
	last_24_hours: { total_tokens: 0, total_cost_usd: 0 },
};

type FetchResponse = Response | Promise<Response>;

interface FetchMockConfig {
	authenticated?: boolean;
	authRefreshResponse?: FetchResponse;
	authMeResponse?: FetchResponse;
	historyResponse?: FetchResponse;
	logoutResponse?: FetchResponse;
	preferencesResponse?: FetchResponse;
	usageResponse?: FetchResponse;
}

interface RenderRouteOptions {
	authenticated?: boolean;
	fetchMock?: ReturnType<typeof buildFetchMock>;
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
	const promise = new Promise<Response>((res) => {
		resolve = res;
	});

	return { promise, resolve };
}

function buildFetchMock({
	authenticated = false,
	authRefreshResponse,
	authMeResponse,
	historyResponse,
	logoutResponse,
	preferencesResponse,
	usageResponse,
}: FetchMockConfig = {}) {
	return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
		const url = new URL(input.toString());
		const method = init?.method ?? 'GET';

		if (url.pathname.endsWith('/api/auth/refresh')) {
			return (
				authRefreshResponse ??
				(authenticated
					? jsonResponse({ access_token: 'token-123' })
					: new Response('Unauthorized', { status: 401 }))
			);
		}
		if (url.pathname.endsWith('/api/auth/me')) {
			return authMeResponse ?? jsonResponse(DEFAULT_USER);
		}
		if (url.pathname.endsWith('/api/auth/logout') && method === 'POST') {
			return logoutResponse ?? new Response(null, { status: 204 });
		}
		if (url.pathname.endsWith('/api/preferences') && method === 'GET') {
			return preferencesResponse ?? jsonResponse(DEFAULT_FILTERS);
		}
		if (url.pathname.endsWith('/api/preferences') && method === 'PUT') {
			return jsonResponse(DEFAULT_FILTERS);
		}
		if (url.pathname.endsWith('/api/search/history')) {
			return historyResponse ?? jsonResponse({ items: [], total: 0, limit: 20, offset: 0 });
		}
		if (url.pathname.endsWith('/api/usage/summary')) {
			return usageResponse ?? jsonResponse(DEFAULT_USAGE);
		}

		return new Response('Not Found', { status: 404 });
	});
}

function renderAt(path: string, options: RenderRouteOptions = {}) {
	const { authenticated = false, fetchMock } = options;
	const resolvedFetchMock = fetchMock ?? buildFetchMock({ authenticated });
	vi.stubGlobal('fetch', resolvedFetchMock);
	window.history.replaceState({}, '', path);
	return render(<App />);
}

async function expectActiveNav(label: string) {
	await waitFor(() => {
		expect(screen.getByRole('link', { name: new RegExp(`^${label}$`, 'i') })).toHaveAttribute(
			'aria-current',
			'page'
		);
	});
}

function installSearchWebSocketMock() {
	let messageHandler: ((message: ServerMessage) => void) | null = null;
	const send = vi.fn<(message: ClientMessage) => void>();
	const close = vi.fn<() => void>();

	vi.mocked(createSearchWebSocket).mockReturnValue({
		send,
		close,
		onMessage(callback) {
			messageHandler = callback;
		},
		onError: vi.fn(),
		onClose: vi.fn(),
	});

	return {
		close,
		emit(message: ServerMessage) {
			if (!messageHandler) throw new Error('Search WebSocket handler was not registered.');
			messageHandler(message);
		},
		send,
	};
}

describe('App route regression coverage', () => {
	beforeEach(() => {
		localStorage.clear();
		window.history.replaceState({}, '', '/');
		Reflect.deleteProperty(window, 'google');
		vi.clearAllMocks();
	});

	afterEach(() => {
		localStorage.clear();
		Reflect.deleteProperty(window, 'google');
		vi.unstubAllEnvs();
		vi.unstubAllGlobals();
	});

	it.each(['/', '/history', '/settings'])(
		'redirects unauthenticated protected route %s to login',
		async (path) => {
			renderAt(path);

			expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
			expect(screen.queryByRole('navigation', { name: 'Primary' })).not.toBeInTheDocument();
		}
	);

	it('keeps the Login route outside the authenticated shell and surfaces provider errors', async () => {
		vi.stubEnv('VITE_GOOGLE_CLIENT_ID', 'test-client');
		const user = userEvent.setup();

		renderAt('/login');

		expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
		expect(screen.queryByRole('navigation', { name: 'Primary' })).not.toBeInTheDocument();

		await user.click(screen.getByRole('button', { name: /sign in with google/i }));

		expect(screen.getByRole('alert')).toHaveTextContent(
			'Google Identity Services failed to load. Refresh and try again.'
		);
	});

	it('shows protected-route loading copy while restoring an authenticated session', () => {
		const authMe = deferredResponse();

		renderAt('/history', {
			authenticated: true,
			fetchMock: buildFetchMock({ authenticated: true, authMeResponse: authMe.promise }),
		});

		expect(screen.getByRole('heading', { name: 'Loading your workspace' })).toBeInTheDocument();
		expect(screen.getByText('Restoring session')).toBeInTheDocument();
	});

	it('clears stale sessions and returns to Login when restoration fails', async () => {
		renderAt('/settings', {
			authenticated: true,
			fetchMock: buildFetchMock({
				authenticated: true,
				authMeResponse: new Response('Unauthorized', { status: 401 }),
			}),
		});

		expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
		expect(screen.queryByRole('navigation', { name: 'Primary' })).not.toBeInTheDocument();
	});

	it.each([
		['/', 'Find cards', 'Search'],
		['/history', 'Search history', 'History'],
		['/settings', 'Settings', 'Settings'],
	] as const)('renders %s inside the authenticated shell', async (path, heading, activeLink) => {
		renderAt(path, { authenticated: true });

		expect(await screen.findByRole('heading', { name: heading })).toBeInTheDocument();
		expect(screen.getByRole('navigation', { name: 'Primary' })).toBeInTheDocument();
		await expectActiveNav(activeLink);
	});

	it('recovers from an expired access token via refresh and restores the authenticated shell', async () => {
		let meCallCount = 0;
		const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
			const url = new URL(input.toString());
			const method = init?.method ?? 'GET';

			if (url.pathname.endsWith('/api/auth/me')) {
				meCallCount++;
				if (meCallCount === 1) return new Response('Unauthorized', { status: 401 });
				return jsonResponse(DEFAULT_USER);
			}
			if (url.pathname.endsWith('/api/auth/refresh') && method === 'POST') {
				return jsonResponse({ access_token: 'refreshed-token-123' });
			}
			if (url.pathname.endsWith('/api/preferences') && method === 'GET') {
				return jsonResponse(DEFAULT_FILTERS);
			}
			if (url.pathname.endsWith('/api/preferences') && method === 'PUT') {
				return jsonResponse(DEFAULT_FILTERS);
			}
			if (url.pathname.endsWith('/api/search/history')) {
				return jsonResponse({ items: [], total: 0, limit: 20, offset: 0 });
			}
			if (url.pathname.endsWith('/api/usage/summary')) {
				return jsonResponse(DEFAULT_USAGE);
			}
			return new Response('Not Found', { status: 404 });
		});

		renderAt('/settings', { authenticated: true, fetchMock });

		expect(await screen.findByRole('heading', { name: 'Settings' })).toBeInTheDocument();
		expect(screen.getByRole('navigation', { name: 'Primary' })).toBeInTheDocument();
	});

	it('signs out from the authenticated shell and returns to Login', async () => {
		const user = userEvent.setup();
		const fetchMock = buildFetchMock({ authenticated: true });

		renderAt('/settings', { fetchMock });
		expect(await screen.findByRole('heading', { name: 'Settings' })).toBeInTheDocument();

		await user.click(screen.getByRole('button', { name: 'Sign out of workspace' }));

		expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
		expect(screen.queryByRole('navigation', { name: 'Primary' })).not.toBeInTheDocument();
		await waitFor(() => {
			expect(fetchMock).toHaveBeenCalledWith(
				'http://localhost:8000/api/auth/logout',
				expect.objectContaining({ credentials: 'include', method: 'POST' })
			);
		});
	});

	it('renders the Search route loading state and empty completed state', async () => {
		const websocket = installSearchWebSocketMock();
		const user = userEvent.setup();

		renderAt('/', { authenticated: true });

		expect(await screen.findByRole('heading', { name: 'Find cards' })).toBeInTheDocument();
		await expectActiveNav('Search');

		await user.type(screen.getByLabelText('Search query'), 'flash creatures');
		await user.click(screen.getByRole('button', { name: 'Search' }));

		expect(await screen.findByText('Loading live results')).toBeInTheDocument();
		expect(screen.getByRole('button', { name: 'Cancel' })).toBeInTheDocument();

		await waitFor(() => {
			expect(websocket.send).toHaveBeenCalledWith({
				type: 'start_search',
				query: 'flash creatures',
				filters: DEFAULT_FILTERS,
			});
		});

		act(() => {
			websocket.emit({ type: 'search_started', max_loops: 3 });
			websocket.emit({ type: 'search_complete', top_cards: [], total_loops: 0 });
		});

		expect(await screen.findByText('No matches returned')).toBeInTheDocument();
		expect(websocket.close).toHaveBeenCalled();
	});

	it('renders the History route empty state alongside the idle viewing prompt', async () => {
		renderAt('/history', { authenticated: true });

		expect(await screen.findByRole('heading', { name: 'Search history' })).toBeInTheDocument();
		await expectActiveNav('History');
		expect(await screen.findByText('No searches yet')).toBeInTheDocument();
		expect(screen.getByRole('heading', { name: 'Select a session' })).toBeInTheDocument();
		expect(screen.getByText('Nothing loaded yet')).toBeInTheDocument();
	});

	it('renders the Settings route usage loading and empty states', async () => {
		const usage = deferredResponse();

		renderAt('/settings', {
			authenticated: true,
			fetchMock: buildFetchMock({ authenticated: true, usageResponse: usage.promise }),
		});

		expect(await screen.findByRole('heading', { name: 'Settings' })).toBeInTheDocument();
		await expectActiveNav('Settings');
		expect(await screen.findByText('Loading usage')).toBeInTheDocument();

		await act(async () => {
			usage.resolve(jsonResponse(DEFAULT_USAGE));
		});

		expect(await screen.findByText('No usage yet')).toBeInTheDocument();
	});
});
