import { cardImageUrl, cardWords, manaCost, smallCardImageUrl } from '../lib/cards';
import type { Card, CardResult } from '../types/generated';
import type { ResultCardItem } from '../types/results';
import TextCard from './TextCard';

interface CardPictureProps {
	card: Card | CardResult | ResultCardItem;
	face?: number;
	/** Loads a smaller picture, for cards drawn as thumbnails. */
	isSmall?: boolean;
}

/** The picture of a card, or a drawing of it when there is none. */
export default function CardPicture({ card, face = 0, isSmall = false }: CardPictureProps) {
	const imageUrl = isSmall ? smallCardImageUrl(card) : cardImageUrl(card, face);
	const { type, text } = cardWords(card, face);
	if (imageUrl) {
		return (
			<img
				alt={card.card_faces?.[face]?.name ?? card.name}
				className="card-picture"
				loading="lazy"
				src={imageUrl}
			/>
		);
	}
	return (
		<TextCard
			cost={manaCost(card)}
			name={card.name}
			stats={card.power != null ? `${card.power}/${card.toughness}` : card.loyalty}
			text={text}
			type={type}
		/>
	);
}
