import type { ClientMessage, ServerMessage } from '../types/websocket';

const WS_URL = import.meta.env.VITE_WS_URL ?? 'ws://localhost:8000';

export interface SearchWebSocket {
	send: (msg: ClientMessage) => void;
	onMessage: (cb: (msg: ServerMessage) => void) => void;
	close: () => void;
}

export function createSearchWebSocket(token: string): SearchWebSocket {
	const ws = new WebSocket(`${WS_URL}/ws/search?token=${encodeURIComponent(token)}`);
	let messageCallback: ((msg: ServerMessage) => void) | null = null;

	ws.onmessage = (event: MessageEvent) => {
		if (!messageCallback) return;
		try {
			const msg = JSON.parse(event.data as string) as ServerMessage;
			messageCallback(msg);
		} catch {
			// ignore malformed messages
		}
	};

	return {
		send(msg: ClientMessage) {
			if (ws.readyState === WebSocket.OPEN) {
				ws.send(JSON.stringify(msg));
			}
		},
		onMessage(cb: (msg: ServerMessage) => void) {
			messageCallback = cb;
		},
		close() {
			ws.close();
		},
	};
}
