import { useState } from 'react';
import { artUrl } from '../lib/cards';
import { countOf } from '../lib/format';
import type { ResultCardItem } from '../types/results';

const STEP = 50;

interface LeftOutCardsProps {
	cards: ResultCardItem[];
	/** All the cards left out, when only some of them are loaded. */
	total?: number;
	onLoadMore?: () => void;
}

/** Cards the search read and turned down, with the reason for each. */
export default function LeftOutCards({
	cards,
	total = cards.length,
	onLoadMore,
}: LeftOutCardsProps) {
	const [isOpen, setIsOpen] = useState(false);
	const [limit, setLimit] = useState(STEP);
	if (total === 0) return null;
	const shown = cards.slice(0, limit);

	function showMore() {
		if (limit + STEP > cards.length && cards.length < total) onLoadMore?.();
		setLimit((current) => current + STEP);
	}

	return (
		<section className="left-out">
			<button
				aria-expanded={isOpen}
				className="link"
				type="button"
				onClick={() => setIsOpen((open) => !open)}
			>
				{isOpen ? 'Hide' : 'Show'} {countOf(total, 'card')} that {total === 1 ? 'was' : 'were'} left
				out
			</button>
			{isOpen && (
				<ul>
					{shown.map((card) => {
						const art = artUrl(card);
						return (
							<li key={card.id}>
								{art ? <img alt="" loading="lazy" src={art} /> : <span className="no-art" />}
								<b>{card.name}</b>
								<span>{card.reasoning}</span>
							</li>
						);
					})}
				</ul>
			)}
			{isOpen && shown.length < total && (
				<button className="link" type="button" onClick={showMore}>
					Show more
				</button>
			)}
		</section>
	);
}
