import { type ReactNode, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { apiClient } from '../api/client';
import { artUrl } from '../lib/cards';
import { countOf, formatDay } from '../lib/format';
import { useSearchContext } from '../search/SearchProvider';
import type { SearchSessionSummary } from '../types/generated';
import type { PaginatedResponse } from '../types/utils';
import CardHand from './CardHand';

function describeSession(session: SearchSessionSummary): string {
	return `${countOf(session.total_cards_evaluated, 'card')} read, ${formatDay(session.created_at)}`;
}

function EarlierSearch({ session }: { session: SearchSessionSummary }) {
	const art = session.top_card_previews
		.map((card) => ({ id: card.id, url: artUrl(card) }))
		.filter((picture) => picture.url !== null)
		.slice(0, 3);
	return (
		<li>
			<Link to={`/history/${session.id}`}>
				<span className="earlier-art">
					{art.map(({ id, url }) => (
						<img alt="" key={id} loading="lazy" src={url ?? undefined} />
					))}
					{session.top_card_previews.length === 0 && 'Nothing fit'}
				</span>
				<b>{session.query_text}</b>
				<span className="muted">{describeSession(session)}</span>
			</Link>
		</li>
	);
}

/** The latest search with its cards, and the ones before it. */
export default function LastSearches({ fallback }: { fallback: ReactNode }) {
	const { reviseSearch } = useSearchContext();
	const [sessions, setSessions] = useState<SearchSessionSummary[] | null>(null);

	useEffect(() => {
		let isCancelled = false;
		apiClient
			.get<PaginatedResponse<SearchSessionSummary>>('/api/search/history?limit=4&offset=0')
			.then((page) => {
				if (!isCancelled) setSessions(page.items);
			})
			.catch(() => {
				// A shortcut to History, which shows its own error.
				if (!isCancelled) setSessions([]);
			});
		return () => {
			isCancelled = true;
		};
	}, []);

	if (!sessions) return <main />;
	const [last, ...earlier] = sessions;
	if (!last) return fallback;
	const hasCards = last.top_card_previews.length > 0;

	return (
		<main className="start">
			<section className="last-search">
				<div>
					<p className="muted">Your last search</p>
					<h1>{last.query_text}</h1>
					<p className="muted">
						{!hasCards && 'Nothing fit. '}
						{describeSession(last)}
					</p>
					{hasCards ? (
						<Link className="button" to={`/history/${last.id}`}>
							Open these cards
						</Link>
					) : (
						<button className="button" type="button" onClick={() => reviseSearch(last)}>
							Change this search
						</button>
					)}
				</div>
				{hasCards && <CardHand cards={last.top_card_previews} />}
			</section>
			{earlier.length > 0 && (
				<section className="earlier">
					<div className="earlier-head">
						<h2>Earlier searches</h2>
						<Link to="/history">See all in History</Link>
					</div>
					<ul>
						{earlier.map((session) => (
							<EarlierSearch key={session.id} session={session} />
						))}
					</ul>
				</section>
			)}
		</main>
	);
}
