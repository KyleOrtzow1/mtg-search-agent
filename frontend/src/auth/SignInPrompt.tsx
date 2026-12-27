import {
	type ReactNode,
	createContext,
	startTransition,
	useCallback,
	useContext,
	useEffect,
	useId,
	useMemo,
	useRef,
	useState,
} from 'react';
import { useNavigate } from 'react-router-dom';
import { ApiError } from '../api/client';
import { getGoogleClientId } from '../config/env';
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

export type SignInReason = 'search' | 'history' | 'settings' | 'account';

const WORDS: Record<SignInReason, { title: string; text: string }> = {
	search: { title: 'Sign in to search', text: 'Your search runs as soon as you’re in.' },
	history: {
		title: 'Sign in to see your searches',
		text: 'Every search you run is kept in your account.',
	},
	settings: {
		title: 'Sign in to open settings',
		text: 'Settings belong to your account.',
	},
	account: {
		title: 'Sign in',
		text: 'With an account you can search, and your searches are kept.',
	},
};

interface SignInRequest {
	reason: SignInReason;
	onDismiss?: () => void;
}

interface SignInPromptValue {
	askToSignIn: (reason: SignInReason, onDismiss?: () => void) => void;
	/** From asking until the user has signed in and been taken where they were going. */
	isAsking: boolean;
}

const SignInPromptContext = createContext<SignInPromptValue | null>(null);

function SignInDialog({ reason, onDismiss }: { reason: SignInReason; onDismiss: () => void }) {
	const { login } = useAuth();
	const [error, setError] = useState<string | null>(null);
	const [isSigningIn, setIsSigningIn] = useState(false);
	const dialogRef = useRef<HTMLDialogElement>(null);
	const titleId = useId();
	const { title, text } = WORDS[reason];

	useEffect(() => {
		const dialog = dialogRef.current;
		if (!dialog) return;
		const opener = document.activeElement as HTMLElement | null;
		if (!dialog.open) dialog.showModal();
		return () => {
			dialog.close();
			if (opener?.isConnected) opener.focus();
		};
	}, []);

	function handleSignIn() {
		setError(null);
		const clientId = getGoogleClientId();
		if (!clientId) {
			setError('Google sign-in is not set up on this site.');
			return;
		}
		if (!window.google) {
			setError('Google sign-in did not load. Refresh the page and try again.');
			return;
		}
		const client = window.google.accounts.oauth2.initCodeClient({
			client_id: clientId,
			scope: 'openid email profile',
			callback: async ({ code }) => {
				setIsSigningIn(true);
				try {
					await login(code);
				} catch (err) {
					setIsSigningIn(false);
					setError(
						err instanceof ApiError && err.status === 403
							? err.message
							: 'Sign-in failed. Please try again.'
					);
				}
			},
		});
		client.requestCode();
	}

	return (
		<dialog
			aria-labelledby={titleId}
			className="sign-in"
			ref={dialogRef}
			onCancel={(event) => {
				event.preventDefault();
				onDismiss();
			}}
		>
			<h2 id={titleId}>{title}</h2>
			<p>{text}</p>
			{error && (
				<p className="sign-in-error" role="alert">
					{error}
				</p>
			)}
			<button
				className="sign-in-google"
				disabled={isSigningIn}
				type="button"
				onClick={handleSignIn}
			>
				{isSigningIn ? 'Signing in' : 'Continue with Google'}
			</button>
			<button className="sign-in-dismiss" type="button" onClick={onDismiss}>
				Not now
			</button>
			<p className="sign-in-privacy">
				<a href="/privacy" rel="noreferrer" target="_blank">
					What Spellseek keeps about you
				</a>
			</p>
		</dialog>
	);
}

export function SignInPromptProvider({ children }: { children: ReactNode }) {
	const { user } = useAuth();
	const navigate = useNavigate();
	const [request, setRequest] = useState<SignInRequest | null>(null);

	const askToSignIn = useCallback((reason: SignInReason, onDismiss?: () => void) => {
		setRequest({ reason, onDismiss });
	}, []);

	useEffect(() => {
		if (!user || !request) return;
		// One transition, so no page renders between the request ending and the next page opening.
		startTransition(() => {
			setRequest(null);
			// Carry on to the page the user was trying to open.
			if (request.reason === 'history' || request.reason === 'settings') {
				navigate(`/${request.reason}`);
			}
		});
	}, [user, request, navigate]);

	const value = useMemo(
		() => ({ askToSignIn, isAsking: request !== null }),
		[askToSignIn, request]
	);

	return (
		<SignInPromptContext.Provider value={value}>
			{children}
			{request && !user && (
				<SignInDialog
					reason={request.reason}
					onDismiss={() => {
						setRequest(null);
						request.onDismiss?.();
					}}
				/>
			)}
		</SignInPromptContext.Provider>
	);
}

export function useSignInPrompt(): SignInPromptValue {
	const ctx = useContext(SignInPromptContext);
	if (!ctx) throw new Error('useSignInPrompt must be used within SignInPromptProvider');
	return ctx;
}
