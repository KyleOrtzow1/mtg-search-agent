import { type ReactNode, useMemo, useState } from 'react';
import type { FilterState } from '../types/generated';
import type { ResultCardItem } from '../types/results';
import CardPreview from './CardPreview';
import FilterRail from './FilterRail';
import ResultsTable, { type ResultSort, sortCards } from './ResultsTable';

const TYPE_PLURALS: Record<string, string> = { Sorcery: 'Sorceries' };

function TypeMix({ types }: { types: Record<string, number> }) {
	const rows = Object.entries(types)
		.filter(([, count]) => count > 0)
		.sort((a, b) => b[1] - a[1]);
	const most = rows[0]?.[1];
	if (!most) return null;
	return (
		<section className="type-mix">
			<h2>Card types found</h2>
			<dl>
				{rows.map(([type, count]) => (
					<div key={type}>
						<dt>{TYPE_PLURALS[type] ?? `${type}s`}</dt>
						<dd>
							<span aria-hidden="true" className="type-mix-bar">
								<span style={{ width: `${(count / most) * 100}%` }} />
							</span>
							{count}
						</dd>
					</div>
				))}
			</dl>
		</section>
	);
}

interface ResultsWorkspaceProps {
	filters: FilterState;
	onFiltersChange: (filters: FilterState) => void;
	/** The cards that fit. */
	cards: ResultCardItem[];
	typeBreakdown?: Record<string, number>;
	/** Selects the top card by itself, for a search that is not still adding cards. */
	isSettled: boolean;
	/** Everything above the table. */
	children: ReactNode;
	/** Everything below it. */
	footer?: ReactNode;
}

/** Filters, the table of cards, and the chosen card, side by side. */
export default function ResultsWorkspace({
	filters,
	onFiltersChange,
	cards,
	typeBreakdown = {},
	isSettled,
	children,
	footer,
}: ResultsWorkspaceProps) {
	const [sort, setSort] = useState<ResultSort>({ field: 'score', reversed: false });
	const [chosenId, setChosenId] = useState<string | null>(null);
	const [pickedIds, setPickedIds] = useState<ReadonlySet<string>>(new Set());
	const [copyWord, setCopyWord] = useState('Copy as deck list');

	const sorted = useMemo(() => sortCards(cards, sort), [cards, sort]);
	const selected =
		cards.find((card) => card.id === chosenId) ?? (isSettled ? (sorted[0] ?? null) : null);

	function pick(ids: ReadonlySet<string>) {
		setPickedIds(ids);
		setCopyWord('Copy as deck list');
	}

	function togglePick(id: string) {
		const next = new Set(pickedIds);
		if (!next.delete(id)) next.add(id);
		pick(next);
	}

	async function copyDeckList() {
		const lines = sorted.filter((card) => pickedIds.has(card.id)).map((card) => `1 ${card.name}`);
		try {
			await navigator.clipboard.writeText(lines.join('\n'));
			setCopyWord('Copied');
		} catch {
			setCopyWord('Could not copy');
		}
	}

	return (
		<div className={cards.length > 0 ? 'workspace' : 'workspace workspace-wide'}>
			<FilterRail filters={filters} onChange={onFiltersChange} />
			<main className="workspace-main">
				{children}
				{cards.length > 0 && (
					<ResultsTable
						cards={sorted}
						pickedIds={pickedIds}
						selectedId={selected?.id ?? null}
						sort={sort}
						onSelect={setChosenId}
						onSort={setSort}
						onTogglePick={togglePick}
					/>
				)}
				{footer}
				{pickedIds.size > 0 && (
					<div className="picked-bar">
						<span>{pickedIds.size} picked</span>
						<button className="picked-clear" type="button" onClick={() => pick(new Set())}>
							Clear
						</button>
						<button type="button" onClick={copyDeckList}>
							{copyWord}
						</button>
					</div>
				)}
			</main>
			{cards.length > 0 && (
				<aside aria-label="Selected card" className="workspace-card">
					{selected && <CardPreview card={selected} key={selected.id} showReason />}
					<TypeMix types={typeBreakdown} />
				</aside>
			)}
		</div>
	);
}
