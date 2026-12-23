import type { FilterState } from '../types/generated';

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
