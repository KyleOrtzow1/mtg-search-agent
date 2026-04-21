import { useCallback, useRef, useState } from 'react';
import { createSearchWebSocket } from '../api/websocket';
import type { SearchWebSocket } from '../api/websocket';
import type { CardResult, EvalStats, FilterState } from '../types/generated';

export type SearchStatus = 'idle' | 'connecting' | 'searching' | 'complete' | 'cancelled' | 'error';

export interface SearchState {
	status: SearchStatus;
	submittedQuery: string | null;
	currentLoop: number;
	currentQuery: string | null;
	evalProgress: { evaluated: number; total: number } | null;
	stats: EvalStats | null;
	topCards: CardResult[];
	error: string | null;
}

const INITIAL_STATE: SearchState = {
	status: 'idle',
	submittedQuery: null,
	currentLoop: 0,
	currentQuery: null,
	evalProgress: null,
	stats: null,
	topCards: [],
	error: null,
};

export function useSearch(token: string | null) {
	const [state, setState] = useState<SearchState>(INITIAL_STATE);
	const wsRef = useRef<SearchWebSocket | null>(null);

	const startSearch = useCallback(
		(query: string, filters: FilterState) => {
			if (!token) return;

			wsRef.current?.close();
			setState({ ...INITIAL_STATE, status: 'connecting', submittedQuery: query });

			const ws = createSearchWebSocket(token);
			wsRef.current = ws;

			ws.onMessage((msg) => {
				switch (msg.type) {
					case 'search_started':
						setState((prev) => ({ ...prev, status: 'searching' }));
						break;
					case 'loop_started':
						setState((prev) => ({
							...prev,
							currentLoop: msg.iteration,
							currentQuery: null,
							evalProgress: null,
						}));
						break;
					case 'query_generated':
						setState((prev) => ({ ...prev, currentQuery: msg.query }));
						break;
					case 'evaluation_progress':
						setState((prev) => ({
							...prev,
							evalProgress: { evaluated: msg.cards_evaluated, total: msg.total_cards },
						}));
						break;
					case 'evaluation_complete':
						setState((prev) => ({ ...prev, stats: msg.stats }));
						break;
					case 'search_complete':
						setState((prev) => ({
							...prev,
							status: 'complete',
							topCards: msg.top_cards,
						}));
						ws.close();
						break;
					case 'search_in_progress':
						setState((prev) => ({
							...prev,
							status: 'searching',
							currentQuery: msg.query,
						}));
						break;
					case 'cancelled':
						setState((prev) => ({ ...prev, status: 'cancelled' }));
						ws.close();
						break;
					case 'error':
						setState((prev) => ({ ...prev, status: 'error', error: msg.message }));
						ws.close();
						break;
					default:
						break;
				}
			});

			// Send start after a tick so the WebSocket has a chance to transition
			// to OPEN — avoids queue-drain edge cases in certain environments.
			setTimeout(() => {
				ws.send({ type: 'start_search', query, filters });
			}, 0);
		},
		[token]
	);

	const cancel = useCallback(() => {
		wsRef.current?.send({ type: 'cancel' });
	}, []);

	return { ...state, startSearch, cancel };
}
