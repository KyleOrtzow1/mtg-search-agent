import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError, NetworkError, apiClient, clearAccessToken } from '../src/api/client';

function ok(body: unknown): Response {
	return new Response(JSON.stringify(body), {
		status: 200,
		headers: { 'Content-Type': 'application/json' },
	});
}

function fail(body: string, status: number): Response {
	return new Response(body, { status });
}

function failJson(body: unknown, status: number): Response {
	return new Response(JSON.stringify(body), {
		status,
		headers: { 'Content-Type': 'application/json' },
	});
}

beforeEach(() => {
	localStorage.clear();
});

afterEach(() => {
	clearAccessToken();
	vi.unstubAllGlobals();
	localStorage.clear();
});

describe('error normalization', () => {
	it('extracts a string detail field from a JSON error body', async () => {
		vi.stubGlobal('fetch', vi.fn().mockResolvedValue(failJson({ detail: 'Not found' }, 404)));

		let error: unknown;
		try {
			await apiClient.get('/api/something');
		} catch (e) {
			error = e;
		}

		expect(error).toBeInstanceOf(ApiError);
		expect((error as ApiError).status).toBe(404);
		expect((error as ApiError).message).toBe('Not found');
	});

	it('stringifies a non-string detail field from a JSON error body', async () => {
		const detail = [{ loc: ['query'], msg: 'required', type: 'missing' }];
		vi.stubGlobal('fetch', vi.fn().mockResolvedValue(failJson({ detail }, 422)));

		let error: unknown;
		try {
			await apiClient.get('/api/something');
		} catch (e) {
			error = e;
		}

		expect(error).toBeInstanceOf(ApiError);
		expect((error as ApiError).status).toBe(422);
		expect((error as ApiError).message).toContain('required');
	});

	it('falls back to raw text for non-JSON error bodies', async () => {
		vi.stubGlobal('fetch', vi.fn().mockResolvedValue(fail('Internal Server Error', 500)));

		let error: unknown;
		try {
			await apiClient.get('/api/something');
		} catch (e) {
			error = e;
		}

		expect(error).toBeInstanceOf(ApiError);
		expect((error as ApiError).status).toBe(500);
		expect((error as ApiError).message).toBe('Internal Server Error');
	});

	it('throws NetworkError when fetch itself rejects', async () => {
		vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));

		await expect(apiClient.get('/api/something')).rejects.toBeInstanceOf(NetworkError);
	});
});

describe('refresh retry', () => {
	it('retries with a new token after a successful refresh on 401', async () => {
		const user = { id: '1', email: 'a@b.com', name: 'A', avatar_url: null };
		let meCallCount = 0;

		vi.stubGlobal(
			'fetch',
			vi.fn(async (input: RequestInfo | URL) => {
				const url = input.toString();
				if (url.includes('/api/auth/me')) {
					meCallCount++;
					return meCallCount === 1 ? fail('Unauthorized', 401) : ok(user);
				}
				if (url.includes('/api/auth/refresh')) {
					return ok({ access_token: 'new-token' });
				}
				return fail('Not Found', 404);
			})
		);

		const result = await apiClient.get('/api/auth/me');
		expect(result).toEqual(user);
		expect(meCallCount).toBe(2);
	});

	it('propagates the original 401 when refresh returns a non-ok response', async () => {
		localStorage.setItem('auth_token', 'expired-token');

		vi.stubGlobal(
			'fetch',
			vi.fn(async (input: RequestInfo | URL) => {
				const url = input.toString();
				if (url.includes('/api/auth/refresh')) return fail('Unauthorized', 401);
				return fail('Unauthorized', 401);
			})
		);

		let error: unknown;
		try {
			await apiClient.get('/api/auth/me');
		} catch (e) {
			error = e;
		}

		expect(error).toBeInstanceOf(ApiError);
		expect((error as ApiError).status).toBe(401);
	});

	it('does not retry when a 401 originates from /api/auth/refresh itself', async () => {
		const fetchMock = vi.fn().mockResolvedValue(fail('Unauthorized', 401));
		vi.stubGlobal('fetch', fetchMock);

		await expect(apiClient.post('/api/auth/refresh', {})).rejects.toBeInstanceOf(ApiError);
		expect(fetchMock).toHaveBeenCalledTimes(1);
	});

	it('uses the new token in the Authorization header when retrying', async () => {
		localStorage.setItem('auth_token', 'old-token');
		let retryAuthHeader: string | null = null;
		let meCallCount = 0;

		vi.stubGlobal(
			'fetch',
			vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
				const url = input.toString();
				if (url.includes('/api/auth/me')) {
					meCallCount++;
					if (meCallCount === 1) return fail('Unauthorized', 401);
					retryAuthHeader = new Headers(init?.headers as HeadersInit).get('Authorization');
					return ok({ id: '1', email: 'a@b.com', name: 'A', avatar_url: null });
				}
				if (url.includes('/api/auth/refresh')) return ok({ access_token: 'fresh-token' });
				return fail('Not Found', 404);
			})
		);

		await apiClient.get('/api/auth/me');
		expect(retryAuthHeader).toBe('Bearer fresh-token');
	});

	it('sends requests with credentials: include', async () => {
		let capturedCredentials: string | undefined;

		vi.stubGlobal(
			'fetch',
			vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
				capturedCredentials = init?.credentials;
				return ok({ result: true });
			})
		);

		await apiClient.get('/api/test');
		expect(capturedCredentials).toBe('include');
	});

	it('stores the refreshed token in memory for subsequent requests', async () => {
		let meCallCount = 0;
		let followUpAuthHeader: string | null = null;

		vi.stubGlobal(
			'fetch',
			vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
				const url = input.toString();
				if (url.includes('/api/auth/me')) {
					meCallCount++;
					return meCallCount === 1 ? fail('Unauthorized', 401) : ok({ id: '1' });
				}
				if (url.includes('/api/auth/refresh')) return ok({ access_token: 'stored-token' });
				if (url.includes('/api/test')) {
					followUpAuthHeader = new Headers(init?.headers as HeadersInit).get('Authorization');
					return ok({ result: true });
				}
				return fail('Not Found', 404);
			})
		);

		await apiClient.get('/api/auth/me');
		await apiClient.get('/api/test');
		expect(followUpAuthHeader).toBe('Bearer stored-token');
	});
});
