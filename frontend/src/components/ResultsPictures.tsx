import { cx } from '../lib/cx';
import type { ResultCardItem } from '../types/results';
import CardPicture from './CardPicture';
import { cardButtonId } from './ResultsTable';

interface ResultsPicturesProps {
	cards: ResultCardItem[];
	newestId: string | null;
	selectedId: string | null;
	pickedIds: ReadonlySet<string>;
	onOpen: (id: string) => void;
	onTogglePick: (id: string) => void;
}

/** The cards that fit as pictures. Each opens to a page of its own. */
export default function ResultsPictures({
	cards,
	newestId,
	selectedId,
	pickedIds,
	onOpen,
	onTogglePick,
}: ResultsPicturesProps) {
	return (
		<ul className="pictures">
			{cards.map((card) => (
				<li
					className={cx(card.id === selectedId && 'is-selected', card.id === newestId && 'is-new')}
					key={card.id}
				>
					<button
						aria-label={`Open ${card.name}`}
						className="pictures-card"
						id={cardButtonId(card.id)}
						type="button"
						onClick={() => onOpen(card.id)}
					>
						<CardPicture card={card} />
					</button>
					<div className="pictures-caption">
						<b className="score">{card.power_score ?? 0}</b>
						<span>{card.name}</span>
						<input
							aria-label={`Pick ${card.name}`}
							checked={pickedIds.has(card.id)}
							type="checkbox"
							onChange={() => onTogglePick(card.id)}
						/>
					</div>
				</li>
			))}
		</ul>
	);
}
