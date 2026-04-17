import { useCallback, useEffect, useState } from 'react';
import { apiClient } from '../api/client';
import type { CardType, Color, ColorFilterMode, FilterState, Format } from '../types/filters';
import { DEFAULT_FILTER_STATE } from '../types/filters';

export function useFilters() {
	const [filters, setFilters] = useState<FilterState>(DEFAULT_FILTER_STATE);

	useEffect(() => {
		apiClient
			.get<FilterState>('/api/preferences')
			.then((prefs) => {
				setFilters({
					colors: prefs.colors ?? [],
					format: prefs.format ?? null,
					maxCmc: prefs.maxCmc ?? null,
					cardTypes: prefs.cardTypes ?? [],
					colorFilterMode: prefs.colorFilterMode ?? 'identity',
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

	const setColorFilterMode = useCallback((colorFilterMode: ColorFilterMode) => {
		setFilters((prev) => ({ ...prev, colorFilterMode }));
	}, []);

	const savePreferences = useCallback(() => {
		apiClient.put('/api/preferences', filters).catch(() => {
			// silently fail — preferences save is best-effort
		});
	}, [filters]);

	const updateFilters = useCallback((updated: FilterState) => {
		setFilters(updated);
	}, []);

	return {
		filters,
		updateFilters,
		setColor,
		setFormat,
		setMaxCmc,
		setCardTypes,
		setColorFilterMode,
		savePreferences,
	};
}
