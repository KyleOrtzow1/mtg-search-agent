import { useMemo, useState } from 'react';
import type { ResultCardItem } from '../types/results';
import { cx } from './ui/cx';

interface CardTileProps {
	card: ResultCardItem;
	isRejecting?: boolean;
}

const TYPE_PRIORITY = [
	'Creature',
	'Instant',
	'Sorcery',
	'Enchantment',
	'Artifact',
	'Planeswalker',
	'Land',
] as const;

const COLOR_LABELS: Record<string, string> = {
	W: 'White',
	U: 'Blue',
	B: 'Black',
	R: 'Red',
	G: 'Green',
	C: 'Colorless',
};

function getPrimaryType(typeLine: string): string {
	const mainType = TYPE_PRIORITY.find((type) => typeLine.includes(type));
	return mainType ?? typeLine.split(' — ')[0] ?? typeLine;
}

function getColorLabel(card: ResultCardItem): string {
	const colors = card.color_identity.length > 0 ? card.color_identity : card.colors;
	if (colors.length === 0) return 'Colorless';
	if (colors.length === 1) {
		const [firstColor] = colors;
		if (!firstColor) return 'Colorless';
		return COLOR_LABELS[firstColor] ?? firstColor;
	}
	if (colors.length === 2) {
		return colors.map((color) => COLOR_LABELS[color] ?? color).join(' / ');
	}
	return 'Multicolor';
}

export default function CardTile({ card, isRejecting = false }: CardTileProps) {
	const [activeFace, setActiveFace] = useState(0);
	const faces = card.card_faces ?? [];
	const hasMultipleFaces = faces.length > 1;
	const safeFaceIndex = hasMultipleFaces ? Math.min(activeFace, faces.length - 1) : 0;
	const activeFaceData = hasMultipleFaces ? faces[safeFaceIndex] : undefined;

	const imageUrl = activeFaceData?.image_uris?.normal ?? card.image_uris?.normal;
	const displayName = activeFaceData?.name ?? card.name;
	const manaCost = activeFaceData?.mana_cost || card.mana_cost;
	const typeLine = activeFaceData?.type_line || card.type_line;
	const oracleText = activeFaceData?.oracle_text || card.oracle_text;
	const scoreLabel = card.power_score?.toFixed(1).replace(/\.0$/, '') ?? null;
	const reasonText = card.reasoning ?? 'Awaiting score and relevance from the evaluator.';
	const primaryType = useMemo(() => getPrimaryType(typeLine), [typeLine]);
	const colorLabel = useMemo(() => getColorLabel(card), [card]);
	const isPending = card.evaluationState === 'pending';

	return (
		<article
			className={cx(
				'group relative overflow-hidden rounded-2xl border border-outline-variant/15 bg-surface-container-low shadow-ambient transition-all duration-300',
				!isPending && 'hover:border-primary/35 hover:shadow-[0_0_24px_rgb(208_149_255_/_0.12)]',
				isRejecting && 'border-error/50 bg-error/5 opacity-55 saturate-50'
			)}
		>
			{scoreLabel && (
				<div className="absolute right-3 top-3 z-20">
					<div
						className={cx(
							'flex items-center gap-2 rounded-lg border bg-surface-container-lowest/90 px-2.5 py-1 text-[11px] font-bold uppercase tracking-[0.14em] shadow-lg backdrop-blur-md',
							card.relevant === false
								? 'border-error/35 text-error'
								: 'border-primary/25 text-primary'
						)}
					>
						<span>Score</span>
						<span className="font-display text-sm tracking-normal text-on-surface">
							{scoreLabel}
						</span>
					</div>
				</div>
			)}

			<div className="relative aspect-[3/4] overflow-hidden bg-surface-container-high">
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
							'grid h-full place-items-center bg-gradient-to-br from-primary/12 via-surface-container-high to-secondary/10 px-6 text-center',
							isPending && 'opacity-55'
						)}
					>
						<div className="grid gap-2">
							<p className="font-display text-lg font-semibold text-on-surface">{displayName}</p>
							<p className="text-xs uppercase tracking-[0.14em] text-on-surface-variant">
								Card art unavailable
							</p>
						</div>
					</div>
				)}

				<div className="absolute inset-x-0 bottom-0 h-24 bg-gradient-to-t from-black/70 via-black/20 to-transparent" />

				{hasMultipleFaces && (
					<div className="absolute bottom-3 left-3 z-20 flex max-w-[calc(100%-1.5rem)] flex-wrap gap-2">
						{faces.map((face, index) => (
							<button
								key={`${card.id}-face-${face.name}`}
								className={cx(
									'rounded-full border px-2.5 py-1 text-[11px] font-semibold transition',
									index === safeFaceIndex
										? 'border-primary/35 bg-primary/15 text-on-surface'
										: 'border-outline-variant/30 bg-surface-container-lowest/75 text-on-surface-variant hover:text-on-surface'
								)}
								type="button"
								onClick={() => setActiveFace(index)}
							>
								{face.name}
							</button>
						))}
					</div>
				)}

				{isPending && (
					<div className="absolute inset-0 z-10 flex flex-col items-center justify-center gap-3 bg-surface-container-low/45 backdrop-blur-[2px]">
						<div className="h-8 w-8 animate-spin rounded-full border-2 border-primary/20 border-t-primary" />
						<p className="font-display text-[11px] font-bold uppercase tracking-[0.2em] text-on-surface/75">
							Evaluating
						</p>
					</div>
				)}
			</div>

			<div className={cx('grid gap-3 p-4', isPending && 'opacity-80')}>
				<div className="grid gap-2">
					<div className="flex items-start justify-between gap-3">
						<div className="min-w-0">
							<h3 className="truncate font-display text-base font-semibold text-on-surface">
								{displayName}
							</h3>
							<p className="mt-1 text-xs text-on-surface-variant">{manaCost || 'No mana cost'}</p>
						</div>
						<div className="rounded-full bg-surface-container-high px-2.5 py-1 text-[11px] font-semibold text-on-surface-variant">
							CMC {card.cmc.toFixed(card.cmc % 1 === 0 ? 0 : 1)}
						</div>
					</div>

					<div className="flex flex-wrap gap-2">
						<span className="rounded-full bg-secondary/12 px-2.5 py-1 text-[11px] font-semibold text-secondary">
							{primaryType}
						</span>
						<span className="rounded-full bg-surface-container-high px-2.5 py-1 text-[11px] font-semibold text-on-surface-variant">
							{colorLabel}
						</span>
						{card.evaluationState === 'evaluated' && card.relevant === false && (
							<span className="rounded-full bg-error/12 px-2.5 py-1 text-[11px] font-semibold text-error">
								Filtered out
							</span>
						)}
					</div>
				</div>

				<p className="text-sm leading-6 text-on-surface-variant">{typeLine}</p>

				{oracleText && (
					<p className="line-clamp-3 text-sm leading-6 text-on-surface-variant/85">{oracleText}</p>
				)}

				<div className="rounded-xl bg-surface-container-high p-3">
					<p
						className={cx(
							'text-sm leading-6',
							isPending ? 'text-on-surface-variant/70' : 'text-on-surface'
						)}
					>
						{reasonText}
					</p>
				</div>
			</div>
		</article>
	);
}
