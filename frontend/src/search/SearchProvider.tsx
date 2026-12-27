import { type ReactNode, createContext, useCallback, useContext, useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthProvider';
import { useSignInPrompt } from '../auth/SignInPrompt';
import type { SearchDraft } from '../auth/googleRedirect';
import { useFilters } from '../hooks/useFilters';
import { useSearch } from '../hooks/useSearch';
import type { FilterState, SearchSessionSummary } from '../types/generated';
import { focusSearchBox } from './focusSearchBox';

/** How long the landing page takes to clear before the search page opens. */
const LEAVE_MS = 360;

interface RequestedSearch {
	query: string;
	filters?: FilterState;
}

function useSearchControls(draft: SearchDraft | null) {
	const { user, isRestoringSession } = useAuth();
	const { askToSignIn, searchDraft } = useSignInPrompt();
	const { filters, ready, hasUnsavedEdit, updateFilters, showFilters } = useFilters(
		user?.id ?? null,
		draft
	);
	const { startSearch, cancel, reset, ...search } = useSearch();
	const [query, setQuery] = useState(draft?.query ?? '');
	const [requested, setRequested] = useState<RequestedSearch | null>(
		draft?.isRequested ? { query: draft.query } : null
	);
	const [isLeavingLanding, setIsLeavingLanding] = useState(false);
	const navigate = useNavigate();
	const { pathname } = useLocation();

	const isSearching = search.status === 'connecting' || search.status === 'searching';

	useEffect(() => {
		searchDraft.current = {
			query,
			filters,
			hasEditedFilters: hasUnsavedEdit.current,
			isRequested: requested !== null,
		};
	}, [searchDraft, query, filters, hasUnsavedEdit, requested]);

	/** Runs a search, asking the user to sign in first if they have not. */
	const runSearch = useCallback(
		(text: string, withFilters?: FilterState) => {
			const trimmed = text.trim();
			if (!trimmed || isSearching) return;
			setQuery(trimmed);
			if (withFilters) updateFilters(withFilters);
			setRequested({ query: trimmed, filters: withFilters });
		},
		[isSearching, updateFilters]
	);

	/** Clears the last search for a new one. The filters stay as they are. */
	const startOver = useCallback(() => {
		reset();
		setQuery('');
	}, [reset]);

	/** Puts a past search back in the search box, ready to be changed. */
	const reviseSearch = useCallback(
		(session: SearchSessionSummary) => {
			if (!isSearching) reset();
			setQuery(session.query_text);
			showFilters(session.filters);
			navigate('/search');
			focusSearchBox();
		},
		[isSearching, reset, showFilters, navigate]
	);

	useEffect(() => {
		if (!requested || isRestoringSession) return;
		if (!user) {
			askToSignIn('search', () => setRequested(null));
			return;
		}
		if (!ready) return;
		setRequested(null);
		startSearch(requested.query, requested.filters ?? filters);
		if (pathname === '/') setIsLeavingLanding(true);
		else navigate('/search');
	}, [
		requested,
		isRestoringSession,
		user,
		ready,
		filters,
		pathname,
		askToSignIn,
		startSearch,
		navigate,
	]);

	useEffect(() => {
		if (!isLeavingLanding) return;
		const wantsLessMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
		const timer = setTimeout(
			() => {
				setIsLeavingLanding(false);
				navigate('/search');
			},
			wantsLessMotion ? 0 : LEAVE_MS
		);
		return () => clearTimeout(timer);
	}, [isLeavingLanding, navigate]);

	useEffect(() => {
		if (user || isRestoringSession) return;
		reset();
	}, [user, isRestoringSession, reset]);

	return {
		search,
		isSearching,
		isLeavingLanding,
		isStartingSearch: requested !== null || isLeavingLanding,
		query,
		setQuery,
		filters,
		updateFilters,
		showFilters,
		runSearch,
		startOver,
		reviseSearch,
		stopSearch: cancel,
	};
}

type SearchContextValue = ReturnType<typeof useSearchControls>;

const SearchContext = createContext<SearchContextValue | null>(null);

/** Keeps the running search alive while the user moves between pages. */
export function SearchProvider({
	children,
	draft,
}: { children: ReactNode; draft: SearchDraft | null }) {
	return (
		<SearchContext.Provider value={useSearchControls(draft)}>{children}</SearchContext.Provider>
	);
}

export function useSearchContext(): SearchContextValue {
	const ctx = useContext(SearchContext);
	if (!ctx) throw new Error('useSearchContext must be used within SearchProvider');
	return ctx;
}
