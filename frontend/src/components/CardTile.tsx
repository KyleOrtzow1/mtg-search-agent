import type { CardResult } from '../types/generated';

interface CardTileProps {
	card: CardResult;
}

export default function CardTile({ card }: CardTileProps) {
	return (
		<div>
			{card.image_uris?.normal ? (
				<img src={card.image_uris.normal} alt={card.name} width={200} />
			) : (
				<p>{card.name}</p>
			)}
			<p>{card.name}</p>
			<span>score: {card.power_score}</span>
			<p>{card.reasoning}</p>
		</div>
	);
}
