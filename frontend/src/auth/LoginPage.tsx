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
	const { user, login } = useAuth();
	const navigate = useNavigate();
	const [authError, setAuthError] = useState<string | null>(null);

	useEffect(() => {
		if (user) navigate('/');
	}, [user, navigate]);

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
		<div>
			<h2>Sign in</h2>
			<button type="button" id="google-signin-btn" onClick={handleSignIn}>
				Sign in with Google
			</button>
			{authError && <p role="alert">{authError}</p>}
		</div>
	);
}
