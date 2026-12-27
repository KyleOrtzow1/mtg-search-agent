import { type FormEvent, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import ExampleSearches from '../components/ExampleSearches';
import FilterBar from '../components/FilterBar';
import TextCard from '../components/TextCard';
import { cx } from '../lib/cx';
import { countOf } from '../lib/format';
import { useSearchContext } from '../search/SearchProvider';
import { SEARCH_MAX_LENGTH } from '../search/constants';
import {
	DEMO_CARDS,
	DEMO_COLUMNS,
	DEMO_SEARCHES,
	type DemoCardId,
	filterDemoCards,
	matchDemoCards,
} from '../search/demoCards';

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

export default function LandingPage() {
	const { query, setQuery, filters, runSearch, isLeavingLanding } = useSearchContext();
	const [exampleIndex, setExampleIndex] = useState(0);
	const example = DEMO_SEARCHES[exampleIndex] ?? DEMO_SEARCHES[0];
	const isTyping = query.trim() !== '';
	const fits = filterDemoCards(isTyping ? matchDemoCards(query) : example.fits, filters);

	let countLine = `None of these ${DEMO_COUNT} fit, but a search covers every card`;
	// The sample cards don't know which formats they are legal in.
	if (filters.format) countLine = 'A search covers every card in the format';
	else if (fits.length > 0) {
		countLine = `${fits.length} of these ${countOf(DEMO_COUNT, 'card')} ${fits.length === 1 ? 'fits' : 'fit'}`;
	}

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
				<FilterBar />
				<p className="landing-count">{countLine}</p>
				<ExampleSearches />
				<footer className="landing-footer">
					<p>
						Spellseek is unofficial fan content. It isn’t made, approved or endorsed by Wizards of
						the Coast, which owns Magic: The Gathering. Card data and pictures come from Scryfall.
					</p>
					<Link to="/privacy">Privacy</Link>
				</footer>
			</div>
		</main>
	);
}
