export interface Card {
	id: string;
	name: string;
	mana_cost: string;
	type_line: string;
	oracle_text: string;
	colors: string[];
	color_identity: string[];
	cmc: number;
	image_uris?: { normal: string; small: string };
}

export interface CardResult extends Card {
	power_score: number;
	relevant: boolean;
	reasoning: string;
}
