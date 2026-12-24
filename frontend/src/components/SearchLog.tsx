import { useId, useState } from 'react';
import type { SearchRound } from '../hooks/useSearch';
import { scryfallSearchUrl } from '../lib/cards';
import { countOf } from '../lib/format';

interface SearchLogProps {
	rounds: SearchRound[];
	maxRounds: number;
	isRunning: boolean;
	/** What the search is doing right now, or what it has done. */
	activity: string | null;
}

/** The Scryfall queries behind a search, closed until someone wants them. */
export default function SearchLog({ rounds, maxRounds, isRunning, activity }: SearchLogProps) {
	const [isOpen, setIsOpen] = useState(false);
	const listId = useId();
	if (rounds.length === 0) {
		return activity ? <div className="log">{activity}</div> : null;
	}

	return (
		<section aria-label="Scryfall searches" className="log">
			<div className="log-line">
				{activity && <span>{activity}</span>}
				<button
					aria-controls={listId}
					aria-expanded={isOpen}
					type="button"
					onClick={() => setIsOpen((open) => !open)}
				>
					{isRunning
						? `Scryfall search ${rounds.length} of up to ${maxRounds}`
						: countOf(rounds.length, 'Scryfall search', 'Scryfall searches')}
				</button>
			</div>
			{isOpen && (
				<ol id={listId}>
					{rounds.map((round, index) => (
						<li key={`${index}-${round.query}`}>
							<a href={scryfallSearchUrl(round.query)} rel="noopener noreferrer" target="_blank">
								<code>{round.query}</code>
							</a>
							<span>
								{round.read !== null && round.fits !== null
									? `${round.read} read, ${round.fits} new ${round.fits === 1 ? 'fit' : 'fits'}`
									: isRunning
										? 'Reading now'
										: 'Not finished'}
							</span>
						</li>
					))}
				</ol>
			)}
		</section>
	);
}
