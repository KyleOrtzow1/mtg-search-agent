import { useEffect } from 'react';
import { useAuth } from '../auth/AuthProvider';
import LeftOutCards from '../components/LeftOutCards';
import ResultsWorkspace from '../components/ResultsWorkspace';
import SearchLog from '../components/SearchLog';
import { NO_FILTERS, hasFilters, sameFilters } from '../lib/filters';
import { countOf } from '../lib/format';
import { useSearchContext } from '../search/SearchProvider';
import { SEARCH_BOX_ID } from '../search/constants';

function focusSearchBox() {
	const box = document.getElementById(SEARCH_BOX_ID);
	if (!(box instanceof HTMLInputElement)) return;
	box.focus();
	box.select();
}

export default function SearchPage() {
	const { user, isRestoringSession } = useAuth();
	const { search, isSearching, query, setQuery, filters, updateFilters, runSearch, stopSearch } =
		useSearchContext();
	const { status, submittedQuery, submittedFilters, evalProgress, phase } = search;

	// Coming back to a search shows the words it ran with.
	useEffect(() => {
		if (submittedQuery) setQuery(submittedQuery);
	}, [submittedQuery, setQuery]);

	const fitting = search.cards.filter((card) => card.relevant === true);
	const leftOut = search.cards.filter((card) => card.relevant === false);
	const readCount = fitting.length + leftOut.length;
	const filtersChanged =
		!isSearching && submittedFilters !== null && !sameFilters(submittedFilters, filters);

	let activity: string | null = null;
	if (status === 'connecting') activity = 'Connecting';
	else if (phase === 'generating') activity = 'Working out what to look for';
	else if (phase === 'searching') activity = 'Searching Scryfall';
	else if (phase === 'evaluating') {
		activity = evalProgress
			? `Read ${evalProgress.evaluated} of ${countOf(evalProgress.total, 'card')}`
			: 'Reading cards';
	} else if (isSearching) activity = 'Starting';

	function searchAgain() {
		if (submittedQuery) runSearch(submittedQuery);
	}

	return (
		<ResultsWorkspace
			cards={fitting}
			filters={filters}
			footer={!isSearching && fitting.length > 0 && <LeftOutCards cards={leftOut} />}
			isSettled={!isSearching}
			// A new search starts with nothing picked.
			key={search.searchId}
			typeBreakdown={search.stats?.type_breakdown}
			onFiltersChange={updateFilters}
		>
			<h1 className="sr-only">Search results</h1>
			<SearchLog
				activity={activity}
				isRunning={isSearching}
				maxRounds={search.maxLoops}
				rounds={search.rounds}
			/>

			{status === 'idle' &&
				(!user && !isRestoringSession && query.trim() ? (
					<section className="message">
						<h2>Sign in to run this search</h2>
						<p>Your words and filters stay as they are.</p>
						<button className="button" type="button" onClick={() => runSearch(query)}>
							Sign in
						</button>
					</section>
				) : (
					<section className="message">
						<h2>Describe the card you want</h2>
						<p>Type what it should do in the box above. The filters narrow what gets searched.</p>
					</section>
				))}

			{status === 'error' && (
				<section className="alert" role="alert">
					<div>
						<h2>The search stopped before it finished</h2>
						<p>{search.error}</p>
						{fitting.length > 0 && (
							<p>{countOf(fitting.length, 'card')} came through before that. There may be more.</p>
						)}
					</div>
					<button className="button" type="button" onClick={searchAgain}>
						Search again
					</button>
				</section>
			)}

			{isSearching && (
				<div className="results-count">
					<b aria-live="polite">
						{countOf(fitting.length, 'card')} {fitting.length === 1 ? 'fits' : 'fit'} so far
					</b>
					<button className="link" disabled={search.stopping} type="button" onClick={stopSearch}>
						{search.stopping ? 'Stopping' : 'Stop here'}
					</button>
				</div>
			)}

			{(status === 'cancelled' || (status === 'complete' && fitting.length > 0)) && (
				<div className="results-count">
					<b aria-live="polite">
						{status === 'cancelled' && 'You stopped this search. '}
						{countOf(fitting.length, 'card')} {fitting.length === 1 ? 'fits' : 'fit'}
					</b>
					<button className="link" type="button" onClick={searchAgain}>
						Search again
					</button>
				</div>
			)}

			{filtersChanged && (
				<div className="notice">
					<p>These cards were found with your earlier filters.</p>
					<button className="link" type="button" onClick={searchAgain}>
						Search with the new ones
					</button>
				</div>
			)}

			{status === 'complete' && fitting.length === 0 && (
				<section className="message">
					<h2>No cards fit</h2>
					<p>
						The search read {countOf(readCount, 'card')} and none of them does what you asked.
						{submittedFilters && hasFilters(submittedFilters)
							? ' The filters may be too tight.'
							: ' Different words may work better.'}
					</p>
					<div className="message-actions">
						{submittedFilters && hasFilters(submittedFilters) && submittedQuery && (
							<button
								className="button"
								type="button"
								onClick={() => runSearch(submittedQuery, NO_FILTERS)}
							>
								Search without filters
							</button>
						)}
						<button className="button-outline" type="button" onClick={focusSearchBox}>
							Change the wording
						</button>
					</div>
					<LeftOutCards cards={leftOut} />
				</section>
			)}
		</ResultsWorkspace>
	);
}
