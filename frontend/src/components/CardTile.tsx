import { useState } from 'react';
import type { CardResult } from '../types/generated';

interface CardTileProps {
	card: CardResult;
}

export default function CardTile({ card }: CardTileProps) {
	const [activeFace, setActiveFace] = useState(0);

	const isDualFace = !card.image_uris && (card.card_faces?.length ?? 0) >= 2;
	const activeFaceData = isDualFace ? (card.card_faces ?? [])[activeFace] : undefined;

	const imageUrl = activeFaceData ? activeFaceData.image_uris?.normal : card.image_uris?.normal;
	const displayName = activeFaceData ? activeFaceData.name : card.name;

	return (
		<div>
			{imageUrl ? <img src={imageUrl} alt={displayName} width={200} /> : <p>{displayName}</p>}
			<p>{card.name}</p>
			{isDualFace && (
				<button type="button" onClick={() => setActiveFace((f) => (f === 0 ? 1 : 0))}>
					↺ Flip
				</button>
			)}
			<span>score: {card.power_score}</span>
			<p>{card.reasoning}</p>
		</div>
	);
}
