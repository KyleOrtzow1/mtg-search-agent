import { useCallback, useRef, useState } from 'react';
import { createSearchWebSocket } from '../api/websocket';
import type { SearchWebSocket } from '../api/websocket';
import type { Card, CardResult, EvalStats, FilterState } from '../types/generated';
import type { ResultCardItem } from '../types/results';
import { toEvaluatedResultCard, toPendingResultCard } from '../types/results';

const KNOWN_COLORS = ['W', 'U', 'B', 'R', 'G', 'C'] as const;
const KNOWN_TYPES = [
	'Creature',
	'Instant',
	'Sorcery',
	'Enchantment',
	'Artifact',
	'Planeswalker',
	'Land',
] as const;

function isKnownColor(color: string): color is (typeof KNOWN_COLORS)[number] {
	return KNOWN_COLORS.includes(color as (typeof KNOWN_COLORS)[number]);
}

export type SearchStatus = 'idle' | 'connecting' | 'searching' | 'complete' | 'cancelled' | 'error';
export type SearchPhase = 'generating' | 'searching' | 'evaluating';

/** One place the search looked. Counts are null until they are known. */
export interface SearchRound {
	/** In words, what this round looked for. */
	query: string;
	explanation: string;
	read: number | null;
	fits: number | null;
}

export interface SearchState {
	/** Goes up by one with every search started. */
	searchId: number;
	status: SearchStatus;
	submittedQuery: string | null;
	submittedFilters: FilterState | null;
	rounds: SearchRound[];
	stopping: boolean;
	currentLoop: number;
	maxLoops: number;
	phase: SearchPhase | null;
	currentQuery: string | null;
	evalProgress: { evaluated: number; total: number } | null;
	stats: EvalStats | null;
	cards: ResultCardItem[];
	/** The last card found to fit. */
	latestFitId: string | null;
	error: string | null;
}

const DEFAULT_MAX_LOOPS = 5;

const INITIAL_STATE: SearchState = {
	searchId: 0,
	status: 'idle',
	submittedQuery: null,
	submittedFilters: null,
	rounds: [],
	stopping: false,
	currentLoop: 0,
	maxLoops: DEFAULT_MAX_LOOPS,
	phase: null,
	currentQuery: null,
	evalProgress: null,
	stats: null,
	cards: [],
	latestFitId: null,
	error: null,
};

function updateLastRound(rounds: SearchRound[], change: Partial<SearchRound>): SearchRound[] {
	return rounds.map((round, index) =>
		index === rounds.length - 1 ? { ...round, ...change } : round
	);
}

function appendPendingCards(existing: ResultCardItem[], cards: Card[]): ResultCardItem[] {
	const next = [...existing];
	const byId = new Map(next.map((card) => [card.id, card]));
	let insertionIndex = next.length;

	for (const card of cards) {
		if (byId.has(card.id)) continue;
		const pending = toPendingResultCard(card, insertionIndex);
		next.push(pending);
		byId.set(card.id, pending);
		insertionIndex += 1;
	}

	return next;
}

function mergeEvaluatedCards(existing: ResultCardItem[], results: CardResult[]): ResultCardItem[] {
	const existingById = new Map(existing.map((card) => [card.id, card]));
	let insertionIndex = existing.length;

	for (const result of results) {
		const previous = existingById.get(result.id);
		existingById.set(
			result.id,
			previous
				? {
						...previous,
						...result,
						mana_cost: result.mana_cost || undefined,
						oracle_text: result.oracle_text || undefined,
						card_faces: result.card_faces?.length ? result.card_faces : undefined,
						power_score: result.power_score,
						relevant: result.relevant,
						reasoning: result.reasoning,
						evaluationState: 'evaluated',
					}
				: toEvaluatedResultCard(result, insertionIndex++)
		);
	}

	return [...existingById.values()].sort((a, b) => a.insertionIndex - b.insertionIndex);
}

/** Orders the search's final picks as the server ranked them, so equal scores keep that order. */
function putFirst(cards: ResultCardItem[], ranked: CardResult[]): ResultCardItem[] {
	const ranks = new Map(ranked.map((card, index) => [card.id, index]));
	const rankOf = (card: ResultCardItem) => ranks.get(card.id) ?? ranked.length;
	return [...cards]
		.sort((a, b) => rankOf(a) - rankOf(b) || a.insertionIndex - b.insertionIndex)
		.map((card, insertionIndex) => ({ ...card, insertionIndex }));
}

function buildAccumulatedStats(
	previousStats: EvalStats | null,
	cards: ResultCardItem[],
	loopStats: EvalStats
): EvalStats {
	const evaluatedCards = cards.filter((card) => card.evaluationState === 'evaluated');
	const relevantCards = evaluatedCards.filter((card) => card.relevant === true);
	const relevantCount = relevantCards.length;
	const relevantPercentage = evaluatedCards.length > 0 ? relevantCount / evaluatedCards.length : 0;
	const relevantScores = relevantCards
		.map((card) => card.power_score)
		.filter((score): score is number => score != null);
	const avgScoreRelevant =
		relevantScores.length > 0
			? relevantScores.reduce((sum, score) => sum + score, 0) / relevantScores.length
			: null;
	const topCount =
		relevantScores.length > 0 ? Math.max(1, Math.floor(relevantScores.length / 10)) : 0;
	const avgScoreTop10Pct =
		topCount > 0
			? [...relevantScores]
					.sort((left, right) => right - left)
					.slice(0, topCount)
					.reduce((sum, score) => sum + score, 0) / topCount
			: null;
	const avgCmcRelevant =
		relevantCards.length > 0
			? relevantCards.reduce((sum, card) => sum + card.cmc, 0) / relevantCards.length
			: null;
	const scoreDistribution = { '1-3': 0, '4-6': 0, '7-10': 0 };

	for (const card of relevantCards) {
		if (card.power_score == null) continue;
		if (card.power_score <= 3) scoreDistribution['1-3'] += 1;
		else if (card.power_score <= 6) scoreDistribution['4-6'] += 1;
		else scoreDistribution['7-10'] += 1;
	}

	const colorDistribution = { W: 0, U: 0, B: 0, R: 0, G: 0, C: 0 };

	for (const card of relevantCards) {
		if (card.color_identity.length > 0) {
			for (const color of card.color_identity) {
				if (isKnownColor(color)) colorDistribution[color] += 1;
			}
		} else {
			colorDistribution.C += 1;
		}
	}

	const typeBreakdown: EvalStats['type_breakdown'] = {};

	for (const card of relevantCards) {
		for (const typeWord of KNOWN_TYPES) {
			if (card.type_line.includes(typeWord)) {
				typeBreakdown[typeWord] = (typeBreakdown[typeWord] ?? 0) + 1;
			}
		}
	}

	return {
		total_returned: (previousStats?.total_returned ?? 0) + loopStats.total_returned,
		new_cards_evaluated: (previousStats?.new_cards_evaluated ?? 0) + loopStats.new_cards_evaluated,
		cache_hit_count: (previousStats?.cache_hit_count ?? 0) + loopStats.cache_hit_count,
		relevant_count: relevantCount,
		relevant_percentage: relevantPercentage,
		avg_score_relevant: avgScoreRelevant,
		avg_score_top_10_pct: avgScoreTop10Pct,
		score_distribution: scoreDistribution,
		avg_cmc_relevant: avgCmcRelevant,
		color_distribution: colorDistribution,
		type_breakdown: typeBreakdown,
	};
}

export function useSearch() {
	const [state, setState] = useState<SearchState>(INITIAL_STATE);
	const wsRef = useRef<SearchWebSocket | null>(null);

	const startSearch = useCallback((query: string, filters: FilterState) => {
		wsRef.current?.close();
		setState((prev) => ({
			...INITIAL_STATE,
			searchId: prev.searchId + 1,
			status: 'connecting',
			submittedQuery: query,
			submittedFilters: filters,
		}));

		const ws = createSearchWebSocket();
		wsRef.current = ws;

		const isTerminal = (status: SearchStatus) =>
			status === 'complete' || status === 'cancelled' || status === 'error';

		ws.onError((message) => {
			setState((prev) => {
				if (isTerminal(prev.status)) return prev;
				return { ...prev, status: 'error', error: message, phase: null };
			});
		});

		ws.onClose((message) => {
			setState((prev) => {
				if (isTerminal(prev.status)) return prev;
				return { ...prev, status: 'error', error: message, phase: null };
			});
		});

		ws.onMessage((msg) => {
			switch (msg.type) {
				case 'search_started':
					setState((prev) => ({
						...prev,
						status: 'searching',
						maxLoops: msg.max_loops,
					}));
					break;
				case 'loop_started':
					setState((prev) => ({
						...prev,
						currentLoop: msg.iteration,
						phase: 'generating',
						currentQuery: null,
						evalProgress: null,
					}));
					break;
				case 'query_generated':
					setState((prev) => ({
						...prev,
						currentQuery: msg.query,
						rounds: [
							...prev.rounds,
							{
								query: msg.query,
								explanation: msg.explanation,
								read: null,
								fits: null,
							},
						],
						phase: 'searching',
					}));
					break;
				case 'cards_found':
					setState((prev) => ({
						...prev,
						cards: appendPendingCards(prev.cards, msg.cards),
						rounds: updateLastRound(prev.rounds, { read: msg.new_cards }),
						phase: 'evaluating',
					}));
					break;
				case 'evaluation_progress':
					setState((prev) => ({
						...prev,
						evalProgress: { evaluated: msg.cards_evaluated, total: msg.total_cards },
						phase: 'evaluating',
					}));
					break;
				case 'evaluation_batch':
					setState((prev) => ({
						...prev,
						cards: mergeEvaluatedCards(prev.cards, msg.results),
						latestFitId: msg.results.filter((card) => card.relevant).at(-1)?.id ?? prev.latestFitId,
					}));
					break;
				case 'evaluation_complete':
					setState((prev) => ({
						...prev,
						stats: buildAccumulatedStats(prev.stats, prev.cards, msg.stats),
						rounds: updateLastRound(prev.rounds, { fits: msg.stats.relevant_count }),
					}));
					break;
				case 'search_complete':
					setState((prev) => ({
						...prev,
						cards: putFirst(prev.cards, msg.top_cards),
						status: 'complete',
						phase: null,
					}));
					ws.close();
					break;
				case 'search_in_progress':
					// The server sends nothing more about the earlier search on this
					// connection, so waiting here would look like a search that never ends.
					setState((prev) => ({
						...prev,
						status: 'error',
						error: `Your earlier search, “${msg.query}”, is still finishing. Try again in a minute.`,
						phase: null,
					}));
					ws.close();
					break;
				case 'cancelled':
					setState((prev) => ({ ...prev, status: 'cancelled', phase: null }));
					ws.close();
					break;
				case 'error':
					setState((prev) => ({ ...prev, status: 'error', error: msg.message, phase: null }));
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
	}, []);

	const cancel = useCallback(() => {
		wsRef.current?.send({ type: 'cancel' });
		setState((prev) => ({ ...prev, stopping: true }));
	}, []);

	const reset = useCallback(() => {
		wsRef.current?.close();
		wsRef.current = null;
		setState(INITIAL_STATE);
	}, []);

	return { ...state, startSearch, cancel, reset };
}
