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
export type ColorFilterMode = 'identity' | 'color';

export interface FilterState {
	colors: Color[];
	format: Format | null;
	maxCmc: number | null;
	cardTypes: CardType[];
	colorFilterMode: ColorFilterMode;
}

export const DEFAULT_FILTER_STATE: FilterState = {
	colors: [],
	format: null,
	maxCmc: null,
	cardTypes: [],
	colorFilterMode: 'identity',
};
