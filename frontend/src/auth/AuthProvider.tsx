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

	useEffect(() => {
		if (!token) return;
		apiClient
			.get<MeResponse>('/api/auth/me')
			.then((me) => setUser(me))
			.catch(() => {
				localStorage.removeItem('auth_token');
				setToken(null);
			});
	}, [token]);

	const login = useCallback(async (code: string) => {
		const res = await apiClient.post<GoogleCallbackResponse>('/api/auth/google/callback', {
			code,
		});
		localStorage.setItem('auth_token', res.access_token);
		setToken(res.access_token);
		setUser(res.user);
	}, []);

	const logout = useCallback(() => {
		localStorage.removeItem('auth_token');
		setToken(null);
		setUser(null);
	}, []);

	return (
		<AuthContext.Provider value={{ user, token, login, logout }}>{children}</AuthContext.Provider>
	);
}

export function useAuth(): AuthContextValue {
	const ctx = useContext(AuthContext);
	if (!ctx) throw new Error('useAuth must be used within AuthProvider');
	return ctx;
}
