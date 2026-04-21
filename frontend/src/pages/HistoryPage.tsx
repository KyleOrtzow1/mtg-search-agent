import { useEffect, useState } from 'react';
import { apiClient } from '../api/client';
import CardGrid from '../components/CardGrid';
import PageHeader from '../components/PageHeader';
import StatsDisplay from '../components/StatsDisplay';
import Button from '../components/ui/Button';
import Panel from '../components/ui/Panel';
import SectionHeader from '../components/ui/SectionHeader';
import StatePanel from '../components/ui/StatePanel';
import type { SearchResultItem, SearchSessionSummary } from '../types/generated';
import type { ResultCardItem } from '../types/results';
import type { PaginatedResponse } from '../types/utils';

const CARDS_PAGE_SIZE = 50;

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

export default function HistoryPage() {
	const [sessions, setSessions] = useState<SearchSessionSummary[]>([]);
	const [historyTotal, setHistoryTotal] = useState(0);
	const [historyOffset, setHistoryOffset] = useState(0);
	const [selected, setSelected] = useState<SearchSessionSummary | null>(null);
	const [cards, setCards] = useState<SearchResultItem[]>([]);
	const [cardsTotal, setCardsTotal] = useState(0);
	const [cardsOffset, setCardsOffset] = useState(0);
	const [loadingHistory, setLoadingHistory] = useState(true);
	const [loadingCards, setLoadingCards] = useState(false);
	const [historyError, setHistoryError] = useState<string | null>(null);
	const [cardsError, setCardsError] = useState<string | null>(null);

	useEffect(() => {
		setLoadingHistory(true);
		setHistoryError(null);
		apiClient
			.get<PaginatedResponse<SearchSessionSummary>>(
				`/api/search/history?limit=20&offset=${historyOffset}`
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
		setSelected(summary);
		setCards([]);
		setCardsTotal(0);
		setCardsOffset(0);
		setCardsError(null);
		setLoadingCards(true);
		apiClient
			.get<PaginatedResponse<SearchResultItem>>(
				`/api/search/${summary.id}/cards?sort=power_score&order=desc&limit=${CARDS_PAGE_SIZE}&offset=0`
			)
			.then((data) => {
				setCards(data.items);
				setCardsTotal(data.total);
				setCardsError(null);
			})
			.catch(() => {
				setCards([]);
				setCardsTotal(0);
				setCardsError('Failed to load cards for this search.');
			})
			.finally(() => setLoadingCards(false));
	}

	function loadMoreCards() {
		if (!selected) return;
		const nextOffset = cardsOffset + CARDS_PAGE_SIZE;
		setLoadingCards(true);
		setCardsError(null);
		apiClient
			.get<PaginatedResponse<SearchResultItem>>(
				`/api/search/${selected.id}/cards?sort=power_score&order=desc&limit=${CARDS_PAGE_SIZE}&offset=${nextOffset}`
			)
			.then((data) => {
				setCards((prev) => [...prev, ...data.items]);
				setCardsTotal(data.total);
				setCardsOffset(nextOffset);
			})
			.catch(() => setCardsError('Failed to load more cards.'))
			.finally(() => setLoadingCards(false));
	}

	return (
		<div className="grid gap-6">
			<PageHeader
				eyebrow="History"
				title="Search history"
				description="Review previous searches, reopen their card pools, and continue learning from past runs."
			/>

			<Panel as="section" className="grid gap-4">
				<SectionHeader
					description="Review previous searches and reopen their evaluated cards."
					title="Recent sessions"
					titleAs="h2"
				/>
				{loadingHistory && sessions.length === 0 && (
					<StatePanel title="Loading history" variant="loading">
						Fetching previous searches.
					</StatePanel>
				)}
				{historyError && (
					<StatePanel title="Unable to load history" variant="error">
						{historyError}
					</StatePanel>
				)}
				{!loadingHistory && sessions.length === 0 && !historyError && (
					<StatePanel title="No searches yet" variant="empty">
						Run a search to populate your history.
					</StatePanel>
				)}
				{sessions.length > 0 && (
					<ul className="grid gap-3">
						{sessions.map((s) => (
							<li key={s.id}>
								<Button
									className="w-full justify-start text-left"
									type="button"
									onClick={() => handleSelect(s)}
								>
									{s.query_text} — {s.status} — {new Date(s.created_at).toLocaleString()} (
									{s.loops_completed} loops, {s.total_cards_evaluated} cards evaluated)
								</Button>
							</li>
						))}
					</ul>
				)}

				{historyTotal > sessions.length + historyOffset && (
					<Button
						className="w-fit"
						type="button"
						onClick={() => setHistoryOffset((prev) => prev + 20)}
						disabled={loadingHistory}
					>
						Load more sessions
					</Button>
				)}
			</Panel>

			{selected && (
				<Panel as="section" className="grid gap-4">
					<SectionHeader
						description={`Status: ${selected.status} | Loops: ${selected.loops_completed} | Cards evaluated: ${selected.total_cards_evaluated}`}
						title={selected.query_text}
						titleAs="h3"
					/>

					<div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_22rem] xl:items-start">
						<div className="grid gap-4 min-w-0">
							{cardsError && (
								<StatePanel compact title="Unable to load cards" variant="error">
									{cardsError}
								</StatePanel>
							)}

							{!cardsError && (
								<CardGrid
									cards={cards.map((card, index) => toHistoryResultCard(card, index))}
									emptyDescription="This search has no evaluated cards to display yet."
									emptyTitle="No cards returned"
									label="Historical results"
									loading={loadingCards && cards.length === 0}
									loadingTitle="Loading historical cards"
								/>
							)}

							{cards.length < cardsTotal && (
								<Button
									className="w-fit"
									type="button"
									onClick={loadMoreCards}
									disabled={loadingCards}
								>
									Load more cards
								</Button>
							)}
						</div>

						<div className="xl:sticky xl:top-6">
							<StatsDisplay placeholder title="Deck statistics" />
						</div>
					</div>
				</Panel>
			)}
		</div>
	);
}
