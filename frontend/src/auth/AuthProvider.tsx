import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { apiClient } from '../api/client';

interface User {
	id: string;
	email: string;
	name: string;
	avatar_url: string | null;
}

interface AuthContextValue {
	user: User | null;
	token: string | null;
	isRestoringSession: boolean;
	login: (code: string) => Promise<void>;
	logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

interface GoogleCallbackResponse {
	access_token: string;
	user: User;
}

interface MeResponse {
	id: string;
	email: string;
	name: string;
	avatar_url: string | null;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
	const [user, setUser] = useState<User | null>(null);
	const [token, setToken] = useState<string | null>(() => localStorage.getItem('auth_token'));
	const [isRestoringSession, setIsRestoringSession] = useState(() =>
		Boolean(localStorage.getItem('auth_token'))
	);

	useEffect(() => {
		if (!token) {
			setIsRestoringSession(false);
			return;
		}

		if (user) {
			setIsRestoringSession(false);
			return;
		}

		let isCancelled = false;
		setIsRestoringSession(true);
		apiClient
			.get<MeResponse>('/api/auth/me')
			.then((me) => {
				if (isCancelled) return;
				setUser(me);
				const storedToken = localStorage.getItem('auth_token');
				if (storedToken) setToken(storedToken);
			})
			.catch(() => {
				if (isCancelled) return;
				localStorage.removeItem('auth_token');
				setToken(null);
				setUser(null);
			})
			.finally(() => {
				if (isCancelled) return;
				setIsRestoringSession(false);
			});

		return () => {
			isCancelled = true;
		};
	}, [token, user]);

	const login = useCallback(async (code: string) => {
		setIsRestoringSession(true);
		try {
			const res = await apiClient.post<GoogleCallbackResponse>('/api/auth/google/callback', {
				code,
			});
			localStorage.setItem('auth_token', res.access_token);
			setToken(res.access_token);
			setUser(res.user);
		} finally {
			setIsRestoringSession(false);
		}
	}, []);

	const logout = useCallback(() => {
		localStorage.removeItem('auth_token');
		setToken(null);
		setUser(null);
		setIsRestoringSession(false);
	}, []);

	return (
		<AuthContext.Provider value={{ user, token, isRestoringSession, login, logout }}>
			{children}
		</AuthContext.Provider>
	);
}

export function useAuth(): AuthContextValue {
	const ctx = useContext(AuthContext);
	if (!ctx) throw new Error('useAuth must be used within AuthProvider');
	return ctx;
}
