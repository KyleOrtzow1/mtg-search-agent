import { useEffect, useRef, useState } from 'react';
import { apiClient } from '../api/client';
import CardGrid from '../components/CardGrid';
import PageHeader from '../components/PageHeader';
import StatsDisplay from '../components/StatsDisplay';
import Button from '../components/ui/Button';
import Panel from '../components/ui/Panel';
import SectionHeader from '../components/ui/SectionHeader';
import StatePanel from '../components/ui/StatePanel';
import StatusChip from '../components/ui/StatusChip';
import type { EvalStats, SearchResultItem, SearchSessionSummary } from '../types/generated';
import type { ResultCardItem } from '../types/results';
import type { PaginatedResponse } from '../types/utils';

const HISTORY_PAGE_SIZE = 20;
const CARDS_PAGE_SIZE = 50;
const DATE_TIME_FORMATTER = new Intl.DateTimeFormat(undefined, {
	dateStyle: 'medium',
	timeStyle: 'short',
});
const RELATIVE_TIME_FORMATTER = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' });

function toHistoryResultCard(item: SearchResultItem, insertionIndex: number): ResultCardItem {
	return {
		id: item.card_id,
		name: item.name,
		mana_cost: item.mana_cost || undefined,
		type_line: item.type_line,
		oracle_text: item.oracle_text || undefined,
		colors: item.colors,
		color_identity: item.color_identity,
		cmc: item.cmc,
		power: item.power,
		toughness: item.toughness,
		loyalty: item.loyalty,
		image_uris: item.image_uris ?? undefined,
		card_faces: item.card_faces ?? undefined,
		power_score: item.power_score,
		relevant: item.relevant,
		reasoning: item.reasoning,
		evaluationState: 'evaluated',
		insertionIndex,
	};
}

function formatDateTime(value: string | null): string {
	if (!value) return 'Not available';
	return DATE_TIME_FORMATTER.format(new Date(value));
}

function formatRelativeTime(value: string): string {
	const diffMs = new Date(value).getTime() - Date.now();
	const diffMinutes = Math.round(diffMs / 60000);
	if (Math.abs(diffMinutes) < 60) return RELATIVE_TIME_FORMATTER.format(diffMinutes, 'minute');

	const diffHours = Math.round(diffMs / 3600000);
	if (Math.abs(diffHours) < 24) return RELATIVE_TIME_FORMATTER.format(diffHours, 'hour');

	const diffDays = Math.round(diffMs / 86400000);
	return RELATIVE_TIME_FORMATTER.format(diffDays, 'day');
}

function formatCost(value: number | null | undefined): string {
	if (value === null || value === undefined) return 'Not tracked';
	return `$${value.toFixed(4)}`;
}

function getPreviewImageUrl(
	card: SearchSessionSummary['top_card_previews'][number]
): string | null {
	return (
		card.image_uris?.small ??
		card.card_faces?.find((face) => face.image_uris?.small)?.image_uris?.small ??
		card.image_uris?.normal ??
		card.card_faces?.find((face) => face.image_uris?.normal)?.image_uris?.normal ??
		null
	);
}

interface SessionRailItemProps {
	isSelected: boolean;
	onSelect: (summary: SearchSessionSummary) => void;
	session: SearchSessionSummary;
}

function SessionRailItem({ isSelected, onSelect, session }: SessionRailItemProps) {
	const previewImages = session.top_card_previews
		.slice(0, 3)
		.map((card) => ({ id: card.id, imageUrl: getPreviewImageUrl(card) }))
		.filter((preview): preview is { id: string; imageUrl: string } => Boolean(preview.imageUrl));

	return (
		<li className="min-w-0">
			<Button
				aria-pressed={isSelected}
				className={[
					'w-full overflow-hidden justify-start rounded-xl border bg-none px-3 py-2 text-left shadow-none transition',
					isSelected
						? 'border-primary/35 bg-surface-container-high text-on-surface shadow-ambient'
						: 'border-transparent bg-transparent text-on-surface-variant hover:border-outline-variant/18 hover:bg-surface-container-high hover:text-on-surface',
				].join(' ')}
				type="button"
				onClick={() => onSelect(session)}
			>
				<div className="flex w-full items-center gap-3">
					<div className="min-w-0 flex-1">
						<p className="line-clamp-2 break-words text-sm font-semibold leading-snug text-on-surface sm:text-[0.95rem]">
							{session.query_text}
						</p>
						<p className="mt-0.5 text-xs leading-tight text-on-surface-variant">
							{formatRelativeTime(session.created_at)}
						</p>
					</div>

					{previewImages.length > 0 && (
						<div className="flex shrink-0 -space-x-1.5" aria-hidden="true">
							{previewImages.map((preview) => (
								<img
									alt=""
									className="h-10 w-7 rounded-[0.22rem] border border-outline-variant/35 bg-surface-container-high object-cover shadow-sm"
									key={preview.id}
									loading="lazy"
									src={preview.imageUrl}
								/>
							))}
						</div>
					)}
				</div>
			</Button>
		</li>
	);
}

export default function HistoryPage() {
	const [sessions, setSessions] = useState<SearchSessionSummary[]>([]);
	const [historyTotal, setHistoryTotal] = useState(0);
	const [historyOffset, setHistoryOffset] = useState(0);
	const [selected, setSelected] = useState<SearchSessionSummary | null>(null);
	const [cards, setCards] = useState<SearchResultItem[]>([]);
	const [cardsTotal, setCardsTotal] = useState(0);
	const [cardsOffset, setCardsOffset] = useState(0);
	const [stats, setStats] = useState<EvalStats | null>(null);
	const [loadingHistory, setLoadingHistory] = useState(true);
	const [loadingCards, setLoadingCards] = useState(false);
	const [loadingStats, setLoadingStats] = useState(false);
	const [historyError, setHistoryError] = useState<string | null>(null);
	const [cardsError, setCardsError] = useState<string | null>(null);
	const cardRequestIdRef = useRef(0);
	const statsRequestIdRef = useRef(0);

	useEffect(() => {
		setLoadingHistory(true);
		setHistoryError(null);
		apiClient
			.get<PaginatedResponse<SearchSessionSummary>>(
				`/api/search/history?limit=${HISTORY_PAGE_SIZE}&offset=${historyOffset}`
			)
			.then((data) => {
				setSessions((prev) => (historyOffset === 0 ? data.items : [...prev, ...data.items]));
				setHistoryTotal(data.total);
				setHistoryError(null);
			})
			.catch(() => {
				if (historyOffset === 0) setSessions([]);
				setHistoryError('Failed to load search history.');
			})
			.finally(() => setLoadingHistory(false));
	}, [historyOffset]);

	function handleSelect(summary: SearchSessionSummary) {
		const requestId = cardRequestIdRef.current + 1;
		cardRequestIdRef.current = requestId;
		const statsRequestId = statsRequestIdRef.current + 1;
		statsRequestIdRef.current = statsRequestId;

		setSelected(summary);
		setCards([]);
		setCardsTotal(0);
		setCardsOffset(0);
		setCardsError(null);
		setLoadingCards(true);
		setStats(null);
		setLoadingStats(true);

		apiClient
			.get<PaginatedResponse<SearchResultItem>>(
				`/api/search/${summary.id}/cards?sort=power_score&order=desc&limit=${CARDS_PAGE_SIZE}&offset=0`
			)
			.then((data) => {
				if (cardRequestIdRef.current !== requestId) return;
				setCards(data.items);
				setCardsTotal(data.total);
				setCardsOffset(0);
				setCardsError(null);
			})
			.catch(() => {
				if (cardRequestIdRef.current !== requestId) return;
				setCards([]);
				setCardsTotal(0);
				setCardsError('Failed to load cards for this search.');
			})
			.finally(() => {
				if (cardRequestIdRef.current !== requestId) return;
				setLoadingCards(false);
			});

		apiClient
			.get<EvalStats>(`/api/search/${summary.id}/stats`)
			.then((data) => {
				if (statsRequestIdRef.current !== statsRequestId) return;
				setStats(data);
			})
			.catch(() => {
				if (statsRequestIdRef.current !== statsRequestId) return;
				setStats(null);
			})
			.finally(() => {
				if (statsRequestIdRef.current !== statsRequestId) return;
				setLoadingStats(false);
			});
	}

	function loadMoreCards() {
		if (!selected) return;
		const nextOffset = cardsOffset + CARDS_PAGE_SIZE;
		const requestId = cardRequestIdRef.current + 1;
		cardRequestIdRef.current = requestId;
		setLoadingCards(true);
		setCardsError(null);
		apiClient
			.get<PaginatedResponse<SearchResultItem>>(
				`/api/search/${selected.id}/cards?sort=power_score&order=desc&limit=${CARDS_PAGE_SIZE}&offset=${nextOffset}`
			)
			.then((data) => {
				if (cardRequestIdRef.current !== requestId) return;
				setCards((prev) => [...prev, ...data.items]);
				setCardsTotal(data.total);
				setCardsOffset(nextOffset);
			})
			.catch(() => {
				if (cardRequestIdRef.current !== requestId) return;
				setCardsError('Failed to load more cards.');
			})
			.finally(() => {
				if (cardRequestIdRef.current !== requestId) return;
				setLoadingCards(false);
			});
	}

	const hasSessions = sessions.length > 0;

	return (
		<div className="grid gap-6">
			<PageHeader
				eyebrow="History"
				title="Search history"
				description="Review previous searches, inspect their evaluated records, and reopen past runs without rerunning the workflow."
			/>

			<div className="grid gap-6 xl:grid-cols-[18rem_minmax(0,1fr)] xl:items-start">
				<Panel
					as="section"
					className="flex flex-col gap-3 rounded-[1.5rem] xl:sticky xl:top-6 xl:max-h-[calc(100vh-8rem)]"
					padding="md"
				>
					<div className="flex items-start justify-between gap-3">
						<div className="min-w-0 grid gap-1">
							<p className="text-xs font-semibold uppercase tracking-[0.16em] text-on-surface-variant">
								Recent logs
							</p>
							<h2 className="text-xl">Recent sessions</h2>
						</div>
						{hasSessions && (
							<StatusChip className="shrink-0 px-2.5 py-1 text-xs" tone="muted">
								{sessions.length}/{historyTotal}
							</StatusChip>
						)}
					</div>

					{loadingHistory && !hasSessions && (
						<StatePanel title="Loading history" variant="loading">
							Fetching previous searches.
						</StatePanel>
					)}
					{historyError && !hasSessions && (
						<StatePanel title="Unable to load history" variant="error">
							{historyError}
						</StatePanel>
					)}
					{!loadingHistory && !hasSessions && !historyError && (
						<StatePanel title="No searches yet" variant="empty">
							Run a search to populate your history.
						</StatePanel>
					)}

					{historyError && hasSessions && (
						<StatePanel compact title="Unable to load more history" variant="error">
							{historyError}
						</StatePanel>
					)}

					{hasSessions && (
						<div className="min-h-0 flex-1 overflow-y-auto pr-1 xl:-mr-2 xl:pr-2 xl:overscroll-contain">
							<ul className="grid gap-1.5">
								{sessions.map((session) => (
									<SessionRailItem
										isSelected={selected?.id === session.id}
										key={session.id}
										onSelect={handleSelect}
										session={session}
									/>
								))}
							</ul>
						</div>
					)}

					{sessions.length < historyTotal && (
						<div className="grid gap-2">
							<Button
								className="w-full"
								type="button"
								onClick={() => setHistoryOffset((prev) => prev + HISTORY_PAGE_SIZE)}
								disabled={loadingHistory}
							>
								Load more sessions
							</Button>
							{loadingHistory && hasSessions && (
								<p className="text-xs text-on-surface-variant">Fetching more sessions.</p>
							)}
						</div>
					)}
				</Panel>

				<div className="grid gap-6 min-w-0">
					<Panel
						as="section"
						className="relative overflow-hidden rounded-[1.5rem] border border-outline-variant/16"
						padding="lg"
					>
						<div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_top,_rgb(208_149_255_/_0.12),_transparent_36%),radial-gradient(circle_at_right,_rgb(0_244_254_/_0.08),_transparent_24%)]" />
						<div className="relative grid min-w-0 gap-4">
							{selected ? (
								<>
									<SectionHeader
										description={`Opened ${formatDateTime(selected.created_at)}${selected.completed_at ? ` · Finished ${formatDateTime(selected.completed_at)}` : ''}`}
										eyebrow="Selected session"
										title={selected.query_text}
										titleAs="h2"
									/>

									{((selected.total_tokens !== null && selected.total_tokens !== undefined) ||
										(selected.total_cost_usd !== null &&
											selected.total_cost_usd !== undefined)) && (
										<div className="flex flex-wrap gap-2">
											{selected.total_tokens !== null && selected.total_tokens !== undefined && (
												<StatusChip tone="muted">
													{selected.total_tokens.toLocaleString()} tokens
												</StatusChip>
											)}
											{selected.total_cost_usd !== null &&
												selected.total_cost_usd !== undefined && (
													<StatusChip tone="muted">
														{formatCost(selected.total_cost_usd)}
													</StatusChip>
												)}
										</div>
									)}
								</>
							) : (
								<>
									<SectionHeader
										description="Pick one of the recent logs to load its cards and browse the saved record surface."
										eyebrow="Viewing area"
										title="Select a session"
										titleAs="h2"
									/>
									<StatePanel compact title="Nothing loaded yet" variant="empty">
										{hasSessions
											? 'Choose a recent search from the rail to open its historical records.'
											: 'Complete a search to start building your recent logs.'}
									</StatePanel>
								</>
							)}
						</div>
					</Panel>

					{selected && (
						<div className="grid gap-6 2xl:grid-cols-[minmax(0,1fr)_22rem] 2xl:items-start">
							<div className="grid gap-4 min-w-0">
								{cardsError && cards.length > 0 && (
									<StatePanel compact title="Unable to load more cards" variant="error">
										{cardsError}
									</StatePanel>
								)}

								{cardsError && cards.length === 0 ? (
									<StatePanel title="Unable to load cards" variant="error">
										{cardsError}
									</StatePanel>
								) : (
									<CardGrid
										cards={cards.map((card, index) => toHistoryResultCard(card, index))}
										emptyDescription="This search has no evaluated cards to display yet."
										emptyTitle="No cards returned"
										label="Historical records"
										loading={loadingCards && cards.length === 0}
										loadingTitle="Loading historical cards"
									/>
								)}

								{cards.length < cardsTotal && (
									<div className="grid gap-2 sm:flex sm:flex-wrap sm:items-center">
										<Button
											className="w-full sm:w-fit"
											type="button"
											onClick={loadMoreCards}
											disabled={loadingCards}
										>
											Load more cards
										</Button>
										{loadingCards && cards.length > 0 && (
											<p className="text-sm text-on-surface-variant">
												Loading more historical records.
											</p>
										)}
									</div>
								)}
							</div>

							<div className="2xl:sticky 2xl:top-6">
								<StatsDisplay loading={loadingStats} stats={stats} title="Deck statistics" />
							</div>
						</div>
					)}
				</div>
			</div>
		</div>
	);
}
