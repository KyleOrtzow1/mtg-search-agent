import { useEffect, useId, useRef, useState } from 'react';
import type { MouseEvent } from 'react';
import { createPortal } from 'react-dom';
import type { ResultCardItem } from '../types/results';
import StatusChip from './ui/StatusChip';
import { cx } from './ui/cx';

interface CardDetailModalProps {
	card: ResultCardItem;
	onClose: () => void;
}

interface DetailRow {
	label: string;
	value: string;
}

function getHighResolutionImageUrl(
	imageUris: ResultCardItem['image_uris'] | undefined | null
): string | null {
	return (
		imageUris?.large ??
		imageUris?.png ??
		imageUris?.normal ??
		imageUris?.small ??
		imageUris?.border_crop ??
		imageUris?.art_crop ??
		null
	);
}

function formatScore(score: number | undefined): string {
	return score?.toFixed(1).replace(/\.0$/, '') ?? 'Pending';
}

function formatNumber(value: number): string {
	return Number.isInteger(value) ? value.toString() : value.toFixed(1);
}

function formatColors(colors: string[]): string {
	return colors.length > 0 ? colors.join(', ') : 'Colorless';
}

function buildDetailRows(card: ResultCardItem): DetailRow[] {
	const rows: DetailRow[] = [
		{ label: 'Score', value: formatScore(card.power_score) },
		{ label: 'CMC', value: formatNumber(card.cmc) },
		{ label: 'Colors', value: formatColors(card.colors) },
		{ label: 'Color identity', value: formatColors(card.color_identity) },
	];

	if (card.power !== null && card.power !== undefined) {
		rows.splice(2, 0, {
			label: 'Power / toughness',
			value: `${card.power}/${card.toughness ?? 'N/A'}`,
		});
	}

	if (card.loyalty !== null && card.loyalty !== undefined) {
		rows.splice(2, 0, { label: 'Loyalty', value: card.loyalty });
	}

	if (card.relevant !== undefined) {
		rows.push({ label: 'Evaluation', value: card.relevant ? 'Relevant' : 'Not relevant' });
	}

	return rows;
}

export default function CardDetailModal({ card, onClose }: CardDetailModalProps) {
	const [activeFace, setActiveFace] = useState(0);
	const titleId = useId();
	const descriptionId = useId();
	const dialogRef = useRef<HTMLDialogElement>(null);
	const closeButtonRef = useRef<HTMLButtonElement>(null);
	const faces = card.card_faces ?? [];
	const hasMultipleFaces = faces.length > 1;
	const safeFaceIndex = hasMultipleFaces ? Math.min(activeFace, faces.length - 1) : 0;
	const activeFaceData = hasMultipleFaces ? faces[safeFaceIndex] : undefined;
	const imageUrl = getHighResolutionImageUrl(activeFaceData?.image_uris ?? card.image_uris);
	const displayName = activeFaceData?.name ?? card.name;
	const manaCost = activeFaceData?.mana_cost || card.mana_cost || 'No mana cost';
	const typeLine = activeFaceData?.type_line || card.type_line;
	const oracleText = activeFaceData?.oracle_text || card.oracle_text || 'No oracle text available.';
	const detailRows = buildDetailRows(card);

	useEffect(() => {
		const dialog = dialogRef.current;
		if (!dialog) return;

		const opener = document.activeElement as HTMLElement | null;

		if (!dialog.open) {
			if (typeof dialog.showModal === 'function') dialog.showModal();
			else dialog.setAttribute('open', '');
		}

		closeButtonRef.current?.focus();

		function getFocusable(): HTMLElement[] {
			if (!dialog) return [];
			return Array.from(
				dialog.querySelectorAll<HTMLElement>(
					'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
				)
			);
		}

		function handleKeyDown(event: KeyboardEvent) {
			if (event.key !== 'Tab') return;
			const focusable = getFocusable();
			if (focusable.length === 0) return;
			const first = focusable.at(0);
			const last = focusable.at(-1);
			if (event.shiftKey) {
				if (document.activeElement === first) {
					event.preventDefault();
					last?.focus();
				}
			} else {
				if (document.activeElement === last) {
					event.preventDefault();
					first?.focus();
				}
			}
		}

		dialog.addEventListener('keydown', handleKeyDown);

		return () => {
			dialog.removeEventListener('keydown', handleKeyDown);
			if (!dialog.open) return;
			if (typeof dialog.close === 'function') dialog.close();
			else dialog.removeAttribute('open');
			if (opener?.isConnected) opener.focus();
		};
	}, []);

	useEffect(() => {
		const previousOverflow = document.body.style.overflow;
		document.body.style.overflow = 'hidden';

		return () => {
			document.body.style.overflow = previousOverflow;
		};
	}, []);

	function handleBackdropClick(event: MouseEvent<HTMLDialogElement>) {
		if (event.target === event.currentTarget) onClose();
	}

	return createPortal(
		<dialog
			aria-describedby={descriptionId}
			aria-labelledby={titleId}
			aria-modal="true"
			className="fixed inset-0 z-50 m-0 h-dvh w-screen max-h-none max-w-none overflow-y-auto border-0 bg-surface-container-lowest/80 p-3 text-left text-on-surface backdrop:bg-transparent backdrop:backdrop-blur-md focus:outline-none sm:p-6"
			ref={dialogRef}
			onMouseDown={handleBackdropClick}
			onCancel={(event) => {
				event.preventDefault();
				onClose();
			}}
		>
			<div className="mx-auto my-3 grid w-full max-w-6xl overflow-hidden rounded-[1.75rem] border border-outline-variant/25 bg-surface-container-low p-0 text-left text-on-surface shadow-[0_24px_80px_rgb(0_0_0_/_0.55)] sm:my-6">
				<div className="flex items-start justify-between gap-4 border-b border-outline-variant/16 p-4 sm:p-6">
					<div className="min-w-0 grid gap-2">
						<p
							className="text-xs font-semibold uppercase tracking-[0.16em] text-secondary"
							id={descriptionId}
						>
							Card details
						</p>
						<h2 className="text-2xl sm:text-3xl" id={titleId}>
							{card.name}
						</h2>
					</div>
					<button
						aria-label="Close card details"
						className="shrink-0 rounded-full border-outline-variant/20 bg-surface-container-high px-4 py-2 text-sm"
						ref={closeButtonRef}
						type="button"
						onClick={onClose}
					>
						Close
					</button>
				</div>

				<div className="grid gap-6 p-4 lg:grid-cols-[minmax(16rem,26rem)_minmax(0,1fr)] lg:p-6">
					<div className="grid gap-4 lg:sticky lg:top-6 lg:self-start">
						<div className="overflow-hidden rounded-[1.25rem] border border-outline-variant/16 bg-surface-container-high p-2 shadow-ambient">
							{imageUrl ? (
								<img
									alt={`${displayName} card`}
									className="max-h-[72vh] w-full rounded-2xl object-contain"
									src={imageUrl}
								/>
							) : (
								<div className="grid min-h-[26rem] place-items-center rounded-2xl bg-gradient-to-br from-primary/12 via-surface-container-high to-secondary/10 px-6 text-center">
									<div className="grid gap-2">
										<p className="font-display text-xl font-semibold text-on-surface">
											{displayName}
										</p>
										<p className="text-xs uppercase tracking-[0.16em] text-on-surface-variant">
											Card image unavailable
										</p>
									</div>
								</div>
							)}
						</div>

						{hasMultipleFaces && (
							<div className="flex flex-wrap gap-2">
								{faces.map((face, index) => (
									<button
										aria-pressed={index === safeFaceIndex}
										className={cx(
											'rounded-full border px-3 py-1.5 text-xs font-semibold transition',
											index === safeFaceIndex
												? 'border-primary/35 bg-primary/15 text-on-surface'
												: 'border-outline-variant/30 bg-surface-container-high text-on-surface-variant hover:text-on-surface'
										)}
										key={`${card.id}-detail-face-${face.name}`}
										type="button"
										onClick={() => setActiveFace(index)}
									>
										{face.name}
									</button>
								))}
							</div>
						)}
					</div>

					<div className="grid content-start gap-5">
						<div className="grid gap-3 rounded-[1.25rem] bg-surface-container p-4">
							<div className="flex flex-wrap gap-2">
								<StatusChip tone={card.relevant === false ? 'error' : 'accent'}>
									Score {formatScore(card.power_score)}
								</StatusChip>
								{card.evaluationState === 'pending' && (
									<StatusChip tone="muted">Evaluating</StatusChip>
								)}
							</div>
							<div className="grid gap-1">
								<p className="text-sm font-semibold text-on-surface-variant">Name</p>
								<h3 className="text-xl">{displayName}</h3>
								{displayName !== card.name && (
									<p className="text-sm text-on-surface-variant">Part of {card.name}</p>
								)}
							</div>
							<dl className="grid gap-3 sm:grid-cols-2">
								<div className="rounded-xl bg-surface-container-high p-3">
									<dt className="text-xs font-semibold uppercase tracking-[0.14em] text-on-surface-variant">
										Mana cost
									</dt>
									<dd className="mt-1 font-display text-base text-on-surface">{manaCost}</dd>
								</div>
								<div className="rounded-xl bg-surface-container-high p-3">
									<dt className="text-xs font-semibold uppercase tracking-[0.14em] text-on-surface-variant">
										Type line
									</dt>
									<dd className="mt-1 text-sm text-on-surface">{typeLine}</dd>
								</div>
								{detailRows.map((row) => (
									<div className="rounded-xl bg-surface-container-high p-3" key={row.label}>
										<dt className="text-xs font-semibold uppercase tracking-[0.14em] text-on-surface-variant">
											{row.label}
										</dt>
										<dd className="mt-1 text-sm text-on-surface">{row.value}</dd>
									</div>
								))}
							</dl>
						</div>

						<section className="grid gap-2 rounded-[1.25rem] bg-surface-container p-4">
							<h3 className="text-base">Oracle text</h3>
							<p className="whitespace-pre-line text-sm text-on-surface-variant">{oracleText}</p>
						</section>

						<section className="grid gap-2 rounded-[1.25rem] border border-primary/18 bg-primary/8 p-4">
							<h3 className="text-base">Why this card appeared</h3>
							<p className="text-sm text-on-surface-variant">
								{card.reasoning ?? 'Evaluation reasoning is not available yet.'}
							</p>
						</section>
					</div>
				</div>
			</div>
		</dialog>,
		document.body
	);
}
