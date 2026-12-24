import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { apiClient, clearAccessToken, setAccessToken } from '../api/client';

interface User {
	id: string;
	email: string;
	name: string;
	avatar_url: string | null;
}

interface AuthContextValue {
	user: User | null;
	isRestoringSession: boolean;
	login: (code: string) => Promise<void>;
	logout: () => void;
}

const SIGNED_IN_KEY = 'oracle-search:signed-in';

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

export function AuthProvider({ children }: { children: React.ReactNode }) {
	const [user, setUser] = useState<User | null>(null);
	const [isRestoringSession, setIsRestoringSession] = useState(true);

	useEffect(() => {
		let isCancelled = false;

		async function restoreSession() {
			try {
				const refreshed = await apiClient.post<AccessTokenResponse>('/api/auth/refresh');
				if (isCancelled) return;
				setAccessToken(refreshed.access_token);
				const me = await apiClient.get<MeResponse>('/api/auth/me');
				if (isCancelled) return;
				setUser(me);
			} catch {
				if (isCancelled) return;
				clearAccessToken();
				setUser(null);
			} finally {
				if (!isCancelled) setIsRestoringSession(false);
			}
		}

		void restoreSession();

		return () => {
			isCancelled = true;
		};
	}, []);

	const login = useCallback(async (code: string) => {
		setIsRestoringSession(true);
		try {
			const res = await apiClient.post<GoogleCallbackResponse>('/api/auth/google/callback', {
				code,
			});
			setAccessToken(res.access_token);
			setUser(res.user);
		} finally {
			setIsRestoringSession(false);
		}
	}, []);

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
		<AuthContext.Provider value={{ user, isRestoringSession, login, logout }}>
			{children}
		</AuthContext.Provider>
	);
}

export function useAuth(): AuthContextValue {
	const ctx = useContext(AuthContext);
	if (!ctx) throw new Error('useAuth must be used within AuthProvider');
	return ctx;
}
