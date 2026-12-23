import { type FormEvent, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { apiClient } from '../api/client';
import { useAuth } from '../auth/AuthProvider';
import TextCard from '../components/TextCard';
import { cx } from '../lib/cx';
import { countOf, formatDay } from '../lib/format';
import { useSearchContext } from '../search/SearchProvider';
import { SEARCH_MAX_LENGTH } from '../search/constants';
import {
	DEMO_CARDS,
	DEMO_COLUMNS,
	DEMO_SEARCHES,
	type DemoCardId,
	matchDemoCards,
} from '../search/demoCards';
import type { SearchSessionSummary } from '../types/generated';
import type { PaginatedResponse } from '../types/utils';

const EXAMPLE_MS = 3800;
const DEMO_COUNT = Object.keys(DEMO_CARDS).length;

function CardWall({ fits }: { fits: DemoCardId[] }) {
	return (
		<div aria-hidden="true" className="wall">
			<div className="wall-cards">
				{DEMO_COLUMNS.map((column) => (
					<div className="wall-column" key={column[0]}>
						{column.map((id) => (
							<div className={cx('wall-card', fits.includes(id) && 'is-lit')} key={id}>
								<TextCard {...DEMO_CARDS[id]} />
							</div>
						))}
					</div>
				))}
			</div>
		</div>
	);
}

function RecentSearches() {
	const [recent, setRecent] = useState<SearchSessionSummary[]>([]);

	useEffect(() => {
		let isCancelled = false;
		apiClient
			.get<PaginatedResponse<SearchSessionSummary>>('/api/search/history?limit=3&offset=0')
			.then((page) => {
				if (!isCancelled) setRecent(page.items);
			})
			.catch(() => {
				// A shortcut to History, which shows its own error.
			});
		return () => {
			isCancelled = true;
		};
	}, []);

	if (recent.length === 0) return null;
	return (
		<section className="landing-list">
			<h2>Your recent searches</h2>
			<ul>
				{recent.map((session) => (
					<li key={session.id}>
						<Link to={`/history/${session.id}`}>
							{session.query_text}
							<span>{formatDay(session.created_at)}</span>
						</Link>
					</li>
				))}
			</ul>
		</section>
	);
}

export default function LandingPage() {
	const { user, isRestoringSession } = useAuth();
	const { query, setQuery, runSearch, isLeavingLanding } = useSearchContext();
	const [exampleIndex, setExampleIndex] = useState(0);
	const example = DEMO_SEARCHES[exampleIndex] ?? DEMO_SEARCHES[0];
	const isTyping = query.trim() !== '';
	const fits = isTyping ? matchDemoCards(query) : example.fits;

	useEffect(() => {
		if (isTyping || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
		const timer = setInterval(
			() => setExampleIndex((index) => (index + 1) % DEMO_SEARCHES.length),
			EXAMPLE_MS
		);
		return () => clearInterval(timer);
	}, [isTyping]);

	function handleSubmit(event: FormEvent) {
		event.preventDefault();
		// With nothing typed, search for the example the box is showing.
		runSearch(isTyping ? query : example.text);
	}

	return (
		<main className={cx('landing', isLeavingLanding && 'is-leaving')}>
			<CardWall fits={fits} />
			<div className="landing-text">
				<h1>Find cards by what they do</h1>
				<form className="landing-search" onSubmit={handleSubmit}>
					<label className="sr-only" htmlFor="landing-query">
						Describe the card
					</label>
					<input
						autoComplete="off"
						id="landing-query"
						maxLength={SEARCH_MAX_LENGTH}
						placeholder={example.text}
						type="text"
						value={query}
						onChange={(event) => setQuery(event.target.value)}
					/>
					<button type="submit">Search</button>
				</form>
				<p className="landing-count">
					{fits.length > 0
						? `${fits.length} of these ${countOf(DEMO_COUNT, 'card')} ${fits.length === 1 ? 'fits' : 'fit'}`
						: `None of these ${DEMO_COUNT} fit, but a search covers every card`}
				</p>
				{user ? (
					<RecentSearches />
				) : (
					!isRestoringSession && (
						<section className="landing-list">
							<h2>Try one</h2>
							<ul>
								{DEMO_SEARCHES.slice(0, 4).map(({ text }) => (
									<li key={text}>
										<button type="button" onClick={() => setQuery(text)}>
											{text}
										</button>
									</li>
								))}
							</ul>
						</section>
					)
				)}
			</div>
		</main>
	);
}
