import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../src/App';

const DEFAULT_USER = {
	id: 'user-1',
	email: 'beta@example.com',
	name: 'Beta Tester',
	avatar_url: null,
};

const DEFAULT_FILTERS = {
	colors: [],
	format: null,
	maxCmc: null,
	cardTypes: [],
	colorFilterMode: 'identity',
};

const DEFAULT_USAGE = {
	all_time: { total_tokens: 0, total_cost_usd: 0 },
	last_30_days: { total_tokens: 0, total_cost_usd: 0 },
	last_7_days: { total_tokens: 0, total_cost_usd: 0 },
	last_24_hours: { total_tokens: 0, total_cost_usd: 0 },
};

function jsonResponse(body: unknown, init?: ResponseInit): Response {
	return new Response(JSON.stringify(body), {
		headers: { 'Content-Type': 'application/json' },
		status: 200,
		...init,
	});
}

function buildFetchMock() {
	return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
		const url = input.toString();
		const method = init?.method ?? 'GET';

		if (url.endsWith('/api/auth/me')) return jsonResponse(DEFAULT_USER);
		if (url.endsWith('/api/preferences') && method === 'GET') return jsonResponse(DEFAULT_FILTERS);
		if (url.endsWith('/api/preferences') && method === 'PUT') return jsonResponse(DEFAULT_FILTERS);
		if (url.includes('/api/search/history')) {
			return jsonResponse({ items: [], total: 0, limit: 20, offset: 0 });
		}
		if (url.endsWith('/api/usage/summary')) return jsonResponse(DEFAULT_USAGE);

		return new Response('Not Found', { status: 404 });
	});
}

function renderAt(path: string) {
	window.history.replaceState({}, '', path);
	return render(<App />);
}

describe('App routing', () => {
	beforeEach(() => {
		localStorage.clear();
		window.history.replaceState({}, '', '/');
		vi.stubGlobal('fetch', buildFetchMock());
	});

	afterEach(() => {
		vi.unstubAllGlobals();
	});

	it('keeps login outside the authenticated shell', () => {
		renderAt('/login');

		expect(screen.getByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
		expect(screen.queryByRole('navigation', { name: 'Primary' })).not.toBeInTheDocument();
		expect(screen.queryByText('Authenticated workspace')).not.toBeInTheDocument();
	});

	it.each([
		['/', 'Search workspace', 'Search'],
		['/history', 'Search history', 'History'],
		['/settings', 'Settings', 'Settings'],
	])('renders %s inside the authenticated shell', async (path, heading, activeLink) => {
		localStorage.setItem('auth_token', 'token-123');

		renderAt(path);

		expect(await screen.findByRole('heading', { name: heading })).toBeInTheDocument();
		expect(screen.getByRole('navigation', { name: 'Primary' })).toBeInTheDocument();
		expect(screen.getByText('Authenticated workspace')).toBeInTheDocument();

		await waitFor(() => {
			expect(screen.getByRole('link', { name: new RegExp(activeLink, 'i') })).toHaveAttribute(
				'aria-current',
				'page'
			);
		});
	});

	it('signs out from the shell and returns to login', async () => {
		localStorage.setItem('auth_token', 'token-123');
		const user = userEvent.setup();

		renderAt('/settings');
		expect(await screen.findByRole('heading', { name: 'Settings' })).toBeInTheDocument();

		await user.click(screen.getByRole('button', { name: 'Sign out of workspace' }));

		expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
		expect(localStorage.getItem('auth_token')).toBeNull();
		expect(screen.queryByRole('navigation', { name: 'Primary' })).not.toBeInTheDocument();
	});
});
