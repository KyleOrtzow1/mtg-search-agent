import type { CardResult } from './card';
import type { FilterState } from './filters';

export interface EvalStats {
	total_returned: number;
	new_cards_evaluated: number;
	cache_hit_count: number;
	relevant_count: number;
	relevant_percentage: number;
	avg_score_relevant: number | null;
	avg_score_top_10_pct: number | null;
	score_distribution: Record<string, number>;
	avg_cmc_relevant: number | null;
	color_distribution: Record<string, number>;
	type_breakdown: Record<string, number>;
}

export interface SearchSession {
	id: string;
	query_text: string;
	filters: FilterState;
	loops_completed: number;
	total_cards_evaluated: number;
	top_cards: CardResult[];
	status: 'completed' | 'cancelled' | 'error';
	created_at: string;
	completed_at: string | null;
}
