import { renderHook } from '@testing-library/react';
import { act } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { sortCards } from '../src/components/ResultsTable';
import { useSearch } from '../src/hooks/useSearch';
import type { Card, CardResult, FilterState, ServerMessage } from '../src/types/generated';

const websocketMock = vi.hoisted(() => {
	let onMessage: ((msg: ServerMessage) => void) | null = null;
	let onError: ((message: string) => void) | null = null;
	let onClose: ((message: string) => void) | null = null;
	const socket = {
		send: vi.fn(),
		onMessage: vi.fn((callback: (msg: ServerMessage) => void) => {
			onMessage = callback;
		}),
		onError: vi.fn((callback: (message: string) => void) => {
			onError = callback;
		}),
		onClose: vi.fn((callback: (message: string) => void) => {
			onClose = callback;
		}),
		close: vi.fn(),
	};

	return {
		emit(message: ServerMessage) {
			onMessage?.(message);
		},
		emitError(message: string) {
			onError?.(message);
		},
		emitClose(message: string) {
			onClose?.(message);
		},
		reset() {
			onMessage = null;
			onError = null;
			onClose = null;
			socket.send.mockReset();
			socket.onMessage.mockClear();
			socket.onError.mockClear();
			socket.onClose.mockClear();
			socket.close.mockReset();
		},
		socket,
	};
});

vi.mock('../src/api/websocket', () => ({
	createSearchWebSocket: vi.fn(() => websocketMock.socket),
}));

const DEFAULT_FILTERS: FilterState = {
	colors: [],
	format: null,
	maxCmc: null,
	cardTypes: [],
	colorFilterMode: 'identity',
};

function makeCard(overrides: Partial<Card> = {}): Card {
	return {
		id: 'card-1',
		name: 'Chronos Weaver',
		mana_cost: '{2}{U}',
		type_line: 'Creature — Wizard',
		oracle_text: 'Flash',
		colors: ['U'],
		color_identity: ['U'],
		cmc: 3,
		power: null,
		toughness: null,
		loyalty: null,
		image_uris: { normal: 'https://example.com/front.png' },
		card_faces: [],
		...overrides,
	};
}

function makeCardResult(overrides: Partial<CardResult> = {}): CardResult {
	return {
		...makeCard(),
		power_score: 9,
		relevant: true,
		reasoning: 'High synergy with flash strategies.',
		...overrides,
	};
}

describe('useSearch', () => {
	beforeEach(() => {
		vi.useFakeTimers();
		websocketMock.reset();
	});

	it('streams raw cards, merges evaluation batches, and keeps the live card pool after completion', () => {
		const { result } = renderHook(() => useSearch());

		act(() => {
			result.current.startSearch('dimir flash', DEFAULT_FILTERS);
			vi.runAllTimers();
		});

		expect(websocketMock.socket.send).toHaveBeenCalledWith({
			type: 'start_search',
			query: 'dimir flash',
			filters: DEFAULT_FILTERS,
		});

		act(() => {
			websocketMock.emit({ type: 'search_started', max_loops: 5 });
			websocketMock.emit({ type: 'loop_started', iteration: 1 });
			websocketMock.emit({
				type: 'cards_found',
				total_returned: 1,
				new_cards: 1,
				cached: 0,
				cards: [makeCard()],
			});
		});

		expect(result.current.status).toBe('searching');
		expect(result.current.cards).toHaveLength(1);
		expect(result.current.cards[0]?.evaluationState).toBe('pending');
		expect(result.current.cards[0]?.power_score).toBeUndefined();

		act(() => {
			websocketMock.emit({
				type: 'evaluation_batch',
				results: [makeCardResult({ power_score: 8.8, relevant: true })],
			});
		});

		expect(result.current.cards[0]?.evaluationState).toBe('evaluated');
		expect(result.current.cards[0]?.power_score).toBe(8.8);
		expect(result.current.cards[0]?.reasoning).toContain('High synergy');

		act(() => {
			websocketMock.emit({ type: 'search_complete', top_cards: [], total_loops: 1 });
		});

		expect(result.current.status).toBe('complete');
		expect(result.current.cards).toHaveLength(1);
		expect(result.current.cards[0]?.name).toBe('Chronos Weaver');
	});

	it('puts the final picks first, in the order the server ranked them', () => {
		const { result } = renderHook(() => useSearch());
		const [a, b, c] = [
			makeCardResult({ id: 'a' }),
			makeCardResult({ id: 'b' }),
			makeCardResult({ id: 'c' }),
		];

		act(() => {
			result.current.startSearch('dimir flash', DEFAULT_FILTERS);
			vi.runAllTimers();
		});
		act(() => {
			websocketMock.emit({ type: 'search_started', max_loops: 6 });
			websocketMock.emit({ type: 'evaluation_batch', results: [a, b, c] });
			websocketMock.emit({ type: 'search_complete', top_cards: [c, b], total_loops: 1 });
		});

		expect(sortCards(result.current.cards, { field: 'score', reversed: false })).toMatchObject([
			{ id: 'c' },
			{ id: 'b' },
			{ id: 'a' },
		]);
	});

	it('accumulates stats across loops instead of replacing them with the latest loop payload', () => {
		const { result } = renderHook(() => useSearch());

		act(() => {
			result.current.startSearch('dimir flash', DEFAULT_FILTERS);
			vi.runAllTimers();
		});

		act(() => {
			websocketMock.emit({ type: 'search_started', max_loops: 5 });
			websocketMock.emit({ type: 'loop_started', iteration: 1 });
			websocketMock.emit({
				type: 'cards_found',
				total_returned: 2,
				new_cards: 2,
				cached: 0,
				cards: [
					makeCard({ id: 'loop1-a', name: 'First Loop Mage', cmc: 2 }),
					makeCard({
						id: 'loop1-b',
						name: 'First Loop Ritual',
						cmc: 4,
						colors: ['B'],
						color_identity: ['B'],
					}),
				],
			});
			websocketMock.emit({
				type: 'evaluation_batch',
				results: [
					makeCardResult({
						id: 'loop1-a',
						name: 'First Loop Mage',
						cmc: 2,
						power_score: 9,
						relevant: true,
					}),
					makeCardResult({
						id: 'loop1-b',
						name: 'First Loop Ritual',
						cmc: 4,
						colors: ['B'],
						color_identity: ['B'],
						power_score: 2,
						relevant: false,
					}),
				],
			});
			websocketMock.emit({
				type: 'evaluation_complete',
				stats: {
					total_returned: 2,
					new_cards_evaluated: 2,
					cache_hit_count: 0,
					relevant_count: 1,
					relevant_percentage: 0.5,
					avg_score_relevant: 9,
					avg_score_top_10_pct: 9,
					avg_cmc_relevant: 2,
					score_distribution: { '1-3': 0, '4-6': 0, '7-10': 1 },
					color_distribution: { W: 0, U: 1, B: 0, R: 0, G: 0, C: 0 },
					type_breakdown: { Creature: 1 },
				},
			});
		});

		expect(result.current.stats).toMatchObject({
			total_returned: 2,
			new_cards_evaluated: 2,
			cache_hit_count: 0,
			relevant_count: 1,
			relevant_percentage: 0.5,
		});

		act(() => {
			websocketMock.emit({ type: 'loop_started', iteration: 2 });
			websocketMock.emit({
				type: 'cards_found',
				total_returned: 3,
				new_cards: 1,
				cached: 2,
				cards: [
					makeCard({
						id: 'loop2-a',
						name: 'Second Loop Drake',
						cmc: 3,
						colors: ['U'],
						color_identity: ['U'],
					}),
				],
			});
			websocketMock.emit({
				type: 'evaluation_batch',
				results: [
					makeCardResult({
						id: 'loop2-a',
						name: 'Second Loop Drake',
						cmc: 3,
						power_score: 8,
						relevant: true,
					}),
				],
			});
			websocketMock.emit({
				type: 'evaluation_complete',
				stats: {
					total_returned: 3,
					new_cards_evaluated: 1,
					cache_hit_count: 2,
					relevant_count: 1,
					relevant_percentage: 1,
					avg_score_relevant: 8,
					avg_score_top_10_pct: 8,
					avg_cmc_relevant: 3,
					score_distribution: { '1-3': 0, '4-6': 0, '7-10': 1 },
					color_distribution: { W: 0, U: 1, B: 0, R: 0, G: 0, C: 0 },
					type_breakdown: { Creature: 1 },
				},
			});
		});

		expect(result.current.stats).toMatchObject({
			total_returned: 5,
			new_cards_evaluated: 3,
			cache_hit_count: 2,
			relevant_count: 2,
			relevant_percentage: 2 / 3,
			avg_score_relevant: 8.5,
			avg_score_top_10_pct: 9,
			avg_cmc_relevant: 2.5,
			score_distribution: { '1-3': 0, '4-6': 0, '7-10': 2 },
			color_distribution: { W: 0, U: 2, B: 0, R: 0, G: 0, C: 0 },
			type_breakdown: { Creature: 2 },
		});
	});

	it('sets error state when the socket fires an onError callback', () => {
		const { result } = renderHook(() => useSearch());

		act(() => {
			result.current.startSearch('dimir flash', DEFAULT_FILTERS);
			vi.runAllTimers();
		});

		act(() => {
			websocketMock.emitError('A WebSocket connection error occurred. Please try again.');
		});

		expect(result.current.status).toBe('error');
		expect(result.current.error).toBe('A WebSocket connection error occurred. Please try again.');
	});

	it('sets error state when the socket fires an onClose callback', () => {
		const { result } = renderHook(() => useSearch());

		act(() => {
			result.current.startSearch('dimir flash', DEFAULT_FILTERS);
			vi.runAllTimers();
		});

		act(() => {
			websocketMock.emitClose('Authentication failed. Please sign in and try again.');
		});

		expect(result.current.status).toBe('error');
		expect(result.current.error).toBe('Authentication failed. Please sign in and try again.');
	});

	it('suppresses onError after a successful search_complete', () => {
		const { result } = renderHook(() => useSearch());

		act(() => {
			result.current.startSearch('dimir flash', DEFAULT_FILTERS);
			vi.runAllTimers();
		});

		act(() => {
			websocketMock.emit({ type: 'search_started', max_loops: 5 });
			websocketMock.emit({ type: 'search_complete', top_cards: [], total_loops: 1 });
		});

		expect(result.current.status).toBe('complete');

		act(() => {
			websocketMock.emitError('Connection closed unexpectedly.');
		});

		expect(result.current.status).toBe('complete');
		expect(result.current.error).toBeNull();
	});

	it('suppresses onClose after a cancelled search', () => {
		const { result } = renderHook(() => useSearch());

		act(() => {
			result.current.startSearch('dimir flash', DEFAULT_FILTERS);
			vi.runAllTimers();
		});

		act(() => {
			websocketMock.emit({ type: 'cancelled' });
		});

		expect(result.current.status).toBe('cancelled');

		act(() => {
			websocketMock.emitClose('Connection lost unexpectedly. Please try again.');
		});

		expect(result.current.status).toBe('cancelled');
		expect(result.current.error).toBeNull();
	});

	it('keeps the query and counts of every round', () => {
		const { result } = renderHook(() => useSearch());
		act(() => {
			result.current.startSearch('dimir flash', DEFAULT_FILTERS);
			vi.runAllTimers();
			websocketMock.emit({ type: 'search_started', max_loops: 5 });
			websocketMock.emit({ type: 'query_generated', query: 'Cards with flash', explanation: 'Flash.' });
			websocketMock.emit({
				type: 'cards_found',
				total_returned: 4,
				new_cards: 3,
				cached: 1,
				cards: [makeCard()],
			});
			websocketMock.emit({ type: 'query_generated', query: 'Flash enablers', explanation: 'Keyword.' });
		});
		expect(result.current.rounds).toEqual([
			{ query: 'Cards with flash', explanation: 'Flash.', read: 3, fits: null },
			{ query: 'Flash enablers', explanation: 'Keyword.', read: null, fits: null },
		]);
	});

	it('does not wait on an earlier search that is still running', () => {
		const { result } = renderHook(() => useSearch());
		act(() => {
			result.current.startSearch('dimir flash', DEFAULT_FILTERS);
			vi.runAllTimers();
			websocketMock.emit({ type: 'search_in_progress', query: 'old search' });
		});
		expect(result.current.status).toBe('error');
		expect(result.current.error).toContain('old search');
		expect(websocketMock.socket.close).toHaveBeenCalled();
	});

	it('returns to idle on reset', () => {
		const { result } = renderHook(() => useSearch());
		act(() => {
			result.current.startSearch('dimir flash', DEFAULT_FILTERS);
			result.current.reset();
		});
		expect(result.current.status).toBe('idle');
		expect(websocketMock.socket.close).toHaveBeenCalled();
	});
});
