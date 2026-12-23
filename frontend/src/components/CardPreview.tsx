import { useState } from 'react';
import { cardWords, hasTwoSides } from '../lib/cards';
import type { ResultCardItem } from '../types/results';
import CardPicture from './CardPicture';

interface CardPreviewProps {
	card: ResultCardItem;
	onOpen: () => void;
}

/** The chosen card beside the list. It opens to a page of its own. */
export default function CardPreview({ card, onOpen }: CardPreviewProps) {
	const [face, setFace] = useState(0);
	const { type, text } = cardWords(card, face);

	return (
		<div className="preview">
			<button
				aria-label={`Enlarge ${card.name}`}
				className="preview-picture"
				type="button"
				onClick={onOpen}
			>
				<CardPicture card={card} face={face} />
			</button>
			<p className="sr-only">
				{type}. {text}
			</p>
			{card.reasoning && <p>{card.reasoning}</p>}
			{hasTwoSides(card) && (
				<button
					className="button-outline"
					type="button"
					onClick={() => setFace((current) => (current === 0 ? 1 : 0))}
				>
					Turn card over
				</button>
			)}
			<button className="button-outline" type="button" onClick={onOpen}>
				Open card
			</button>
		</div>
	);
}
