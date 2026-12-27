const SCRIPT_URL = 'https://accounts.google.com/gsi/client';
// A stalled request fires neither "load" nor "error".
const TIMEOUT_MS = 10_000;

interface CodeClientConfig {
	client_id: string;
	scope: string;
	callback: (response: { code: string }) => void;
	error_callback?: (error: { type: string }) => void;
}

declare global {
	interface Window {
		google?: {
			accounts: {
				oauth2: {
					initCodeClient: (config: CodeClientConfig) => { requestCode: () => void };
				};
			};
		};
	}
}

let loading: Promise<void> | null = null;

export function isGoogleLoaded(): boolean {
	return window.google?.accounts?.oauth2 !== undefined;
}

/** Loads Google's sign-in script. After a failure, calling it again makes a new attempt. */
export function loadGoogle(): Promise<void> {
	if (isGoogleLoaded()) return Promise.resolve();
	loading ??= new Promise<void>((resolve, reject) => {
		const script = document.createElement('script');
		const timer = setTimeout(finish, TIMEOUT_MS);

		function finish() {
			clearTimeout(timer);
			loading = null;
			// A content blocker can answer with an empty script, so "load" alone proves nothing.
			if (isGoogleLoaded()) {
				resolve();
			} else {
				script.remove();
				reject(new Error('Google sign-in did not load'));
			}
		}

		script.src = SCRIPT_URL;
		script.async = true;
		script.onload = finish;
		script.onerror = finish;
		document.head.append(script);
	});
	return loading;
}
