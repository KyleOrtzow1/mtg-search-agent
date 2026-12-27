import {
	type MutableRefObject,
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
import { getGoogleClientId } from '../config/env';
import { useAuth } from './AuthProvider';
import { type GoogleReturn, type SearchDraft, goToGoogle } from './googleRedirect';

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
	/** Kept up to date by the search, so it survives the trip to Google. */
	searchDraft: MutableRefObject<SearchDraft | null>;
}

const SignInPromptContext = createContext<SignInPromptValue | null>(null);

interface SignInDialogProps {
	reason: SignInReason;
	searchDraft: MutableRefObject<SearchDraft | null>;
	onDismiss: () => void;
}

function SignInDialog({ reason, searchDraft, onDismiss }: SignInDialogProps) {
	const { isSigningIn, signInError } = useAuth();
	const [setupError, setSetupError] = useState<string | null>(null);
	const error = setupError ?? signInError;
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
		const clientId = getGoogleClientId();
		if (!clientId) {
			setSetupError('Google sign-in is not set up on this site.');
			return;
		}
		try {
			goToGoogle(clientId, reason, searchDraft.current);
		} catch {
			setSetupError('Your browser is blocking storage. Allow cookies for this site and try again.');
		}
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

interface SignInPromptProviderProps {
	children: ReactNode;
	googleReturn: GoogleReturn | null;
}

export function SignInPromptProvider({ children, googleReturn }: SignInPromptProviderProps) {
	const { user, clearSignInError } = useAuth();
	const navigate = useNavigate();
	const [request, setRequest] = useState<SignInRequest | null>(
		googleReturn && { reason: googleReturn.reason }
	);
	const searchDraft = useRef<SearchDraft | null>(null);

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
		() => ({ askToSignIn, isAsking: request !== null, searchDraft }),
		[askToSignIn, request]
	);

	return (
		<SignInPromptContext.Provider value={value}>
			{children}
			{request && !user && (
				<SignInDialog
					reason={request.reason}
					searchDraft={searchDraft}
					onDismiss={() => {
						clearSignInError();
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
