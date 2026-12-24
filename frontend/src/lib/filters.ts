import type { CardType, Color, FilterState, Format } from '../types/generated';

export const COLORS: Color[] = ['W', 'U', 'B', 'R', 'G', 'C'];
export const COLOR_NAMES: Record<Color, string> = {
	W: 'White',
	U: 'Blue',
	B: 'Black',
	R: 'Red',
	G: 'Green',
	C: 'Colorless',
};
export const CARD_TYPES: CardType[] = [
	'Creature',
	'Instant',
	'Sorcery',
	'Enchantment',
	'Artifact',
	'Planeswalker',
	'Land',
];
export const FORMAT_NAMES: Record<Format, string> = {
	commander: 'Commander',
	standard: 'Standard',
	modern: 'Modern',
	pioneer: 'Pioneer',
	legacy: 'Legacy',
	vintage: 'Vintage',
	pauper: 'Pauper',
};

export const NO_FILTERS: FilterState = {
	colors: [],
	format: null,
	maxCmc: null,
	cardTypes: [],
	colorFilterMode: 'identity',
};

/** Fills in the fields the API may leave out, so filters can be compared and edited. */
export function normalizeFilters(filters: FilterState): Required<FilterState> {
	return {
		colors: filters.colors ?? [],
		format: filters.format ?? null,
		maxCmc: filters.maxCmc ?? null,
		cardTypes: filters.cardTypes ?? [],
		colorFilterMode: filters.colorFilterMode ?? 'identity',
	};
}

export function sameFilters(a: FilterState, b: FilterState): boolean {
	const key = (filters: FilterState) => {
		const { colors, cardTypes, ...rest } = normalizeFilters(filters);
		return JSON.stringify([
			[...colors].sort(),
			[...cardTypes].sort(),
			rest.format,
			rest.maxCmc,
			// The mode changes nothing until a color is chosen.
			colors.length > 0 ? rest.colorFilterMode : null,
		]);
	};
	return key(a) === key(b);
}

export function hasFilters(filters: FilterState): boolean {
	return !sameFilters(filters, NO_FILTERS);
}

/** The chosen filters in a few words, or an empty string when there are none. */
export function describeFilters(filters: FilterState): string {
	const { colors, cardTypes, format, maxCmc } = normalizeFilters(filters);
	return [
		...colors.map((color) => COLOR_NAMES[color]),
		...cardTypes,
		maxCmc !== null && `Cost up to ${maxCmc}`,
		format && FORMAT_NAMES[format],
	]
		.filter(Boolean)
		.join(', ');
}

/** Adds the item to the list, or takes it out if it is there. */
export function toggle<T>(list: T[], item: T): T[] {
	return list.includes(item) ? list.filter((entry) => entry !== item) : [...list, item];
}

/** Reads the highest mana cost from its text box. Null means any cost. */
export function parseManaCost(value: string): number | null {
	const parsed = Number.parseInt(value, 10);
	return Number.isNaN(parsed) || parsed < 0 ? null : parsed;
}
