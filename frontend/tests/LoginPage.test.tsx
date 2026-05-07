import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { AuthProvider } from '../src/auth/AuthProvider';
import LoginPage from '../src/auth/LoginPage';

beforeEach(() => {
	localStorage.clear();
	Reflect.deleteProperty(window, 'google');
});

afterEach(() => {
	localStorage.clear();
	Reflect.deleteProperty(window, 'google');
	vi.restoreAllMocks();
	vi.unstubAllEnvs();
	vi.unstubAllGlobals();
});

it('shows Google Identity Services load failures inline instead of using alert dialogs', async () => {
	vi.stubEnv('VITE_GOOGLE_CLIENT_ID', 'test-client');
	vi.stubGlobal(
		'fetch',
		vi.fn(async () => new Response('Unauthorized', { status: 401 }))
	);
	const alertSpy = vi.spyOn(window, 'alert').mockImplementation(() => {});
	const user = userEvent.setup();

	render(
		<AuthProvider>
			<MemoryRouter>
				<LoginPage />
			</MemoryRouter>
		</AuthProvider>
	);

	await user.click(await screen.findByRole('button', { name: /sign in with google/i }));

	expect(screen.getByRole('alert')).toHaveTextContent(
		'Google Identity Services failed to load. Refresh and try again.'
	);
	expect(alertSpy).not.toHaveBeenCalled();
});
