import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ApiError } from '../api/client';
import Button from '../components/ui/Button';
import Panel from '../components/ui/Panel';
import SectionHeader from '../components/ui/SectionHeader';
import StatePanel from '../components/ui/StatePanel';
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
		setAuthError(null);
		const clientId = import.meta.env.VITE_GOOGLE_CLIENT_ID as string | undefined;
		if (!clientId) {
			setAuthError('Google sign-in is not configured for this environment.');
			return;
		}
		if (!window.google) {
			setAuthError('Google Identity Services failed to load. Refresh and try again.');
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
		<Panel className="mx-auto grid max-w-xl gap-4" padding="lg">
			<SectionHeader
				description="Use your Google account to access the MTG Arcane AI Search workspace."
				eyebrow="Closed beta"
				title="Sign in"
				titleAs="h2"
			/>
			<Button
				className="w-full"
				type="button"
				id="google-signin-btn"
				onClick={handleSignIn}
				variant="primary"
			>
				Sign in with Google
			</Button>
			{authError && (
				<StatePanel compact title="Unable to sign in" variant="error">
					{authError}
				</StatePanel>
			)}
		</Panel>
	);
}
