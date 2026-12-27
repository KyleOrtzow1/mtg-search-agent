import { act, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { loadGoogle } from '../src/auth/googleSignIn';
import { USAGE, fakeApi, holdGoogleScript, installGoogle, json, renderApp } from './helpers';

afterEach(() => {
	Reflect.deleteProperty(window, 'google');
	vi.unstubAllEnvs();
	vi.unstubAllGlobals();
	vi.restoreAllMocks();
	vi.useRealTimers();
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

	it('says when Google sign-in is not set up', async () => {
		renderApp('/');
		const user = userEvent.setup();
		await user.click(await screen.findByRole('button', { name: 'Sign in' }));
		await user.click(screen.getByRole('button', { name: 'Continue with Google' }));
		expect(screen.getByRole('alert')).toHaveTextContent('not set up on this site');
	});

	it.each([
		['Google’s script fails to load', 'error'],
		['a content blocker empties Google’s script', 'load'],
	])('lets the visitor try again when %s', async (_, event) => {
		const scripts = holdGoogleScript();
		renderApp('/');
		const user = userEvent.setup();
		await user.click(await screen.findByRole('button', { name: 'Sign in' }));
		expect(screen.getByRole('button', { name: 'Loading Google sign-in' })).toBeDisabled();
		expect(scripts).toHaveLength(1);

		act(() => void scripts[0]?.dispatchEvent(new Event(event)));
		expect(await screen.findByRole('alert')).toHaveTextContent('did not load');

		await user.click(screen.getByRole('button', { name: 'Try again' }));
		expect(screen.queryByRole('alert')).not.toBeInTheDocument();
		expect(scripts).toHaveLength(2);
		installGoogle();
		act(() => void scripts[1]?.dispatchEvent(new Event('load')));
		await user.click(await screen.findByRole('button', { name: 'Continue with Google' }));
		await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
		expect(screen.queryByRole('button', { name: 'Sign in' })).not.toBeInTheDocument();
	});

	it('stops waiting for a Google script that never answers', async () => {
		const scripts = holdGoogleScript();
		vi.useFakeTimers();
		const attempt = expect(loadGoogle()).rejects.toThrow('did not load');
		await vi.advanceTimersByTimeAsync(10_000);
		await attempt;
		expect(scripts).toHaveLength(1);
	});

	it.each([
		['popup_failed_to_open', 'Allow pop-ups'],
		['unknown', 'Sign-in failed'],
		['popup_closed', null],
	])('handles the Google window ending with %s', async (type, message) => {
		installGoogle({ failWith: type });
		renderApp('/');
		const user = userEvent.setup();
		await user.click(await screen.findByRole('button', { name: 'Sign in' }));
		await user.click(screen.getByRole('button', { name: 'Continue with Google' }));
		if (message) expect(screen.getByRole('alert')).toHaveTextContent(message);
		else expect(screen.queryByRole('alert')).not.toBeInTheDocument();
		expect(screen.getByRole('button', { name: 'Continue with Google' })).toBeEnabled();
	});

	it.each([
		[403, 'This account has been blocked.', 'This account has been blocked.'],
		[500, 'No', 'Sign-in failed'],
	])(
		'explains a %s from the server and lets the visitor retry',
		async (status, detail, message) => {
			installGoogle();
			renderApp(
				'/',
				fakeApi({
					routes: { 'POST /api/auth/google/callback': () => json({ detail }, status) },
				})
			);
			const user = userEvent.setup();
			await user.click(await screen.findByRole('button', { name: 'Sign in' }));
			await user.click(screen.getByRole('button', { name: 'Continue with Google' }));
			expect(await screen.findByRole('alert')).toHaveTextContent(message);
			expect(screen.getByRole('button', { name: 'Continue with Google' })).toBeEnabled();
		}
	);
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

	it('deletes the account only after a second click', async () => {
		const { api } = renderApp(
			'/settings',
			fakeApi({
				signedIn: true,
				routes: { 'DELETE /api/auth/me': () => new Response(null, { status: 204 }) },
			})
		);
		const wasAskedToDelete = () =>
			api.mock.calls.some(([, init]) => (init as RequestInit | undefined)?.method === 'DELETE');
		const user = userEvent.setup();
		await user.click(await screen.findByRole('button', { name: 'Delete account' }));
		await user.click(screen.getByRole('button', { name: 'Keep my account' }));
		await user.click(screen.getByRole('button', { name: 'Delete account' }));
		expect(wasAskedToDelete()).toBe(false);

		await user.click(screen.getByRole('button', { name: 'Yes, delete everything' }));
		expect(await screen.findByRole('button', { name: 'Sign in' })).toBeInTheDocument();
		expect(wasAskedToDelete()).toBe(true);
		expect(window.location.pathname).toBe('/');
	});

	it.each([
		[409, 'You have a search running.', 'You have a search running.'],
		[500, 'No', 'Your account was not deleted.'],
	])('stays signed in when deleting fails with a %s', async (status, detail, message) => {
		renderApp(
			'/settings',
			fakeApi({
				signedIn: true,
				routes: { 'DELETE /api/auth/me': () => json({ detail }, status) },
			})
		);
		const user = userEvent.setup();
		await user.click(await screen.findByRole('button', { name: 'Delete account' }));
		await user.click(screen.getByRole('button', { name: 'Yes, delete everything' }));
		expect(await screen.findByRole('alert')).toHaveTextContent(message);
		expect(screen.getByRole('button', { name: 'Yes, delete everything' })).toBeEnabled();
		expect(screen.getByText('Test Player')).toBeInTheDocument();
	});

	it('says when usage does not load', async () => {
		renderApp(
			'/settings',
			fakeApi({ signedIn: true, routes: { 'GET /api/usage/summary': () => json({}, 500) } })
		);
		expect(await screen.findByRole('alert')).toHaveTextContent('Your usage did not load.');
	});
});

describe('privacy page', () => {
	it('opens from the landing page without signing in, and says who to write to', async () => {
		vi.stubEnv('VITE_CONTACT_EMAIL', 'privacy@example.com');
		renderApp('/');
		await userEvent.setup().click(await screen.findByRole('link', { name: 'Privacy' }));
		expect(screen.getByRole('heading', { name: 'Privacy' })).toBeInTheDocument();
		expect(window.location.pathname).toBe('/privacy');
		expect(screen.getByRole('link', { name: 'privacy@example.com' })).toHaveAttribute(
			'href',
			'mailto:privacy@example.com'
		);
	});

	it('points to GitHub when no address is set', async () => {
		vi.stubEnv('VITE_CONTACT_EMAIL', '');
		renderApp('/privacy');
		expect(screen.getByRole('link', { name: 'GitHub' })).toBeInTheDocument();
		expect(await screen.findByRole('button', { name: 'Sign in' })).toBeInTheDocument();
	});
});
