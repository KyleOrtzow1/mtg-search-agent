import type { FilterState } from '../types/generated';
import type { SignInReason } from './SignInPrompt';

const GOOGLE_URL = 'https://accounts.google.com/o/oauth2/v2/auth';
const RETURN_PATH = '/signed-in';
const PENDING_KEY = 'spellseek:signing-in';

export const SIGN_IN_FAILED = 'Sign-in failed. Please try again.';

/** The search a visitor was setting up when they left to sign in. */
export interface SearchDraft {
	query: string;
	filters: FilterState;
	hasEditedFilters: boolean;
	/** Whether they had pressed Search. */
	isRequested: boolean;
}

/** What to carry on with after the trip to Google. */
interface PendingSignIn {
	path: string;
	reason: SignInReason;
	search: SearchDraft | null;
}

export interface GoogleReturn extends Omit<PendingSignIn, 'path'> {
	/** Missing when the visitor cancelled or something went wrong. */
	code: string | null;
	error: string | null;
}

/** Has to match an authorized redirect URI in the Google console. */
export function getRedirectUri(): string {
	return window.location.origin + RETURN_PATH;
}

/** Leaves for Google's sign-in page, which comes back to RETURN_PATH. Throws without storage. */
export function goToGoogle(clientId: string, reason: SignInReason, search: SearchDraft | null) {
	const state = Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) =>
		byte.toString(16).padStart(2, '0')
	).join('');
	const pending: PendingSignIn = { path: window.location.pathname, reason, search };
	sessionStorage.setItem(PENDING_KEY, JSON.stringify({ ...pending, state }));
	const params = new URLSearchParams({
		client_id: clientId,
		redirect_uri: getRedirectUri(),
		response_type: 'code',
		scope: 'openid email profile',
		state,
	});
	window.location.assign(`${GOOGLE_URL}?${params}`);
}

function takePending(): (PendingSignIn & { state: string }) | null {
	try {
		const saved = sessionStorage.getItem(PENDING_KEY);
		sessionStorage.removeItem(PENDING_KEY);
		return saved ? JSON.parse(saved) : null;
	} catch {
		return null;
	}
}

/**
 * Reads Google's answer from the address and puts back the address the visitor left from.
 * Call it once, before the first render. Null when the page wasn't opened by Google.
 */
export function takeGoogleReturn(): GoogleReturn | null {
	const { pathname, search } = window.location;
	if (pathname !== RETURN_PATH) return null;
	const params = new URLSearchParams(search);
	const pending = takePending();
	window.history.replaceState(null, '', pending?.path ?? '/');

	const code = params.get('code');
	const error = params.get('error');
	if (!code && !error) return null;
	const { reason, search: draft } = pending ?? { reason: 'account', search: null };
	// The state proves that this browser started the sign-in, not a link from someone else.
	const isOurs = pending !== null && params.get('state') === pending.state;
	if (isOurs && code) return { reason, search: draft, code, error: null };
	const wasCancelled = isOurs && error === 'access_denied';
	return { reason, search: draft, code: null, error: wasCancelled ? null : SIGN_IN_FAILED };
}
