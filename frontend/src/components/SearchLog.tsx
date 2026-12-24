import { useId, useState } from 'react';
import type { SearchRound } from '../hooks/useSearch';
import { countOf } from '../lib/format';

interface SearchLogProps {
	rounds: SearchRound[];
	maxRounds: number;
	isRunning: boolean;
	/** What the search is doing right now, or what it has done. */
	activity: string | null;
}

/** Where a search looked, closed until someone wants to know. */
export default function SearchLog({ rounds, maxRounds, isRunning, activity }: SearchLogProps) {
	const [isOpen, setIsOpen] = useState(false);
	const listId = useId();
	if (rounds.length === 0) {
		return activity ? <div className="log">{activity}</div> : null;
	}

	return (
		<section aria-label="Search rounds" className="log">
			<div className="log-line">
				{activity && <span>{activity}</span>}
				<button
					aria-controls={listId}
					aria-expanded={isOpen}
					type="button"
					onClick={() => setIsOpen((open) => !open)}
				>
					{isRunning
						? `Round ${rounds.length} of up to ${maxRounds}`
						: countOf(rounds.length, 'round', 'rounds')}
				</button>
			</div>
			{isOpen && (
				<ol id={listId}>
					{rounds.map((round, index) => (
						<li key={`${index}-${round.query}`}>
							<span>{round.query}</span>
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
