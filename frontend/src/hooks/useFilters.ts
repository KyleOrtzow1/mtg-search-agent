import { useCallback, useEffect, useState } from 'react';
import { apiClient } from '../api/client';
import type { CardType, Color, FilterState, Format } from '../types/filters';

interface PreferencesResponse {
	default_colors: Color[] | null;
	default_format: Format | null;
	default_max_cmc: number | null;
}

const DEFAULT_FILTERS: FilterState = {
	colors: [],
	format: null,
	maxCmc: null,
	cardTypes: [],
};

export function useFilters() {
	const [filters, setFilters] = useState<FilterState>(DEFAULT_FILTERS);

	useEffect(() => {
		apiClient
			.get<PreferencesResponse>('/api/preferences')
			.then((prefs) => {
				setFilters({
					colors: prefs.default_colors ?? [],
					format: prefs.default_format ?? null,
					maxCmc: prefs.default_max_cmc ?? null,
					cardTypes: [],
				});
			})
			.catch(() => {
				// keep defaults if preferences load fails
			});
	}, []);

	const setColor = useCallback((color: Color, checked: boolean) => {
		setFilters((prev) => ({
			...prev,
			colors: checked ? [...prev.colors, color] : prev.colors.filter((c) => c !== color),
		}));
	}, []);

	const setFormat = useCallback((format: Format | null) => {
		setFilters((prev) => ({ ...prev, format }));
	}, []);

	const setMaxCmc = useCallback((maxCmc: number | null) => {
		setFilters((prev) => ({ ...prev, maxCmc }));
	}, []);

	const setCardTypes = useCallback((cardType: CardType, checked: boolean) => {
		setFilters((prev) => ({
			...prev,
			cardTypes: checked
				? [...prev.cardTypes, cardType]
				: prev.cardTypes.filter((t) => t !== cardType),
		}));
	}, []);

	const savePreferences = useCallback(() => {
		apiClient
			.put('/api/preferences', {
				default_colors: filters.colors,
				default_format: filters.format,
				default_max_cmc: filters.maxCmc,
			})
			.catch(() => {
				// silently fail — preferences save is best-effort
			});
	}, [filters]);

	const updateFilters = useCallback((updated: FilterState) => {
		setFilters(updated);
	}, []);

	return { filters, updateFilters, setColor, setFormat, setMaxCmc, setCardTypes, savePreferences };
}
