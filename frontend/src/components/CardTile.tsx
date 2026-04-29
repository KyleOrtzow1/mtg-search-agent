import { useState } from 'react';
import type { KeyboardEvent, MouseEvent } from 'react';
import type { ResultCardItem } from '../types/results';
import { cx } from './ui/cx';

interface CardTileProps {
	card: ResultCardItem;
	isRejecting?: boolean;
	onOpenDetails?: (card: ResultCardItem) => void;
}

export default function CardTile({ card, isRejecting = false, onOpenDetails }: CardTileProps) {
	const [activeFace, setActiveFace] = useState(0);
	const faces = card.card_faces ?? [];
	const hasMultipleFaces = faces.length > 1;
	const safeFaceIndex = hasMultipleFaces ? Math.min(activeFace, faces.length - 1) : 0;
	const activeFaceData = hasMultipleFaces ? faces[safeFaceIndex] : undefined;
	const canOpenDetails = Boolean(onOpenDetails);

	const imageUrl =
		activeFaceData?.image_uris?.small ??
		activeFaceData?.image_uris?.normal ??
		card.image_uris?.small ??
		card.image_uris?.normal;
	const displayName = activeFaceData?.name ?? card.name;
	const scoreLabel = card.power_score?.toFixed(1).replace(/\.0$/, '') ?? null;
	const isPending = card.evaluationState === 'pending';

	function handleOpenDetails() {
		onOpenDetails?.(card);
	}

	function handleKeyDown(event: KeyboardEvent<HTMLElement>) {
		if (event.target !== event.currentTarget) return;
		if (event.key !== 'Enter' && event.key !== ' ') return;

		event.preventDefault();
		handleOpenDetails();
	}

	function handleFaceClick(event: MouseEvent<HTMLButtonElement>, index: number) {
		event.stopPropagation();
		setActiveFace(index);
	}

	return (
		<article
			aria-label={canOpenDetails ? `Open details for ${displayName}` : undefined}
			className={cx(
				'group relative overflow-hidden rounded-xl border border-outline-variant/15 bg-surface-container-low shadow-ambient transition-all duration-300',
				canOpenDetails &&
					'cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-secondary',
				!isPending && 'hover:border-primary/35 hover:shadow-[0_0_16px_rgb(208_149_255_/_0.12)]',
				isRejecting && 'border-error/50 bg-error/5 opacity-55 saturate-50'
			)}
			tabIndex={canOpenDetails ? 0 : undefined}
			role={canOpenDetails ? 'button' : undefined}
			onClick={canOpenDetails ? handleOpenDetails : undefined}
			onKeyDown={canOpenDetails ? handleKeyDown : undefined}
		>
			<h3 className="sr-only">{displayName}</h3>

			{scoreLabel && (
				<div className="absolute right-2 top-2 z-20">
					<div
						className={cx(
							'flex items-center gap-1.5 rounded-md border bg-surface-container-lowest/90 px-2 py-0.5 text-[10px] font-bold uppercase tracking-[0.14em] shadow-lg backdrop-blur-md',
							card.relevant === false
								? 'border-error/35 text-error'
								: 'border-primary/25 text-primary'
						)}
					>
						<span>Score</span>
						<span className="font-display text-xs tracking-normal text-on-surface">
							{scoreLabel}
						</span>
					</div>
				</div>
			)}

			<div className="relative aspect-[5/7] overflow-hidden bg-surface-container-high">
				{imageUrl ? (
					<img
						className={cx(
							'h-full w-full object-cover transition duration-300',
							isPending ? 'scale-[1.02] blur-[3px] opacity-35' : 'group-hover:scale-[1.015]'
						)}
						src={imageUrl}
						alt={displayName}
					/>
				) : (
					<div
						className={cx(
							'grid h-full place-items-center bg-gradient-to-br from-primary/12 via-surface-container-high to-secondary/10 px-4 text-center',
							isPending && 'opacity-55'
						)}
					>
						<div className="grid gap-1.5">
							<p className="font-display text-sm font-semibold text-on-surface">{displayName}</p>
							<p className="text-[10px] uppercase tracking-[0.14em] text-on-surface-variant">
								Art unavailable
							</p>
						</div>
					</div>
				)}

				{hasMultipleFaces && (
					<div className="absolute bottom-2 left-2 z-20 flex max-w-[calc(100%-1rem)] flex-wrap gap-1.5">
						{faces.map((face, index) => (
							<button
								key={`${card.id}-face-${face.name}`}
								className={cx(
									'rounded-full border px-2 py-0.5 text-[10px] font-semibold transition',
									index === safeFaceIndex
										? 'border-primary/35 bg-primary/15 text-on-surface'
										: 'border-outline-variant/30 bg-surface-container-lowest/75 text-on-surface-variant hover:text-on-surface'
								)}
								type="button"
								onClick={(event) => handleFaceClick(event, index)}
							>
								{face.name}
							</button>
						))}
					</div>
				)}

				{isPending && (
					<div className="absolute inset-0 z-10 flex flex-col items-center justify-center gap-2 bg-surface-container-low/45 backdrop-blur-[2px]">
						<div className="h-6 w-6 animate-spin rounded-full border-2 border-primary/20 border-t-primary" />
						<p className="font-display text-[10px] font-bold uppercase tracking-[0.2em] text-on-surface/75">
							Evaluating
						</p>
					</div>
				)}
			</div>
		</article>
	);
}
