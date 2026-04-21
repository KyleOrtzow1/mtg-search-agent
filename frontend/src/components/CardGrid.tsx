import type { CardResult } from '../types/generated';
import CardTile from './CardTile';

interface CardGridProps {
	cards: CardResult[];
}

export default function CardGrid({ cards }: CardGridProps) {
	const sorted = [...cards].sort((a, b) => b.power_score - a.power_score);
	return (
		<div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
			{sorted.map((card) => (
				<CardTile key={card.id} card={card} />
			))}
		</div>
	);
}
