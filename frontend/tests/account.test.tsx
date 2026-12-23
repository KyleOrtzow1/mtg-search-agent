import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { USAGE, fakeApi, installGoogle, json, renderApp } from './helpers';

afterEach(() => {
	Reflect.deleteProperty(window, 'google');
	vi.unstubAllEnvs();
	vi.unstubAllGlobals();
});

describe('signing in', () => {
	it.each([
		['/history', 'Your searches'],
		['/history/abc', 'Your searches'],
		['/settings', 'Settings'],
	])('keeps %s closed to signed-out visitors', async (path, heading) => {
		const { api } = renderApp(path);
		expect(await screen.findByText(/Sign in to open it/)).toBeInTheDocument();
		expect(screen.getByRole('heading', { name: heading })).toBeInTheDocument();
		const paths = api.mock.calls.map(([input]) => new URL(input.toString()).pathname);
		expect(paths.filter((called) => !called.startsWith('/api/auth/'))).toEqual([]);
	});

	it('opens the page the visitor asked for after they sign in', async () => {
		installGoogle();
		renderApp('/');
		await screen.findByRole('button', { name: 'Sign in' });
		const user = userEvent.setup();
		await user.click(screen.getByRole('link', { name: 'History' }));
		expect(screen.getByRole('dialog', { name: 'Sign in to see your searches' })).toBeVisible();
		expect(window.location.pathname).toBe('/');

		await user.click(screen.getByRole('button', { name: 'Continue with Google' }));
		expect(await screen.findByText('Searches you finish are kept here.')).toBeInTheDocument();
		expect(window.location.pathname).toBe('/history');
		expect(screen.queryByRole('button', { name: 'Sign in' })).not.toBeInTheDocument();
	});

	it('explains why Google sign-in is unavailable', async () => {
		renderApp('/');
		const user = userEvent.setup();
		await user.click(await screen.findByRole('button', { name: 'Sign in' }));
		await user.click(screen.getByRole('button', { name: 'Continue with Google' }));
		expect(screen.getByRole('alert')).toHaveTextContent('not set up on this site');

		vi.stubEnv('VITE_GOOGLE_CLIENT_ID', 'test-client');
		await user.click(screen.getByRole('button', { name: 'Continue with Google' }));
		expect(screen.getByRole('alert')).toHaveTextContent('did not load');
	});

	it.each([
		[403, 'isn’t on the invite list yet'],
		[500, 'Sign-in failed'],
	])('explains a %s from the server and lets the visitor retry', async (status, message) => {
		installGoogle();
		renderApp(
			'/',
			fakeApi({
				routes: { 'POST /api/auth/google/callback': () => json({ detail: 'No' }, status) },
			})
		);
		const user = userEvent.setup();
		await user.click(await screen.findByRole('button', { name: 'Sign in' }));
		await user.click(screen.getByRole('button', { name: 'Continue with Google' }));
		expect(await screen.findByRole('alert')).toHaveTextContent(message);
		expect(screen.getByRole('button', { name: 'Continue with Google' })).toBeEnabled();
	});
});

describe('settings', () => {
	it('shows the account and usage, and signs out to the landing page', async () => {
		const usage = { ...USAGE, all_time: { total_tokens: 12345, total_cost_usd: 1.2345 } };
		const { api } = renderApp(
			'/settings',
			fakeApi({ signedIn: true, routes: { 'GET /api/usage/summary': () => json(usage) } })
		);
		expect(await screen.findByText('Test Player')).toBeInTheDocument();
		expect(await screen.findByRole('row', { name: 'All time 12,345 $1.2345' })).toBeInTheDocument();

		await userEvent.setup().click(screen.getByRole('button', { name: 'Sign out' }));
		expect(await screen.findByRole('button', { name: 'Sign in' })).toBeInTheDocument();
		expect(window.location.pathname).toBe('/');
		await waitFor(() =>
			expect(api).toHaveBeenCalledWith(
				'http://localhost:8000/api/auth/logout',
				expect.objectContaining({ method: 'POST', credentials: 'include' })
			)
		);
	});

	it('says when usage does not load', async () => {
		renderApp(
			'/settings',
			fakeApi({ signedIn: true, routes: { 'GET /api/usage/summary': () => json({}, 500) } })
		);
		expect(await screen.findByRole('alert')).toHaveTextContent('Your usage did not load.');
	});
});
