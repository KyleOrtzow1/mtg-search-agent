import { artUrl, manaCost } from '../lib/cards';
import { cx } from '../lib/cx';
import type { ResultCardItem, ResultSortField } from '../types/results';
import ManaText from './ManaText';

export interface ResultSort {
	field: ResultSortField;
	reversed: boolean;
}

const COLUMNS: Array<{ field: ResultSortField; label: string }> = [
	{ field: 'score', label: 'Score' },
	{ field: 'name', label: 'Name' },
	{ field: 'cost', label: 'Cost' },
];

/** Best score first, names from A, cheapest first. Ties keep the order the cards arrived in. */
export function sortCards(cards: ResultCardItem[], sort: ResultSort): ResultCardItem[] {
	const direction = sort.reversed ? -1 : 1;
	const byScore = (a: ResultCardItem, b: ResultCardItem) =>
		(b.power_score ?? 0) - (a.power_score ?? 0);
	return [...cards].sort((a, b) => {
		let order: number;
		if (sort.field === 'name') order = a.name.localeCompare(b.name);
		else if (sort.field === 'cost') order = a.cmc - b.cmc;
		else order = byScore(a, b);
		return order * direction || byScore(a, b) || a.insertionIndex - b.insertionIndex;
	});
}

/** Finds a card's button again after a visit to its own page. */
export function cardButtonId(cardId: string): string {
	return `open-${cardId}`;
}

interface ResultsTableProps {
	cards: ResultCardItem[];
	/** The card to draw the eye to, because it was just found. */
	newestId: string | null;
	selectedId: string | null;
	pickedIds: ReadonlySet<string>;
	sort: ResultSort;
	onSelect: (id: string) => void;
	onTogglePick: (id: string) => void;
	onSort: (sort: ResultSort) => void;
}

export default function ResultsTable({
	cards,
	newestId,
	selectedId,
	pickedIds,
	sort,
	onSelect,
	onTogglePick,
	onSort,
}: ResultsTableProps) {
	return (
		<table className="results">
			<thead>
				<tr>
					<th className="results-pick" scope="col">
						<span className="sr-only">Pick</span>
					</th>
					{COLUMNS.map(({ field, label }) => {
						const isSorted = sort.field === field;
						// Scores start high to low, names and costs low to high.
						const isAscending = (field === 'score') === sort.reversed;
						return (
							<th
								aria-sort={isSorted ? (isAscending ? 'ascending' : 'descending') : undefined}
								className={`results-${field}`}
								key={field}
								scope="col"
							>
								<button
									className={cx(isSorted && 'is-sorted')}
									type="button"
									onClick={() => onSort({ field, reversed: isSorted && !sort.reversed })}
								>
									{label}
									{isSorted && <span aria-hidden="true">{isAscending ? ' ↑' : ' ↓'}</span>}
								</button>
							</th>
						);
					})}
					<th className="results-why" scope="col">
						Why it fits
					</th>
				</tr>
			</thead>
			<tbody>
				{cards.map((card) => {
					const isSelected = card.id === selectedId;
					const art = artUrl(card);
					const score = card.power_score ?? 0;
					return (
						<tr
							className={cx(isSelected && 'is-selected', card.id === newestId && 'is-new')}
							key={card.id}
						>
							<td className="results-pick">
								<input
									aria-label={`Pick ${card.name}`}
									checked={pickedIds.has(card.id)}
									type="checkbox"
									onChange={() => onTogglePick(card.id)}
								/>
							</td>
							<td className="results-score">
								<span className="score">{score}</span>
								<span aria-hidden="true" className="score-bar">
									<span style={{ width: `${score * 10}%` }} />
								</span>
							</td>
							<td className="results-name">
								<button
									aria-pressed={isSelected}
									id={cardButtonId(card.id)}
									type="button"
									onClick={() => onSelect(card.id)}
								>
									{art ? (
										<img alt="" loading="lazy" src={art} />
									) : (
										<span aria-hidden="true" className="no-art" />
									)}
									<span>{card.name}</span>
								</button>
							</td>
							<td className="results-cost">
								<span className="mana-cost">
									<ManaText text={manaCost(card)} />
								</span>
							</td>
							<td className="results-why">{card.reasoning}</td>
						</tr>
					);
				})}
			</tbody>
		</table>
	);
}
