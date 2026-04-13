export type Color = 'W' | 'U' | 'B' | 'R' | 'G' | 'C';
export type Format =
	| 'commander'
	| 'standard'
	| 'modern'
	| 'pioneer'
	| 'legacy'
	| 'vintage'
	| 'pauper';
export type CardType =
	| 'Creature'
	| 'Instant'
	| 'Sorcery'
	| 'Enchantment'
	| 'Artifact'
	| 'Planeswalker'
	| 'Land';

export interface FilterState {
	colors: Color[];
	format: Format | null;
	maxCmc: number | null;
	cardTypes: CardType[];
}
