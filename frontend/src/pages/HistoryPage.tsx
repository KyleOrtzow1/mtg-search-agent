import { useEffect, useState } from 'react';
import { apiClient } from '../api/client';
import CardGrid from '../components/CardGrid';
import PageHeader from '../components/PageHeader';
import type { CardResult, SearchResultItem, SearchSessionSummary } from '../types/generated';
import type { PaginatedResponse } from '../types/utils';

const CARDS_PAGE_SIZE = 50;

function toCardResult(item: SearchResultItem): CardResult {
	return {
		id: item.card_id,
		name: item.name,
		mana_cost: item.mana_cost,
		type_line: item.type_line,
		oracle_text: item.oracle_text,
		colors: item.colors,
		color_identity: item.color_identity,
		cmc: item.cmc,
		image_uris: item.image_uris ?? undefined,
		card_faces: item.card_faces ?? undefined,
		power_score: item.power_score,
		relevant: item.relevant,
		reasoning: item.reasoning,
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

	useEffect(() => {
		setLoadingHistory(true);
		apiClient
			.get<PaginatedResponse<SearchSessionSummary>>(
				`/api/search/history?limit=20&offset=${historyOffset}`
			)
			.then((data) => {
				setSessions((prev) => (historyOffset === 0 ? data.items : [...prev, ...data.items]));
				setHistoryTotal(data.total);
			})
			.catch(() => setSessions([]))
			.finally(() => setLoadingHistory(false));
	}, [historyOffset]);

	function handleSelect(summary: SearchSessionSummary) {
		setSelected(summary);
		setCards([]);
		setCardsOffset(0);
		setLoadingCards(true);
		apiClient
			.get<PaginatedResponse<SearchResultItem>>(
				`/api/search/${summary.id}/cards?sort=power_score&order=desc&limit=${CARDS_PAGE_SIZE}&offset=0`
			)
			.then((data) => {
				setCards(data.items);
				setCardsTotal(data.total);
			})
			.catch(() => setCards([]))
			.finally(() => setLoadingCards(false));
	}

	function loadMoreCards() {
		if (!selected) return;
		const nextOffset = cardsOffset + CARDS_PAGE_SIZE;
		setLoadingCards(true);
		apiClient
			.get<PaginatedResponse<SearchResultItem>>(
				`/api/search/${selected.id}/cards?sort=power_score&order=desc&limit=${CARDS_PAGE_SIZE}&offset=${nextOffset}`
			)
			.then((data) => {
				setCards((prev) => [...prev, ...data.items]);
				setCardsTotal(data.total);
				setCardsOffset(nextOffset);
			})
			.catch(() => {})
			.finally(() => setLoadingCards(false));
	}

	return (
		<div className="grid gap-6">
			<PageHeader
				eyebrow="History"
				title="Search history"
				description="Review previous searches, reopen their card pools, and continue learning from past runs."
			/>

			{loadingHistory ? (
				<p className="rounded-xl bg-surface-container-high p-4 shadow-ambient">
					Loading history...
				</p>
			) : (
				<section className="grid gap-4 rounded-xl bg-surface-container-high p-4 shadow-ambient">
					<div className="grid gap-2">
						<h2>Recent sessions</h2>
						<p className="text-sm text-on-surface-variant">
							Review previous searches and reopen their evaluated cards.
						</p>
					</div>
					{sessions.length === 0 && <p>No searches yet.</p>}
					{sessions.length > 0 && (
						<ul className="grid gap-3">
							{sessions.map((s) => (
								<li key={s.id}>
									<button
										className="w-full justify-start text-left"
										type="button"
										onClick={() => handleSelect(s)}
									>
										{s.query_text} — {s.status} — {new Date(s.created_at).toLocaleString()} (
										{s.loops_completed} loops, {s.total_cards_evaluated} cards evaluated)
									</button>
								</li>
							))}
						</ul>
					)}

					{historyTotal > sessions.length + historyOffset && (
						<button
							className="w-fit"
							type="button"
							onClick={() => setHistoryOffset((prev) => prev + 20)}
							disabled={loadingHistory}
						>
							Load more sessions
						</button>
					)}
				</section>
			)}

			{selected && (
				<section className="grid gap-4 rounded-xl bg-surface-container-high p-4 shadow-ambient">
					<div className="grid gap-2">
						<h3>{selected.query_text}</h3>
						<p>
							Status: {selected.status} | Loops: {selected.loops_completed} | Cards evaluated:{' '}
							{selected.total_cards_evaluated}
						</p>
					</div>

					{loadingCards && <p>Loading cards...</p>}

					{cards.length > 0 && (
						<>
							<p>
								Showing {cards.length} of {cardsTotal} cards
							</p>
							<CardGrid cards={cards.map(toCardResult)} />
							{cards.length < cardsTotal && (
								<button
									className="w-fit"
									type="button"
									onClick={loadMoreCards}
									disabled={loadingCards}
								>
									Load more cards
								</button>
							)}
						</>
					)}
				</section>
			)}
		</div>
	);
}
