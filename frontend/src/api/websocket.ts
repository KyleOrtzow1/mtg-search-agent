import type { ClientMessage, ServerMessage } from '../types/generated';

const WS_URL = import.meta.env.VITE_WS_URL ?? 'ws://localhost:8000';

const CONNECT_TIMEOUT_MS = 10_000;

const KNOWN_SERVER_MESSAGE_TYPES = new Set([
	'search_started',
	'loop_started',
	'query_generated',
	'scryfall_results',
	'evaluation_progress',
	'evaluation_batch',
	'evaluation_complete',
	'decision',
	'search_complete',
	'error',
	'cancelled',
	'search_in_progress',
]);

function closeCodeToMessage(code: number): string | null {
	if (code === 1000) return null;
	if (code === 4401) return 'Authentication failed. Please sign in and try again.';
	if (code === 4403) return 'Connection refused. Please check your configuration.';
	if (code === 1001) return 'Server is going away. Please try again later.';
	if (code === 1006) return 'Connection lost unexpectedly. Please try again.';
	return `Connection closed unexpectedly (code ${code}). Please try again.`;
}

export interface SearchWebSocket {
	send: (msg: ClientMessage) => void;
	onMessage: (cb: (msg: ServerMessage) => void) => void;
	onError: (cb: (message: string) => void) => void;
	onClose: (cb: (message: string) => void) => void;
	close: () => void;
}

export function createSearchWebSocket(): SearchWebSocket {
	const ws = new WebSocket(`${WS_URL}/ws/search`);
	let messageCallback: ((msg: ServerMessage) => void) | null = null;
	let errorCallback: ((message: string) => void) | null = null;
	let closeCallback: ((message: string) => void) | null = null;
	const queue: string[] = [];
	let closedIntentionally = false;

	const connectTimeoutId = setTimeout(() => {
		if (ws.readyState === WebSocket.CONNECTING) {
			closedIntentionally = true;
			ws.close();
			errorCallback?.('Connection timed out. The server did not respond in time.');
		}
	}, CONNECT_TIMEOUT_MS);

	ws.onopen = () => {
		clearTimeout(connectTimeoutId);
		for (const msg of queue.splice(0)) {
			ws.send(msg);
		}
	};

	ws.onerror = (_event) => {
		errorCallback?.('A WebSocket connection error occurred. Please try again.');
	};

	ws.onclose = (event: CloseEvent) => {
		clearTimeout(connectTimeoutId);
		if (closedIntentionally) return;
		const message = closeCodeToMessage(event.code);
		if (message !== null) {
			closeCallback?.(message);
		}
	};

	ws.onmessage = (event: MessageEvent) => {
		if (!messageCallback) return;
		let parsed: unknown;
		try {
			parsed = JSON.parse(event.data as string);
		} catch {
			errorCallback?.('Received a malformed message from the server.');
			return;
		}
		if (
			typeof parsed !== 'object' ||
			parsed === null ||
			typeof (parsed as Record<string, unknown>).type !== 'string' ||
			!KNOWN_SERVER_MESSAGE_TYPES.has((parsed as Record<string, unknown>).type as string)
		) {
			errorCallback?.('Received an unrecognized message from the server.');
			return;
		}
		messageCallback(parsed as ServerMessage);
	};

	return {
		send(msg: ClientMessage) {
			const json = JSON.stringify(msg);
			if (ws.readyState === WebSocket.OPEN) {
				ws.send(json);
			} else if (ws.readyState === WebSocket.CONNECTING) {
				queue.push(json);
			}
		},
		onMessage(cb: (msg: ServerMessage) => void) {
			messageCallback = cb;
		},
		onError(cb: (message: string) => void) {
			errorCallback = cb;
		},
		onClose(cb: (message: string) => void) {
			closeCallback = cb;
		},
		close() {
			closedIntentionally = true;
			clearTimeout(connectTimeoutId);
			ws.close();
		},
	};
}
