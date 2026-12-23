import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { apiClient } from '../api/client';
import CardHand from '../components/CardHand';
import { MANA_ICONS } from '../components/ManaText';
import { describeFilters } from '../lib/filters';
import { countOf, formatDay, formatTime } from '../lib/format';
import { useSearchContext } from '../search/SearchProvider';
import type { SearchSessionSummary } from '../types/generated';
import type { PaginatedResponse } from '../types/utils';

const PAGE_SIZE = 20;

function HistoryRow({ session }: { session: SearchSessionSummary }) {
	const { reviseSearch } = useSearchContext();
	const { filters, top_card_previews: topCards } = session;
	const chosen = describeFilters(filters);
	const link = `/history/${session.id}`;
	const words = chosen && (
		<span className="history-filters">
			{(filters.colors ?? []).map((color) => (
				<img alt="" key={color} src={MANA_ICONS[color]} />
			))}
			{chosen}
		</span>
	);
	const facts = (
		<span className="history-facts">
			<span>{countOf(session.total_cards_evaluated, 'card')} read</span>
			<span>{formatTime(session.created_at)}</span>
		</span>
	);

	if (topCards.length > 0) {
		return (
			<li>
				<Link className="history-row" to={link}>
					<CardHand cards={topCards} isSmall />
					<span className="history-words">
						<b>{session.query_text}</b>
						{words}
					</span>
					{facts}
				</Link>
			</li>
		);
	}
	return (
		<li className="history-row">
			<span className="history-nothing">Nothing fit</span>
			<span className="history-words">
				<Link to={link}>
					<b>{session.query_text}</b>
				</Link>
				{words}
				<button className="link" type="button" onClick={() => reviseSearch(session)}>
					Change this search
				</button>
			</span>
			{facts}
		</li>
	);
}

/** Puts searches from the same day together. They arrive newest first. */
function groupByDay(sessions: SearchSessionSummary[]) {
	const days: Array<{ day: string; sessions: SearchSessionSummary[] }> = [];
	for (const session of sessions) {
		const day = formatDay(session.created_at);
		const last = days.at(-1);
		if (last?.day === day) last.sessions.push(session);
		else days.push({ day, sessions: [session] });
	}
	return days;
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
					{groupByDay(sessions).map(({ day, sessions: daySessions }) => (
						<section className="history-day" key={day}>
							<h2>{day}</h2>
							<ul>
								{daySessions.map((session) => (
									<HistoryRow key={session.id} session={session} />
								))}
							</ul>
						</section>
					))}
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
