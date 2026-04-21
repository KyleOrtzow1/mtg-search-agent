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
		<div className="grid gap-3 rounded-xl bg-surface-container-low p-4 shadow-ambient">
			{imageUrl && (
				<img
					className="w-full rounded-lg bg-surface-container-high object-contain"
					src={imageUrl}
					alt={displayName}
				/>
			)}
			<div className="grid gap-3">
				<div className="flex items-start justify-between gap-3">
					<p className="text-lg font-semibold text-on-surface">{displayName}</p>
					<span className="rounded-full bg-surface-container-high px-3 py-1 text-sm font-semibold text-secondary">
						score {card.power_score}
					</span>
				</div>
				{isDualFace && (
					<button
						className="w-fit"
						type="button"
						onClick={() => setActiveFace((f) => (f === 0 ? 1 : 0))}
					>
						↺ Flip
					</button>
				)}
				<p className="text-sm leading-6 text-on-surface-variant">{card.reasoning}</p>
			</div>
		</div>
	);
}
