import { beforeEach, describe, expect, it, vi } from 'vitest';
import { createSearchWebSocket } from '../src/api/websocket';

// Minimal fake WebSocket that lets tests drive events manually.
class FakeWebSocket {
	static CONNECTING = 0;
	static OPEN = 1;
	static CLOSING = 2;
	static CLOSED = 3;

	readyState: number;
	onopen: (() => void) | null = null;
	onerror: ((event: Event) => void) | null = null;
	onclose: ((event: CloseEvent) => void) | null = null;
	onmessage: ((event: MessageEvent) => void) | null = null;

	readonly sentMessages: string[] = [];

	constructor(public readonly url: string) {
		this.readyState = FakeWebSocket.CONNECTING;
	}

	send(data: string) {
		this.sentMessages.push(data);
	}

	close() {
		this.readyState = FakeWebSocket.CLOSED;
	}

	// Test helpers
	simulateOpen() {
		this.readyState = FakeWebSocket.OPEN;
		this.onopen?.();
	}

	simulateError() {
		this.onerror?.(new Event('error'));
	}

	simulateClose(code = 1000, reason = '') {
		this.readyState = FakeWebSocket.CLOSED;
		// Use a plain object because jsdom's CloseEvent doesn't honour init-dict code/reason.
		const event = { code, reason, wasClean: code === 1000 } as CloseEvent;
		this.onclose?.(event);
	}

	simulateMessage(data: unknown) {
		const event = new MessageEvent('message', { data: JSON.stringify(data) });
		this.onmessage?.(event);
	}

	simulateRawMessage(data: string) {
		const event = new MessageEvent('message', { data });
		this.onmessage?.(event);
	}
}

let fakeSocket: FakeWebSocket;

beforeEach(() => {
	vi.useFakeTimers();
	// websocket.ts references WebSocket.CONNECTING / WebSocket.OPEN at runtime so we attach them.
	const fakeConstructor = Object.assign(
		vi.fn((url: string) => {
			fakeSocket = new FakeWebSocket(url);
			return fakeSocket;
		}),
		{ CONNECTING: 0, OPEN: 1, CLOSING: 2, CLOSED: 3 }
	);
	vi.stubGlobal('WebSocket', fakeConstructor);
});

describe('createSearchWebSocket', () => {
	describe('message handling', () => {
		it('delivers valid server messages to the onMessage callback', () => {
			const ws = createSearchWebSocket();
			const onMessage = vi.fn();
			ws.onMessage(onMessage);
			fakeSocket.simulateOpen();
			fakeSocket.simulateMessage({ type: 'search_started', max_loops: 3 });
			expect(onMessage).toHaveBeenCalledWith({ type: 'search_started', max_loops: 3 });
		});

		it('calls onError for malformed JSON', () => {
			const ws = createSearchWebSocket();
			const onMessage = vi.fn();
			const onError = vi.fn();
			ws.onMessage(onMessage);
			ws.onError(onError);
			fakeSocket.simulateOpen();
			fakeSocket.simulateRawMessage('not valid json{{{');
			expect(onMessage).not.toHaveBeenCalled();
			expect(onError).toHaveBeenCalledWith('Received a malformed message from the server.');
		});

		it('calls onError for JSON with unknown type', () => {
			const ws = createSearchWebSocket();
			const onError = vi.fn();
			const onMessage = vi.fn();
			ws.onMessage(onMessage);
			ws.onError(onError);
			fakeSocket.simulateOpen();
			fakeSocket.simulateMessage({ type: 'not_a_real_message_type', foo: 'bar' });
			expect(onMessage).not.toHaveBeenCalled();
			expect(onError).toHaveBeenCalledWith('Received an unrecognized message from the server.');
		});

		it('calls onError for JSON missing a type field', () => {
			const ws = createSearchWebSocket();
			const onError = vi.fn();
			ws.onMessage(vi.fn());
			ws.onError(onError);
			fakeSocket.simulateOpen();
			fakeSocket.simulateMessage({ data: 42 });
			expect(onError).toHaveBeenCalledWith('Received an unrecognized message from the server.');
		});

		it('calls onError for non-object JSON (e.g. a bare string)', () => {
			const ws = createSearchWebSocket();
			const onError = vi.fn();
			ws.onMessage(vi.fn());
			ws.onError(onError);
			fakeSocket.simulateOpen();
			fakeSocket.simulateRawMessage('"just a string"');
			expect(onError).toHaveBeenCalledWith('Received an unrecognized message from the server.');
		});
	});

	describe('close code mapping', () => {
		it('calls onClose with auth failure message for code 4401', () => {
			const ws = createSearchWebSocket();
			const onClose = vi.fn();
			ws.onClose(onClose);
			fakeSocket.simulateOpen();
			fakeSocket.simulateClose(4401);
			expect(onClose).toHaveBeenCalledWith('Authentication failed. Please sign in and try again.');
		});

		it('calls onClose with configuration message for code 4403', () => {
			const ws = createSearchWebSocket();
			const onClose = vi.fn();
			ws.onClose(onClose);
			fakeSocket.simulateOpen();
			fakeSocket.simulateClose(4403);
			expect(onClose).toHaveBeenCalledWith('Connection refused. Please check your configuration.');
		});

		it('calls onClose with connection lost message for code 1006', () => {
			const ws = createSearchWebSocket();
			const onClose = vi.fn();
			ws.onClose(onClose);
			fakeSocket.simulateOpen();
			fakeSocket.simulateClose(1006);
			expect(onClose).toHaveBeenCalledWith('Connection lost unexpectedly. Please try again.');
		});

		it('does NOT call onClose for a normal close (code 1000)', () => {
			const ws = createSearchWebSocket();
			const onClose = vi.fn();
			ws.onClose(onClose);
			fakeSocket.simulateOpen();
			fakeSocket.simulateClose(1000);
			expect(onClose).not.toHaveBeenCalled();
		});

		it('does NOT call onClose when close() was called intentionally', () => {
			const ws = createSearchWebSocket();
			const onClose = vi.fn();
			ws.onClose(onClose);
			fakeSocket.simulateOpen();
			ws.close();
			fakeSocket.simulateClose(1000);
			expect(onClose).not.toHaveBeenCalled();
		});

		it('includes the code in a generic message for unrecognized close codes', () => {
			const ws = createSearchWebSocket();
			const onClose = vi.fn();
			ws.onClose(onClose);
			fakeSocket.simulateOpen();
			fakeSocket.simulateClose(1011);
			expect(onClose).toHaveBeenCalledWith(
				'Connection closed unexpectedly (code 1011). Please try again.'
			);
		});
	});

	describe('socket error', () => {
		it('calls onError when the browser fires a socket error event', () => {
			const ws = createSearchWebSocket();
			const onError = vi.fn();
			ws.onError(onError);
			fakeSocket.simulateOpen();
			fakeSocket.simulateError();
			expect(onError).toHaveBeenCalledWith('A WebSocket connection error occurred. Please try again.');
		});
	});

	describe('connection timeout', () => {
		it('fires onError and closes the socket when still connecting after 10 seconds', () => {
			const ws = createSearchWebSocket();
			const onError = vi.fn();
			ws.onError(onError);
			// Socket stays in CONNECTING — never calls simulateOpen
			vi.advanceTimersByTime(10_000);
			expect(onError).toHaveBeenCalledWith(
				'Connection timed out. The server did not respond in time.'
			);
			expect(fakeSocket.readyState).toBe(FakeWebSocket.CLOSED);
		});

		it('does not fire timeout if the socket opens before 10 seconds', () => {
			const ws = createSearchWebSocket();
			const onError = vi.fn();
			ws.onError(onError);
			fakeSocket.simulateOpen();
			vi.advanceTimersByTime(10_000);
			expect(onError).not.toHaveBeenCalled();
		});
	});

	describe('send queuing', () => {
		it('queues messages while connecting and flushes them on open', () => {
			const ws = createSearchWebSocket();
			ws.send({ type: 'cancel' });
			expect(fakeSocket.sentMessages).toHaveLength(0);
			fakeSocket.simulateOpen();
			expect(fakeSocket.sentMessages).toHaveLength(1);
			expect(JSON.parse(fakeSocket.sentMessages[0]!)).toEqual({ type: 'cancel' });
		});

		it('sends immediately when already open', () => {
			const ws = createSearchWebSocket();
			fakeSocket.simulateOpen();
			ws.send({ type: 'cancel' });
			expect(fakeSocket.sentMessages).toHaveLength(1);
		});
	});
});
