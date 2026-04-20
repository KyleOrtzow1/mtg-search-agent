import { useCallback, useEffect, useRef, useState } from 'react';
import { apiClient } from '../api/client';
import type { CardType, Color, FilterState, Format } from '../types/generated';
import type { ColorFilterMode } from '../types/utils';

const DEFAULT_FILTER_STATE: FilterState = {
	colors: [],
	format: null,
	maxCmc: null,
	cardTypes: [],
	colorFilterMode: 'identity',
};

export function useFilters() {
	const [filters, setFilters] = useState<FilterState>(DEFAULT_FILTER_STATE);
	const hasLoadedPrefs = useRef(false);
	const skipNextSave = useRef(false);

	useEffect(() => {
		apiClient
			.get<FilterState>('/api/preferences')
			.then((prefs) => {
				skipNextSave.current = true;
				setFilters({
					colors: prefs.colors ?? [],
					format: prefs.format ?? null,
					maxCmc: prefs.maxCmc ?? null,
					cardTypes: prefs.cardTypes ?? [],
					colorFilterMode: prefs.colorFilterMode ?? 'identity',
				});
				hasLoadedPrefs.current = true;
			})
			.catch(() => {
				hasLoadedPrefs.current = true;
			});
	}, []);

	useEffect(() => {
		if (!hasLoadedPrefs.current) return;
		if (skipNextSave.current) {
			skipNextSave.current = false;
			return;
		}
		const timer = setTimeout(() => {
			apiClient.put('/api/preferences', filters).catch(() => {});
		}, 500);
		return () => clearTimeout(timer);
	}, [filters]);

	const setColor = useCallback((color: Color, checked: boolean) => {
		setFilters((prev) => {
			const current = prev.colors ?? [];
			return {
				...prev,
				colors: checked ? [...current, color] : current.filter((c) => c !== color),
			};
		});
	}, []);

	const setFormat = useCallback((format: Format | null) => {
		setFilters((prev) => ({ ...prev, format }));
	}, []);

	const setMaxCmc = useCallback((maxCmc: number | null) => {
		setFilters((prev) => ({ ...prev, maxCmc }));
	}, []);

	const setCardTypes = useCallback((cardType: CardType, checked: boolean) => {
		setFilters((prev) => {
			const current = prev.cardTypes ?? [];
			return {
				...prev,
				cardTypes: checked ? [...current, cardType] : current.filter((t) => t !== cardType),
			};
		});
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
