// Public, build-time environment values read from Vite's import.meta.env.
// These are baked into the JavaScript bundle at build time and visible in the
// browser. Never put secrets here.

const REQUIRED_PROD_VARS = ['VITE_API_URL', 'VITE_WS_URL', 'VITE_GOOGLE_CLIENT_ID'] as const;

const DEV_HOST_SENTINELS = ['localhost', '127.0.0.1'];

function read(key: string): string | undefined {
	return (import.meta.env as Record<string, string | undefined>)[key];
}

export function getApiUrl(): string {
	return read('VITE_API_URL') ?? 'http://localhost:8000';
}

export function getWsUrl(): string {
	return read('VITE_WS_URL') ?? 'ws://localhost:8000';
}

export function getGoogleClientId(): string | null {
	const value = read('VITE_GOOGLE_CLIENT_ID');
	return value && value.trim() !== '' ? value : null;
}

/** Shown on the privacy page. */
export function getContactEmail(): string | null {
	return read('VITE_CONTACT_EMAIL')?.trim() || null;
}

// Fail-fast guard for production builds. Tests and dev builds (where
// import.meta.env.PROD is false) skip this check and fall back to localhost
// defaults so that local development continues to work without configuration.
export function assertProductionEnv(): void {
	if (!import.meta.env.PROD) return;
	const errors: string[] = [];
	for (const key of REQUIRED_PROD_VARS) {
		const value = read(key);
		if (!value || value.trim() === '') {
			errors.push(`${key} is empty`);
			continue;
		}
		if (DEV_HOST_SENTINELS.some((host) => value.includes(host))) {
			errors.push(`${key}=${value} (dev-only host)`);
		}
	}
	if (errors.length > 0) {
		const detail = errors.map((e) => `  - ${e}`).join('\n');
		throw new Error(
			`Production build is missing required VITE_* values:\n${detail}\nThese must be passed as --build-arg KEY=value when building the frontend image.`
		);
	}
}
