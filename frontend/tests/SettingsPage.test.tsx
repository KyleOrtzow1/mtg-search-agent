import { render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../src/App';

const DEFAULT_USER: {
	id: string;
	email: string;
	name: string;
	avatar_url: string | null;
} = {
	id: 'user-1',
	email: 'beta@example.com',
	name: 'Beta Tester',
	avatar_url: null,
};

const ZERO_USAGE = {
	all_time: { total_tokens: 0, total_cost_usd: 0 },
	last_30_days: { total_tokens: 0, total_cost_usd: 0 },
	last_7_days: { total_tokens: 0, total_cost_usd: 0 },
	last_24_hours: { total_tokens: 0, total_cost_usd: 0 },
};

const ACTIVE_USAGE = {
	all_time: { total_tokens: 12345, total_cost_usd: 1.2345 },
	last_30_days: { total_tokens: 9876, total_cost_usd: 0.9876 },
	last_7_days: { total_tokens: 4321, total_cost_usd: 0.4321 },
	last_24_hours: { total_tokens: 321, total_cost_usd: 0.0321 },
};

function jsonResponse(body: unknown, init?: ResponseInit): Response {
	return new Response(JSON.stringify(body), {
		headers: { 'Content-Type': 'application/json' },
		status: 200,
		...init,
	});
}

function buildFetchMock({
	user = DEFAULT_USER,
	usage = ZERO_USAGE,
	usageStatus = 200,
}: {
	user?: typeof DEFAULT_USER;
	usage?: typeof ZERO_USAGE;
	usageStatus?: number;
} = {}) {
	return vi.fn(async (input: RequestInfo | URL) => {
		const url = input.toString();

		if (url.endsWith('/api/auth/refresh')) return jsonResponse({ access_token: 'token-123' });
		if (url.endsWith('/api/auth/me')) return jsonResponse(user);
		if (url.endsWith('/api/usage/summary')) {
			if (usageStatus !== 200) return new Response('Server error', { status: usageStatus });
			return jsonResponse(usage);
		}

		return new Response('Not Found', { status: 404 });
	});
}

function renderSettings(fetchMock = buildFetchMock()) {
	vi.stubGlobal('fetch', fetchMock);
	window.history.replaceState({}, '', '/settings');
	return render(<App />);
}

describe('Settings page', () => {
	beforeEach(() => {
		localStorage.clear();
		window.history.replaceState({}, '', '/');
	});

	afterEach(() => {
		localStorage.clear();
		vi.unstubAllGlobals();
	});

	it('renders initials in the shell and account panel plus usage cards', async () => {
		renderSettings(
			buildFetchMock({
				user: {
					...DEFAULT_USER,
					avatar_url: 'https://example.com/avatar.png',
				},
				usage: ACTIVE_USAGE,
			})
		);

		expect(await screen.findByRole('heading', { name: 'Settings' })).toBeInTheDocument();
		expect(screen.getAllByText('BT')).toHaveLength(2);
		expect(await screen.findByText('All time')).toBeInTheDocument();
		expect(await screen.findByText('12,345')).toBeInTheDocument();
		expect(screen.getByText('$1.2345')).toBeInTheDocument();
		expect(screen.getByText('Last 24 hours')).toBeInTheDocument();
	});

	it('shows initials fallback and an empty state when usage is zeroed out', async () => {
		renderSettings();

		expect(await screen.findByRole('heading', { name: 'Settings' })).toBeInTheDocument();
		expect(screen.getAllByText('BT')).toHaveLength(2);
		expect(await screen.findByText('No usage yet')).toBeInTheDocument();
		expect(
			screen.getByText('Run a search to start tracking token and cost totals across these windows.')
		).toBeInTheDocument();
	});

	it('renders usage request failures inline', async () => {
		renderSettings(buildFetchMock({ usageStatus: 500 }));

		expect(await screen.findByRole('alert')).toHaveTextContent('Failed to load usage data.');
	});
});
