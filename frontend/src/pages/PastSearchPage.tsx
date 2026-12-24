import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ApiError, apiClient } from '../api/client';
import LeftOutCards from '../components/LeftOutCards';
import ResultsWorkspace from '../components/ResultsWorkspace';
import { fromSavedResult } from '../lib/cards';
import { describeFilters } from '../lib/filters';
import { countOf, formatDayAndTime } from '../lib/format';
import { useSearchContext } from '../search/SearchProvider';
import type { EvalStats, SearchResultItem, SearchSessionSummary } from '../types/generated';
import type { ResultCardItem } from '../types/results';
import type { PaginatedResponse } from '../types/utils';

const FITTING_PAGE_SIZE = 200;
const LEFT_OUT_PAGE_SIZE = 50;

function getCards(sessionId: string, relevant: boolean, limit: number, offset: number) {
	return apiClient.get<PaginatedResponse<SearchResultItem>>(
		`/api/search/${sessionId}/cards?sort=power_score&order=desc&relevant=${relevant}&limit=${limit}&offset=${offset}`
	);
}

/** Every fitting card, so the table can sort all of them. */
async function getFittingCards(sessionId: string): Promise<ResultCardItem[]> {
	const items: SearchResultItem[] = [];
	let total = 0;
	do {
		const page = await getCards(sessionId, true, FITTING_PAGE_SIZE, items.length);
		if (page.items.length === 0) break;
		items.push(...page.items);
		total = page.total;
	} while (items.length < total);
	return items.map(fromSavedResult);
}

interface PastSearch {
	session: SearchSessionSummary;
	cards: ResultCardItem[];
}

function PastSearchView({ sessionId }: { sessionId: string }) {
	const { showFilters, setQuery, runSearch } = useSearchContext();
	const [past, setPast] = useState<PastSearch | null>(null);
	const [stats, setStats] = useState<EvalStats | null>(null);
	const [leftOut, setLeftOut] = useState<ResultCardItem[]>([]);
	const [leftOutTotal, setLeftOutTotal] = useState(0);
	const [attempt, setAttempt] = useState(0);
	const [error, setError] = useState<string | null>(null);

	const loadLeftOut = useCallback(
		async (offset: number) => {
			try {
				const page = await getCards(sessionId, false, LEFT_OUT_PAGE_SIZE, offset);
				setLeftOut((prev) => [
					...prev.slice(0, offset),
					...page.items.map((item, index) => fromSavedResult(item, offset + index)),
				]);
				setLeftOutTotal(page.total);
			} catch {
				// The cards that fit are what matters; the rest can be missing.
			}
		},
		[sessionId]
	);

	// biome-ignore lint/correctness/useExhaustiveDependencies: a new attempt repeats the same requests
	useEffect(() => {
		let isCancelled = false;
		setError(null);
		Promise.all([
			apiClient.get<SearchSessionSummary>(`/api/search/${sessionId}`),
			getFittingCards(sessionId),
		])
			.then(([session, cards]) => {
				if (isCancelled) return;
				setPast({ session, cards });
				setQuery(session.query_text);
				showFilters(session.filters);
			})
			.catch((err) => {
				if (isCancelled) return;
				const isMissing = err instanceof ApiError && (err.status === 404 || err.status === 422);
				setError(isMissing ? 'This search does not exist.' : 'This search did not load.');
			});
		apiClient
			.get<EvalStats>(`/api/search/${sessionId}/stats`)
			.then((loaded) => {
				if (!isCancelled) setStats(loaded);
			})
			.catch(() => {
				// The count of card types is an extra.
			});
		void loadLeftOut(0);
		return () => {
			isCancelled = true;
		};
	}, [sessionId, attempt, loadLeftOut, setQuery, showFilters]);

	const session = past?.session;
	const cards = past?.cards ?? [];
	const ranWith = session && describeFilters(session.filters);

	return (
		<ResultsWorkspace
			actions={
				session && (
					<button className="link" type="button" onClick={() => runSearch(session.query_text)}>
						Search again
					</button>
				)
			}
			banner={
				<>
					<h1 className="sr-only">
						{session ? `Saved search: ${session.query_text}` : 'Saved search'}
					</h1>
					<div className="saved-bar">
						<Link className="link" to="/history">
							<span aria-hidden="true">←</span> All searches
						</Link>
						{session && <span>Saved results. {formatDayAndTime(session.created_at)}</span>}
					</div>
				</>
			}
			cards={cards}
			details={
				session ? (
					<p className="log">
						Read {countOf(session.total_cards_evaluated, 'card')}. This search ran with{' '}
						{ranWith ? `these filters: ${ranWith}` : 'no filters'}.
					</p>
				) : (
					!error && <p className="log">Loading</p>
				)
			}
			footer={
				past && (
					<LeftOutCards
						cards={leftOut}
						total={leftOutTotal}
						onLoadMore={() => void loadLeftOut(leftOut.length)}
					/>
				)
			}
			title={session && `${countOf(cards.length, 'card')} ${cards.length === 1 ? 'fits' : 'fit'}`}
			typeBreakdown={stats?.type_breakdown}
		>
			{error && (
				<section className="alert" role="alert">
					<div>
						<h2>{error}</h2>
					</div>
					<button className="button" type="button" onClick={() => setAttempt((n) => n + 1)}>
						Try again
					</button>
				</section>
			)}
		</ResultsWorkspace>
	);
}

export default function PastSearchPage() {
	const { sessionId = '' } = useParams();
	return <PastSearchView key={sessionId} sessionId={sessionId} />;
}
