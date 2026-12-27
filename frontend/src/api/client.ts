import { getApiUrl } from '../config/env';

const API_URL = getApiUrl();

let accessToken: string | null = null;

export class ApiError extends Error {
	constructor(
		public readonly status: number,
		message: string
	) {
		super(message);
		this.name = 'ApiError';
	}
}

export class NetworkError extends Error {
	constructor(message: string) {
		super(message);
		this.name = 'NetworkError';
	}
}

export function setAccessToken(token: string | null): void {
	accessToken = token;
}

export function clearAccessToken(): void {
	accessToken = null;
}

function authHeaders(): HeadersInit {
	return accessToken ? { Authorization: `Bearer ${accessToken}` } : {};
}

async function parseErrorMessage(res: Response): Promise<string> {
	const text = await res.text();
	try {
		const json: unknown = JSON.parse(text);
		if (json !== null && typeof json === 'object' && !Array.isArray(json)) {
			const { detail } = json as { detail?: unknown };
			if (detail !== undefined) {
				return typeof detail === 'string' ? detail : JSON.stringify(detail);
			}
		}
	} catch {
		// not JSON
	}
	return text || res.statusText || String(res.status);
}

async function readBody<T>(res: Response): Promise<T> {
	return (res.status === 204 ? undefined : await res.json()) as T;
}

let inflightRefresh: Promise<string | null> | null = null;

async function attemptRefresh(): Promise<string | null> {
	if (inflightRefresh) return inflightRefresh;
	inflightRefresh = (async () => {
		try {
			const res = await fetch(`${API_URL}/api/auth/refresh`, {
				method: 'POST',
				credentials: 'include',
			});
			if (!res.ok) return null;
			const data = (await res.json()) as { access_token: string };
			setAccessToken(data.access_token);
			return data.access_token;
		} catch {
			return null;
		} finally {
			inflightRefresh = null;
		}
	})();
	return inflightRefresh;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
	const isRefreshPath = path === '/api/auth/refresh';
	const bodyStr = body !== undefined ? JSON.stringify(body) : undefined;

	let res: Response;
	try {
		res = await fetch(`${API_URL}${path}`, {
			method,
			headers: {
				'Content-Type': 'application/json',
				...authHeaders(),
			},
			credentials: 'include',
			body: bodyStr,
		});
	} catch (err) {
		throw new NetworkError(err instanceof Error ? err.message : 'Network request failed');
	}

	if (res.status === 401 && !isRefreshPath) {
		const newToken = await attemptRefresh();
		if (newToken) {
			let retryRes: Response;
			try {
				retryRes = await fetch(`${API_URL}${path}`, {
					method,
					headers: {
						'Content-Type': 'application/json',
						Authorization: `Bearer ${newToken}`,
					},
					credentials: 'include',
					body: bodyStr,
				});
			} catch (err) {
				throw new NetworkError(err instanceof Error ? err.message : 'Network request failed');
			}
			if (!retryRes.ok) {
				throw new ApiError(retryRes.status, await parseErrorMessage(retryRes));
			}
			return readBody<T>(retryRes);
		}
	}

	if (!res.ok) {
		throw new ApiError(res.status, await parseErrorMessage(res));
	}

	return readBody<T>(res);
}

export const apiClient = {
	get: <T>(path: string) => request<T>('GET', path),
	post: <T>(path: string, body?: unknown) => request<T>('POST', path, body),
	put: <T>(path: string, body: unknown) => request<T>('PUT', path, body),
	delete: (path: string) => request<void>('DELETE', path),
};
