import { useState } from 'react';
import { cardImageUrl, hasTwoSides, manaCost, scryfallCardUrl } from '../lib/cards';
import type { ResultCardItem } from '../types/results';
import TextCard from './TextCard';

/** The picture of a card, a button for its other side, and a link to Scryfall. */
export default function CardPreview({
	card,
	showReason = false,
}: { card: ResultCardItem; showReason?: boolean }) {
	const [face, setFace] = useState(0);
	const imageUrl = cardImageUrl(card, face);
	const shownFace = card.card_faces?.[face];
	const text = shownFace?.oracle_text || card.oracle_text || '';

	return (
		<div className="preview">
			{imageUrl ? (
				<>
					<img
						alt={shownFace?.name ?? card.name}
						className="preview-image"
						loading="lazy"
						src={imageUrl}
					/>
					<p className="sr-only">
						{card.type_line}. {text}
					</p>
				</>
			) : (
				<TextCard
					cost={manaCost(card)}
					name={card.name}
					stats={card.power != null ? `${card.power}/${card.toughness}` : card.loyalty}
					text={text}
					type={card.type_line}
				/>
			)}
			{showReason && card.reasoning && <p>{card.reasoning}</p>}
			{hasTwoSides(card) && (
				<button
					className="button-outline"
					type="button"
					onClick={() => setFace((current) => (current === 0 ? 1 : 0))}
				>
					Turn card over
				</button>
			)}
			<a
				className="button-outline"
				href={scryfallCardUrl(card.name)}
				rel="noopener noreferrer"
				target="_blank"
			>
				Open on Scryfall
			</a>
		</div>
	);
}
