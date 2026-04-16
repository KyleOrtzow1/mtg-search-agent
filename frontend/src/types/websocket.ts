import type { CardResult } from './card';
import type { EvalStats } from './search';

export type ServerMessage =
	| { type: 'search_started'; max_loops: number }
	| { type: 'loop_started'; iteration: number }
	| { type: 'query_generated'; query: string; explanation: string }
	| { type: 'scryfall_results'; total_returned: number; new_cards: number; cached: number }
	| { type: 'evaluation_progress'; cards_evaluated: number; total_cards: number }
	| { type: 'evaluation_complete'; stats: EvalStats }
	| { type: 'decision'; should_continue: boolean; reasoning: string }
	| { type: 'search_complete'; top_cards: CardResult[]; total_loops: number }
	| { type: 'error'; message: string; recoverable: boolean }
	| { type: 'cancelled' }
	| { type: 'search_in_progress'; query: string };

export type ClientMessage =
	| { type: 'start_search'; query: string; filters: import('./filters').FilterState }
	| { type: 'cancel' };
