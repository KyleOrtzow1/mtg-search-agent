import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ApiError } from '../api/client';
import { useAuth } from './AuthProvider';

declare global {
	interface Window {
		google?: {
			accounts: {
				oauth2: {
					initCodeClient: (config: {
						client_id: string;
						scope: string;
						callback: (response: { code: string }) => void;
					}) => { requestCode: () => void };
				};
			};
		};
	}
}

export default function LoginPage() {
	const { user, login, isRestoringSession } = useAuth();
	const navigate = useNavigate();
	const [authError, setAuthError] = useState<string | null>(null);

	useEffect(() => {
		if (user) navigate('/', { replace: true });
	}, [user, navigate]);

	if (isRestoringSession) {
		return (
			<div className="mx-auto grid max-w-xl gap-4 rounded-xl bg-surface-container-low p-6 shadow-ambient">
				<p className="text-xs font-semibold uppercase tracking-[0.12em] text-on-surface-variant">
					Restoring session
				</p>
				<h2>Checking your saved sign-in</h2>
				<p className="text-sm text-on-surface-variant">
					Hang tight while we reconnect you to the MTG Arcane AI Search workspace.
				</p>
			</div>
		);
	}

	function handleSignIn() {
		const clientId = import.meta.env.VITE_GOOGLE_CLIENT_ID as string | undefined;
		if (!clientId) {
			alert('VITE_GOOGLE_CLIENT_ID not set');
			return;
		}
		if (!window.google) {
			alert('Google Identity Services not loaded');
			return;
		}
		const client = window.google.accounts.oauth2.initCodeClient({
			client_id: clientId,
			scope: 'openid email profile',
			callback: async ({ code }) => {
				setAuthError(null);
				try {
					await login(code);
				} catch (err) {
					if (err instanceof ApiError && err.status === 403) {
						setAuthError(
							"You're not yet approved for the closed beta. Contact the team to request access."
						);
					} else {
						setAuthError('Sign-in failed. Please try again.');
					}
				}
			},
		});
		client.requestCode();
	}

	return (
		<div className="mx-auto grid max-w-xl gap-4 rounded-xl bg-surface-container-low p-6 shadow-ambient">
			<p className="text-xs font-semibold uppercase tracking-[0.12em] text-on-surface-variant">
				Closed beta
			</p>
			<h2>Sign in</h2>
			<p className="text-sm text-on-surface-variant">
				Use your Google account to access the MTG Arcane AI Search workspace.
			</p>
			<button
				className="w-full border-none bg-primary text-on-primary"
				type="button"
				id="google-signin-btn"
				onClick={handleSignIn}
			>
				Sign in with Google
			</button>
			{authError && (
				<p role="alert" className="rounded-lg bg-surface-container-high p-3 text-sm text-error">
					{authError}
				</p>
			)}
		</div>
	);
}
