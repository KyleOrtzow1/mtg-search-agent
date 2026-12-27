import { useCallback, useEffect, useRef, useState } from 'react';
import { apiClient } from '../api/client';
import type { SearchDraft } from '../auth/googleRedirect';
import { NO_FILTERS, normalizeFilters } from '../lib/filters';
import type { FilterState } from '../types/generated';

const SAVE_DELAY_MS = 500;

/**
 * Holds the search filters. For a signed-in user they start from the saved
 * preferences and edits are saved back. Filters chosen before signing in win
 * over the saved ones, so signing in never changes a search under the user.
 */
export function useFilters(userId: string | null, draft: SearchDraft | null) {
	const [filters, setFilters] = useState<FilterState>(draft?.filters ?? NO_FILTERS);
	const [loadedFor, setLoadedFor] = useState<string | null>(null);
	const hasUnsavedEdit = useRef(draft?.hasEditedFilters ?? false);
	const lastUserId = useRef(userId);

	useEffect(() => {
		const hasSignedOut = lastUserId.current !== null && userId === null;
		lastUserId.current = userId;
		if (hasSignedOut) {
			hasUnsavedEdit.current = false;
			setLoadedFor(null);
			setFilters(NO_FILTERS);
		}
		if (!userId) return;
		let isCancelled = false;
		apiClient
			.get<FilterState>('/api/preferences')
			.then((saved) => {
				if (!isCancelled && !hasUnsavedEdit.current) setFilters(normalizeFilters(saved));
			})
			.catch(() => {
				// Saved filters are a convenience; searching works without them.
			})
			.finally(() => {
				if (!isCancelled) setLoadedFor(userId);
			});
		return () => {
			isCancelled = true;
		};
	}, [userId]);

	const ready = userId !== null && loadedFor === userId;

	useEffect(() => {
		if (!ready || !hasUnsavedEdit.current) return;
		const timer = setTimeout(() => {
			hasUnsavedEdit.current = false;
			apiClient.put('/api/preferences', filters).catch(() => {});
		}, SAVE_DELAY_MS);
		return () => clearTimeout(timer);
	}, [filters, ready]);

	/** An edit by the user, saved as their preference. */
	const updateFilters = useCallback((updated: FilterState) => {
		hasUnsavedEdit.current = true;
		setFilters(updated);
	}, []);

	/** Shows another search's filters without saving them as the preference. */
	const showFilters = useCallback((shown: FilterState) => {
		setFilters(normalizeFilters(shown));
	}, []);

	return { filters, ready, hasUnsavedEdit, updateFilters, showFilters };
}
