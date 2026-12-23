import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { apiClient } from '../api/client';
import { artUrl } from '../lib/cards';
import { countOf, formatDayAndTime } from '../lib/format';
import type { SearchSessionSummary } from '../types/generated';
import type { PaginatedResponse } from '../types/utils';

const PAGE_SIZE = 20;

function HistoryRow({ session }: { session: SearchSessionSummary }) {
	const art = session.top_card_previews
		.map((card) => ({ id: card.id, url: artUrl(card) }))
		.filter((picture) => picture.url !== null)
		.slice(0, 3);

	return (
		<li>
			<Link className="history-row" to={`/history/${session.id}`}>
				<span className="history-art">
					{art.map(({ id, url }) => (
						<img alt="" key={id} loading="lazy" src={url ?? undefined} />
					))}
				</span>
				<b>{session.query_text}</b>
				<span className="history-read">{countOf(session.total_cards_evaluated, 'card')} read</span>
				<span>{session.top_card_previews.length > 0 ? 'Finished' : 'Nothing fit'}</span>
				<span>{formatDayAndTime(session.created_at)}</span>
			</Link>
		</li>
	);
}

export default function HistoryPage() {
	const [sessions, setSessions] = useState<SearchSessionSummary[]>([]);
	const [total, setTotal] = useState(0);
	const [offset, setOffset] = useState(0);
	const [attempt, setAttempt] = useState(0);
	const [isLoading, setIsLoading] = useState(true);
	const [hasFailed, setHasFailed] = useState(false);

	// biome-ignore lint/correctness/useExhaustiveDependencies: a new attempt repeats the same request
	useEffect(() => {
		let isCancelled = false;
		setIsLoading(true);
		setHasFailed(false);
		apiClient
			.get<PaginatedResponse<SearchSessionSummary>>(
				`/api/search/history?limit=${PAGE_SIZE}&offset=${offset}`
			)
			.then((page) => {
				if (isCancelled) return;
				setSessions((prev) => (offset === 0 ? page.items : [...prev, ...page.items]));
				setTotal(page.total);
			})
			.catch(() => {
				if (!isCancelled) setHasFailed(true);
			})
			.finally(() => {
				if (!isCancelled) setIsLoading(false);
			});
		return () => {
			isCancelled = true;
		};
	}, [offset, attempt]);

	return (
		<main className="page">
			<h1>Your searches</h1>
			{sessions.length > 0 && (
				<>
					<ul className="history">
						{sessions.map((s) => (
							<HistoryRow key={s.id} session={s} />
						))}
					</ul>
					<p className="muted">Opening a search shows its saved cards. It does not run again.</p>
				</>
			)}
			{hasFailed && (
				<section className="alert" role="alert">
					<div>
						<h2>Your searches did not load</h2>
					</div>
					<button className="button" type="button" onClick={() => setAttempt((n) => n + 1)}>
						Try again
					</button>
				</section>
			)}
			{isLoading && <p className="muted">Loading</p>}
			{!isLoading && !hasFailed && sessions.length === 0 && (
				<>
					<p className="muted">Searches you finish are kept here.</p>
					<Link className="button" to="/search">
						Start a search
					</Link>
				</>
			)}
			{!isLoading && !hasFailed && sessions.length < total && (
				<button className="button-outline" type="button" onClick={() => setOffset(sessions.length)}>
					Show older searches
				</button>
			)}
		</main>
	);
}
