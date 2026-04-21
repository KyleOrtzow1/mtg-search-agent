import type { Card, CardResult } from './generated';

export type ResultEvaluationState = 'pending' | 'evaluated';
export type ResultSortField = 'score' | 'cmc';
export type SortDirection = 'asc' | 'desc';

export interface ResultCardItem {
	id: string;
	name: string;
	mana_cost?: string;
	type_line: string;
	oracle_text?: string;
	colors: string[];
	color_identity: string[];
	cmc: number;
	power?: string | null;
	toughness?: string | null;
	loyalty?: string | null;
	image_uris?: Card['image_uris'];
	card_faces?: Card['card_faces'];
	power_score?: number;
	relevant?: boolean;
	reasoning?: string;
	evaluationState: ResultEvaluationState;
	insertionIndex: number;
}

export function toPendingResultCard(card: Card, insertionIndex: number): ResultCardItem {
	return {
		...card,
		mana_cost: card.mana_cost || undefined,
		oracle_text: card.oracle_text || undefined,
		card_faces: card.card_faces?.length ? card.card_faces : undefined,
		evaluationState: 'pending',
		insertionIndex,
	};
}

export function toEvaluatedResultCard(card: CardResult, insertionIndex: number): ResultCardItem {
	return {
		...card,
		mana_cost: card.mana_cost || undefined,
		oracle_text: card.oracle_text || undefined,
		card_faces: card.card_faces?.length ? card.card_faces : undefined,
		evaluationState: 'evaluated',
		insertionIndex,
	};
}
