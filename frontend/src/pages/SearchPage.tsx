import { useEffect } from 'react';
import { useAuth } from '../auth/AuthProvider';
import ExampleSearches from '../components/ExampleSearches';
import LastSearches from '../components/LastSearches';
import LeftOutCards from '../components/LeftOutCards';
import ResultsWorkspace from '../components/ResultsWorkspace';
import SearchLog from '../components/SearchLog';
import { NO_FILTERS, hasFilters, sameFilters } from '../lib/filters';
import { countOf } from '../lib/format';
import { useSearchContext } from '../search/SearchProvider';
import { focusSearchBox } from '../search/focusSearchBox';

/** What the page shows before there is a search. */
function SearchStart() {
	const { user, isRestoringSession } = useAuth();
	const { query, runSearch } = useSearchContext();

	if (isRestoringSession) return <main />;
	if (!user && query.trim()) {
		return (
			<main className="message">
				<h1>Sign in to run this search</h1>
				<p>Your words and filters stay as they are.</p>
				<button className="button" type="button" onClick={() => runSearch(query)}>
					Sign in
				</button>
			</main>
		);
	}
	const welcome = (
		<main className="message">
			<h1>Describe the card you want</h1>
			<p>Type what it should do in the box above. The filters narrow what gets searched.</p>
			<ExampleSearches onChoose={focusSearchBox} />
		</main>
	);
	return user ? <LastSearches fallback={welcome} /> : welcome;
}

export default function SearchPage() {
	const { search, isSearching, setQuery, filters, runSearch, stopSearch } = useSearchContext();
	const { status, submittedQuery, submittedFilters, evalProgress, phase } = search;

	// Coming back to a search shows the words it ran with.
	useEffect(() => {
		if (submittedQuery) setQuery(submittedQuery);
	}, [submittedQuery, setQuery]);

	if (status === 'idle') return <SearchStart />;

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
			? `Read ${readCount} of ${countOf(search.cards.length, 'card')}`
			: 'Reading cards';
	} else if (isSearching) activity = 'Starting';
	else if (readCount > 0) activity = `Read ${countOf(readCount, 'card')}`;

	const fitCount = `${countOf(fitting.length, 'card')} ${fitting.length === 1 ? 'fits' : 'fit'}`;
	let title: string | undefined;
	if (isSearching) title = `${fitCount} so far`;
	else if (status === 'cancelled') title = `You stopped this search. ${fitCount}`;
	else if (fitting.length > 0) title = fitCount;

	function searchAgain() {
		if (submittedQuery) runSearch(submittedQuery);
	}

	return (
		<ResultsWorkspace
			actions={
				isSearching ? (
					<button className="link" disabled={search.stopping} type="button" onClick={stopSearch}>
						{search.stopping ? 'Stopping' : 'Stop here'}
					</button>
				) : (
					status !== 'error' && (
						<button className="link" type="button" onClick={searchAgain}>
							Search again
						</button>
					)
				)
			}
			banner={
				<>
					<h1 className="sr-only">Search results</h1>
					{status === 'error' && (
						<section className="alert" role="alert">
							<div>
								<h2>The search stopped before it finished</h2>
								<p>{search.error}</p>
								{fitting.length > 0 && (
									<p>
										{countOf(fitting.length, 'card')} came through before that. There may be more.
									</p>
								)}
							</div>
							<button className="button" type="button" onClick={searchAgain}>
								Search again
							</button>
						</section>
					)}
				</>
			}
			cards={fitting}
			details={
				<>
					{isSearching && (
						<div aria-hidden="true" className="meter">
							<span style={{ width: `${(readCount / (search.cards.length || 1)) * 100}%` }} />
						</div>
					)}
					<SearchLog
						activity={activity}
						isRunning={isSearching}
						maxRounds={search.maxLoops}
						rounds={search.rounds}
					/>
				</>
			}
			footer={!isSearching && fitting.length > 0 && <LeftOutCards cards={leftOut} />}
			isSearching={isSearching}
			// A new search starts with nothing picked.
			key={search.searchId}
			latestFitId={search.latestFitId}
			title={title}
			typeBreakdown={search.stats?.type_breakdown}
		>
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
