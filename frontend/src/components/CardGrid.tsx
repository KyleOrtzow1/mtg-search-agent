import { useEffect, useMemo, useRef, useState } from 'react';
import type { ResultCardItem, ResultSortField, SortDirection } from '../types/results';
import CardTile from './CardTile';
import SearchProgress from './SearchProgress';
import StatePanel from './ui/StatePanel';
import ToggleChip from './ui/ToggleChip';
import { cx } from './ui/cx';

interface SearchProgressInfo {
	status: 'connecting' | 'searching' | 'complete' | 'cancelled' | 'error';
	currentLoop: number;
	maxLoops: number;
	phase: 'generating' | 'searching' | 'evaluating' | null;
	error: string | null;
}

interface CardGridProps {
	cards: ResultCardItem[];
	defaultRelevantOnly?: boolean;
	defaultSortDirection?: SortDirection;
	defaultSortField?: ResultSortField;
	emptyDescription?: string;
	emptyTitle?: string;
	label?: string;
	loading?: boolean;
	loadingTitle?: string;
	animateFilteredResults?: boolean;
	searchProgress?: SearchProgressInfo;
}

const DISMISS_MS = 450;
const LOADING_TILE_KEYS = ['one', 'two', 'three', 'four', 'five', 'six'] as const;

function sortCards(
	cards: ResultCardItem[],
	sortField: ResultSortField,
	sortDirection: SortDirection
): ResultCardItem[] {
	const direction = sortDirection === 'asc' ? 1 : -1;

	return [...cards].sort((left, right) => {
		if (sortField === 'score') {
			if (left.evaluationState !== right.evaluationState) {
				return left.evaluationState === 'evaluated' ? -1 : 1;
			}

			if (left.evaluationState === 'pending' && right.evaluationState === 'pending') {
				return left.insertionIndex - right.insertionIndex;
			}

			const scoreDiff = ((left.power_score ?? 0) - (right.power_score ?? 0)) * direction;
			if (scoreDiff !== 0) return scoreDiff;
		}

		if (sortField === 'cmc') {
			const cmcDiff = (left.cmc - right.cmc) * direction;
			if (cmcDiff !== 0) return cmcDiff;
		}

		return left.insertionIndex - right.insertionIndex;
	});
}

function LoadingTile({ index }: { index: number }) {
	return (
		<div
			className="overflow-hidden rounded-2xl border border-outline-variant/15 bg-surface-container-low shadow-ambient"
			key={`loading-tile-${index}`}
		>
			<div className="aspect-[3/4] animate-pulse bg-gradient-to-br from-primary/8 via-surface-container-high to-secondary/8" />
			<div className="grid gap-3 p-4">
				<div className="h-5 w-3/4 animate-pulse rounded bg-surface-container-high" />
				<div className="h-4 w-1/3 animate-pulse rounded bg-surface-container-high" />
				<div className="flex gap-2">
					<div className="h-7 w-20 animate-pulse rounded-full bg-surface-container-high" />
					<div className="h-7 w-24 animate-pulse rounded-full bg-surface-container-high" />
				</div>
				<div className="h-4 w-full animate-pulse rounded bg-surface-container-high" />
				<div className="h-4 w-5/6 animate-pulse rounded bg-surface-container-high" />
				<div className="h-20 animate-pulse rounded-xl bg-surface-container-high" />
			</div>
		</div>
	);
}

export default function CardGrid({
	cards,
	defaultRelevantOnly = true,
	defaultSortDirection = 'desc',
	defaultSortField = 'score',
	emptyDescription = 'Toggle relevance filtering or adjust the sort to inspect a different slice of the pool.',
	emptyTitle = 'No cards to display',
	label = 'Results',
	loading = false,
	loadingTitle = 'Loading result surface',
	animateFilteredResults = false,
	searchProgress,
}: CardGridProps) {
	const [sortField, setSortField] = useState<ResultSortField>(defaultSortField);
	const [sortDirection, setSortDirection] = useState<SortDirection>(defaultSortDirection);
	const [relevantOnly, setRelevantOnly] = useState(defaultRelevantOnly);
	const [dismissingIds, setDismissingIds] = useState<string[]>([]);
	const previousStatesRef = useRef<Record<string, ResultCardItem['evaluationState']>>({});
	const timeoutIdsRef = useRef<Record<string, ReturnType<typeof setTimeout>>>({});

	useEffect(() => {
		if (!animateFilteredResults || !relevantOnly) {
			for (const timeoutId of Object.values(timeoutIdsRef.current)) {
				clearTimeout(timeoutId);
			}
			timeoutIdsRef.current = {};
			setDismissingIds([]);
			previousStatesRef.current = Object.fromEntries(
				cards.map((card) => [card.id, card.evaluationState])
			);
			return;
		}

		const nextPreviousStates: Record<string, ResultCardItem['evaluationState']> = {};
		const nextDismissals: string[] = [];

		for (const card of cards) {
			nextPreviousStates[card.id] = card.evaluationState;
			const previousState = previousStatesRef.current[card.id];
			const transitionedToIrrelevant =
				previousState === 'pending' &&
				card.evaluationState === 'evaluated' &&
				card.relevant === false;

			if (transitionedToIrrelevant && !timeoutIdsRef.current[card.id]) {
				nextDismissals.push(card.id);
				timeoutIdsRef.current[card.id] = setTimeout(() => {
					setDismissingIds((current) => current.filter((id) => id !== card.id));
					delete timeoutIdsRef.current[card.id];
				}, DISMISS_MS);
			}
		}

		if (nextDismissals.length > 0) {
			setDismissingIds((current) => [...new Set([...current, ...nextDismissals])]);
		}

		previousStatesRef.current = nextPreviousStates;
	}, [animateFilteredResults, cards, relevantOnly]);

	useEffect(() => {
		return () => {
			for (const timeoutId of Object.values(timeoutIdsRef.current)) {
				clearTimeout(timeoutId);
			}
		};
	}, []);

	const filteredCards = useMemo(
		() =>
			cards.filter((card) => {
				if (!relevantOnly) return true;
				if (card.evaluationState === 'pending') return true;
				if (dismissingIds.includes(card.id)) return true;
				return card.relevant === true;
			}),
		[cards, dismissingIds, relevantOnly]
	);
	const sortedCards = useMemo(
		() => sortCards(filteredCards, sortField, sortDirection),
		[filteredCards, sortDirection, sortField]
	);

	return (
		<section className="grid gap-4">
			<div className="grid gap-4 rounded-[1.5rem] bg-surface-container-low p-4 shadow-ambient sm:p-5">
				<div className="flex flex-wrap items-end justify-between gap-4">
					<div className="grid gap-2">
						<p className="text-xs font-semibold uppercase tracking-[0.16em] text-secondary">
							{label}
						</p>
						<div className="flex flex-wrap gap-2 text-sm text-on-surface-variant">
							<span className="rounded-full bg-surface-container-high px-3 py-2 text-on-surface">
								Showing {sortedCards.length} of {cards.length}
							</span>
						</div>
					</div>

					<div className="flex flex-wrap gap-2">
						<ToggleChip selected={sortField === 'score'} onClick={() => setSortField('score')}>
							Score
						</ToggleChip>
						<ToggleChip selected={sortField === 'cmc'} onClick={() => setSortField('cmc')}>
							CMC
						</ToggleChip>
						<ToggleChip selected={sortDirection === 'asc'} onClick={() => setSortDirection('asc')}>
							Asc
						</ToggleChip>
						<ToggleChip
							selected={sortDirection === 'desc'}
							onClick={() => setSortDirection('desc')}
						>
							Desc
						</ToggleChip>
						<ToggleChip selected={relevantOnly} onClick={() => setRelevantOnly((value) => !value)}>
							Relevant only
						</ToggleChip>
					</div>
				</div>

				{searchProgress && (
					<SearchProgress
						status={searchProgress.status}
						currentLoop={searchProgress.currentLoop}
						maxLoops={searchProgress.maxLoops}
						phase={searchProgress.phase}
						error={searchProgress.error}
					/>
				)}
			</div>

			{loading && cards.length === 0 && (
				<>
					<StatePanel title={loadingTitle} variant="loading">
						Preparing the shared results surface.
					</StatePanel>
					<div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
						{LOADING_TILE_KEYS.map((key, index) => (
							<LoadingTile index={index} key={key} />
						))}
					</div>
				</>
			)}

			{!loading && cards.length === 0 && (
				<StatePanel title={emptyTitle} variant="empty">
					{emptyDescription}
				</StatePanel>
			)}

			{cards.length > 0 && sortedCards.length === 0 && (
				<StatePanel title="No cards match the current view" variant="empty">
					Toggle off <strong>Relevant only</strong> to inspect the full result pool.
				</StatePanel>
			)}

			{sortedCards.length > 0 && (
				<div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
					{sortedCards.map((card) => (
						<div
							className={cx(
								'transition-all duration-300',
								dismissingIds.includes(card.id) && 'scale-[0.985]'
							)}
							key={card.id}
						>
							<CardTile card={card} isRejecting={dismissingIds.includes(card.id)} />
						</div>
					))}
				</div>
			)}
		</section>
	);
}
