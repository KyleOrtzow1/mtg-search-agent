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
	const queue: string[] = [];

	ws.onopen = () => {
		console.debug('[ws] onopen fired, queue length:', queue.length);
		for (const msg of queue.splice(0)) {
			ws.send(msg);
		}
	};

	ws.onerror = (event) => {
		console.debug('[ws] onerror fired', event);
	};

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
			const json = JSON.stringify(msg);
			console.debug('[ws] send called, readyState:', ws.readyState, 'type:', msg.type);
			if (ws.readyState === WebSocket.OPEN) {
				ws.send(json);
			} else if (ws.readyState === WebSocket.CONNECTING) {
				queue.push(json);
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
