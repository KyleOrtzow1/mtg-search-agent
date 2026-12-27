import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { ApiError, apiClient, clearAccessToken, setAccessToken } from '../api/client';
import { type GoogleReturn, SIGN_IN_FAILED, getRedirectUri } from './googleRedirect';

interface User {
	id: string;
	email: string;
	name: string;
	avatar_url: string | null;
}

interface AuthContextValue {
	user: User | null;
	isRestoringSession: boolean;
	/** Whether the visitor is just back from Google and being signed in. */
	isSigningIn: boolean;
	signInError: string | null;
	clearSignInError: () => void;
	logout: () => void;
}

const SIGNED_IN_KEY = 'spellseek:signed-in';

/** Whether this browser was signed in when the site was last open. */
export function wasSignedIn(): boolean {
	try {
		return localStorage.getItem(SIGNED_IN_KEY) !== null;
	} catch {
		return false;
	}
}

function rememberSignedIn(isSignedIn: boolean) {
	try {
		if (isSignedIn) localStorage.setItem(SIGNED_IN_KEY, '1');
		else localStorage.removeItem(SIGNED_IN_KEY);
	} catch {
		// Without storage, the landing page may show for a moment while the session loads.
	}
}

const AuthContext = createContext<AuthContextValue | null>(null);

interface GoogleCallbackResponse {
	access_token: string;
	user: User;
}

interface AccessTokenResponse {
	access_token: string;
}

interface MeResponse {
	id: string;
	email: string;
	name: string;
	avatar_url: string | null;
}

interface AuthProviderProps {
	children: React.ReactNode;
	googleReturn: GoogleReturn | null;
}

export function AuthProvider({ children, googleReturn }: AuthProviderProps) {
	const code = googleReturn?.code ?? null;
	const [user, setUser] = useState<User | null>(null);
	const [isRestoringSession, setIsRestoringSession] = useState(true);
	const [signInError, setSignInError] = useState(googleReturn?.error ?? null);
	const signIn = useRef<Promise<GoogleCallbackResponse> | null>(null);

	useEffect(() => {
		let isCancelled = false;

		async function restoreSession(): Promise<User> {
			const refreshed = await apiClient.post<AccessTokenResponse>('/api/auth/refresh');
			setAccessToken(refreshed.access_token);
			return apiClient.get<MeResponse>('/api/auth/me');
		}

		async function finishSignIn(googleCode: string): Promise<User> {
			// The code works once, but in development React runs this effect twice.
			signIn.current ??= apiClient.post<GoogleCallbackResponse>('/api/auth/google/callback', {
				code: googleCode,
				redirect_uri: getRedirectUri(),
			});
			const signedIn = await signIn.current;
			setAccessToken(signedIn.access_token);
			return signedIn.user;
		}

		async function openSession() {
			try {
				const opened = await (code ? finishSignIn(code) : restoreSession());
				if (!isCancelled) setUser(opened);
			} catch (err) {
				if (isCancelled) return;
				clearAccessToken();
				setUser(null);
				if (code) {
					const isRefused = err instanceof ApiError && err.status === 403;
					setSignInError(isRefused ? err.message : SIGN_IN_FAILED);
				}
			} finally {
				if (!isCancelled) setIsRestoringSession(false);
			}
		}

		void openSession();

		return () => {
			isCancelled = true;
		};
	}, [code]);

	const clearSignInError = useCallback(() => setSignInError(null), []);

	useEffect(() => {
		if (!isRestoringSession) rememberSignedIn(user !== null);
	}, [user, isRestoringSession]);

	const logout = useCallback(() => {
		clearAccessToken();
		setUser(null);
		setIsRestoringSession(false);
		void apiClient.post<void>('/api/auth/logout').catch(() => {});
	}, []);

	return (
		<AuthContext.Provider
			value={{
				user,
				isRestoringSession,
				isSigningIn: code !== null && isRestoringSession,
				signInError,
				clearSignInError,
				logout,
			}}
		>
			{children}
		</AuthContext.Provider>
	);
}

export function useAuth(): AuthContextValue {
	const ctx = useContext(AuthContext);
	if (!ctx) throw new Error('useAuth must be used within AuthProvider');
	return ctx;
}
