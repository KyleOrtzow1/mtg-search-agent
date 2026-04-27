import { useEffect, useRef, useState } from 'react';
import { apiClient } from '../api/client';
import CardGrid from '../components/CardGrid';
import PageHeader from '../components/PageHeader';
import StatsDisplay from '../components/StatsDisplay';
import Button from '../components/ui/Button';
import Panel from '../components/ui/Panel';
import SectionHeader from '../components/ui/SectionHeader';
import StatBlock from '../components/ui/StatBlock';
import StatePanel from '../components/ui/StatePanel';
import StatusChip from '../components/ui/StatusChip';
import type {
	EvalStats,
	FilterState,
	SearchResultItem,
	SearchSessionSummary,
} from '../types/generated';
import type { ResultCardItem } from '../types/results';
import type { PaginatedResponse } from '../types/utils';

const HISTORY_PAGE_SIZE = 20;
const CARDS_PAGE_SIZE = 50;
const DATE_TIME_FORMATTER = new Intl.DateTimeFormat(undefined, {
	dateStyle: 'medium',
	timeStyle: 'short',
});
const RELATIVE_TIME_FORMATTER = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' });
const COLOR_LABELS: Record<string, string> = {
	W: 'White',
	U: 'Blue',
	B: 'Black',
	R: 'Red',
	G: 'Green',
	C: 'Colorless',
};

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

function formatStatusLabel(status: SearchSessionSummary['status']): string {
	switch (status) {
		case 'completed':
			return 'Completed';
		case 'cancelled':
			return 'Cancelled';
		case 'error':
			return 'Error';
	}
}

function statusTone(status: SearchSessionSummary['status']): 'accent' | 'muted' | 'error' {
	switch (status) {
		case 'completed':
			return 'accent';
		case 'cancelled':
			return 'muted';
		case 'error':
			return 'error';
	}
}

function formatCost(value: number | null | undefined): string {
	if (value === null || value === undefined) return 'Not tracked';
	return `$${value.toFixed(4)}`;
}

function summarizeFilters(filters: FilterState): string[] {
	const summary: string[] = [];
	const colors = filters.colors ?? [];
	const cardTypes = filters.cardTypes ?? [];

	if (colors.length > 0) {
		summary.push(
			colors.length <= 2
				? colors.map((color) => COLOR_LABELS[color] ?? color).join(' / ')
				: `${colors.length} colors`
		);
	}

	if (filters.format) {
		summary.push(filters.format.charAt(0).toUpperCase() + filters.format.slice(1));
	}

	if (filters.maxCmc !== null && filters.maxCmc !== undefined) {
		summary.push(`CMC <= ${filters.maxCmc}`);
	}

	if (cardTypes.length > 0) {
		summary.push(cardTypes.length <= 2 ? cardTypes.join(' / ') : `${cardTypes.length} card types`);
	}

	if ((filters.colorFilterMode ?? 'identity') === 'color') {
		summary.push('Color match');
	}

	return summary;
}

interface SessionRailItemProps {
	isSelected: boolean;
	onSelect: (summary: SearchSessionSummary) => void;
	session: SearchSessionSummary;
}

function SessionRailItem({ isSelected, onSelect, session }: SessionRailItemProps) {
	const previewNames = session.top_card_previews.slice(0, 3).map((card) => card.name);

	return (
		<li>
			<Button
				aria-pressed={isSelected}
				className={[
					'w-full justify-start rounded-[1.25rem] border bg-none p-4 text-left shadow-none transition',
					isSelected
						? 'border-primary/35 bg-surface-container-high text-on-surface shadow-ambient'
						: 'border-outline-variant/14 bg-surface-container text-on-surface-variant hover:border-primary/20 hover:bg-surface-container-high hover:text-on-surface',
				].join(' ')}
				type="button"
				onClick={() => onSelect(session)}
			>
				<div className="grid w-full gap-3">
					<div className="flex items-start justify-between gap-3">
						<div className="min-w-0 grid gap-1">
							<p className="line-clamp-2 text-sm font-semibold sm:text-base">
								{session.query_text}
							</p>
							<p className="text-xs text-on-surface-variant">
								Opened {formatDateTime(session.created_at)}
							</p>
						</div>
						<span className="shrink-0 text-[11px] font-medium uppercase tracking-[0.12em] text-on-surface-variant">
							{formatRelativeTime(session.created_at)}
						</span>
					</div>

					<div className="flex flex-wrap gap-2">
						<StatusChip className="px-2.5 py-1 text-xs" tone={statusTone(session.status)}>
							{formatStatusLabel(session.status)}
						</StatusChip>
						<StatusChip className="px-2.5 py-1 text-xs" tone="muted">
							{session.loops_completed} loops
						</StatusChip>
						<StatusChip className="px-2.5 py-1 text-xs" tone="muted">
							{session.total_cards_evaluated} cards
						</StatusChip>
					</div>

					{previewNames.length > 0 && (
						<p className="line-clamp-2 text-xs text-on-surface-variant">
							Leads: {previewNames.join(' · ')}
						</p>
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

	const selectedFilterSummary = selected ? summarizeFilters(selected.filters) : [];
	const selectedPreviewNames =
		selected?.top_card_previews.slice(0, 4).map((card) => card.name) ?? [];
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
					className="flex flex-col gap-4 rounded-[1.5rem] xl:sticky xl:top-6 xl:max-h-[calc(100vh-8rem)]"
					padding="lg"
				>
					<SectionHeader
						description="Browse recent runs, reopen their evaluated record sets, and inspect session-level metadata."
						eyebrow="Recent logs"
						title="Recent sessions"
						titleAs="h2"
					/>

					{hasSessions && (
						<div className="flex flex-wrap gap-2">
							<StatusChip className="px-2.5 py-1 text-xs" tone="muted">
								Showing {sessions.length} of {historyTotal}
							</StatusChip>
						</div>
					)}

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
							<ul className="grid gap-3">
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
						<div className="relative grid gap-4">
							{selected ? (
								<>
									<SectionHeader
										description={`Opened ${formatDateTime(selected.created_at)}${selected.completed_at ? ` · Finished ${formatDateTime(selected.completed_at)}` : ''}`}
										eyebrow="Selected session"
										title={selected.query_text}
										titleAs="h2"
									/>

									<div className="flex flex-wrap gap-2">
										<StatusChip tone={statusTone(selected.status)}>
											{formatStatusLabel(selected.status)}
										</StatusChip>
										<StatusChip tone="muted">{formatRelativeTime(selected.created_at)}</StatusChip>
										{selected.total_tokens !== null && selected.total_tokens !== undefined && (
											<StatusChip tone="muted">
												{selected.total_tokens.toLocaleString()} tokens
											</StatusChip>
										)}
										{selected.total_cost_usd !== null && selected.total_cost_usd !== undefined && (
											<StatusChip tone="muted">{formatCost(selected.total_cost_usd)}</StatusChip>
										)}
									</div>

									<dl className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
										<StatBlock
											label="Loops completed"
											value={
												<span className="font-display text-2xl font-semibold tracking-[-0.02em] text-on-surface">
													{selected.loops_completed}
												</span>
											}
										/>
										<StatBlock
											label="Cards evaluated"
											value={
												<span className="font-display text-2xl font-semibold tracking-[-0.02em] text-on-surface">
													{selected.total_cards_evaluated.toLocaleString()}
												</span>
											}
										/>
										<StatBlock
											label="Status"
											value={
												<span className="font-semibold text-on-surface">
													{formatStatusLabel(selected.status)}
												</span>
											}
										/>
										<StatBlock
											label="Finished"
											value={
												selected.completed_at
													? formatDateTime(selected.completed_at)
													: 'Not recorded'
											}
										/>
									</dl>

									<div className="grid gap-3 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
										<div className="grid gap-3 rounded-xl bg-surface-container-high p-4">
											<p className="text-xs font-semibold uppercase tracking-[0.12em] text-on-surface-variant">
												Filters
											</p>
											{selectedFilterSummary.length > 0 ? (
												<div className="flex flex-wrap gap-2">
													{selectedFilterSummary.map((label) => (
														<StatusChip className="px-2.5 py-1 text-xs" key={label} tone="muted">
															{label}
														</StatusChip>
													))}
												</div>
											) : (
												<p className="text-sm text-on-surface-variant">
													No filters were saved for this run.
												</p>
											)}
										</div>

										<div className="grid gap-3 rounded-xl bg-surface-container-high p-4">
											<p className="text-xs font-semibold uppercase tracking-[0.12em] text-on-surface-variant">
												Preview leaders
											</p>
											{selectedPreviewNames.length > 0 ? (
												<div className="flex flex-wrap gap-2">
													{selectedPreviewNames.map((name) => (
														<StatusChip className="px-2.5 py-1 text-xs" key={name} tone="accent">
															{name}
														</StatusChip>
													))}
												</div>
											) : (
												<p className="text-sm text-on-surface-variant">
													No preview leaders were recorded for this session.
												</p>
											)}
										</div>
									</div>
								</>
							) : (
								<>
									<SectionHeader
										description="Pick one of the recent logs to load its cards, inspect filters, and browse the saved record surface."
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
