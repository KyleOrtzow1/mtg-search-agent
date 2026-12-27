import { type ReactNode, useMemo, useState } from 'react';
import { useOpenCard } from '../hooks/useOpenCard';
import { cx } from '../lib/cx';
import type { ResultCardItem } from '../types/results';
import CardPreview from './CardPreview';
import CardView from './CardView';
import ResultsPictures from './ResultsPictures';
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

function SkeletonRows({ count }: { count: number }) {
	return (
		<div aria-hidden="true" className="skeleton">
			{Array.from({ length: count }, (_, index) => (
				// biome-ignore lint/suspicious/noArrayIndexKey: the rows are all alike
				<div key={index}>
					<span />
					<span />
					<span />
					<span />
					<span />
				</div>
			))}
		</div>
	);
}

interface ResultsWorkspaceProps {
	/** The cards that fit. */
	cards: ResultCardItem[];
	/** How many cards fit, in words. Left out when there is nothing to count. */
	title?: string;
	/** Links next to the count. */
	actions?: ReactNode;
	/** The lines under the count. */
	details?: ReactNode;
	/** Everything above the count. */
	banner?: ReactNode;
	/** Everything between the count and the cards. */
	children?: ReactNode;
	/** Everything below the cards. */
	footer?: ReactNode;
	typeBreakdown?: Record<string, number>;
	/** True while the search is still adding cards. */
	isSearching?: boolean;
	/** The last card found, shown on the right until the user chooses one. */
	latestFitId?: string | null;
}

/** The list of cards with the chosen card beside it, or one card opened large. */
export default function ResultsWorkspace({
	cards,
	title,
	actions,
	details,
	banner,
	children,
	footer,
	typeBreakdown = {},
	isSearching = false,
	latestFitId = null,
}: ResultsWorkspaceProps) {
	const [sort, setSort] = useState<ResultSort>({ field: 'score', reversed: false });
	const [layout, setLayout] = useState<'table' | 'pictures'>('table');
	const [chosenId, setChosenId] = useState<string | null>(null);
	const [pickedIds, setPickedIds] = useState<ReadonlySet<string>>(new Set());
	const [copyWord, setCopyWord] = useState('Copy as deck list');
	const { openId, openCard, showCard, closeCard } = useOpenCard();

	const sorted = useMemo(() => sortCards(cards, sort), [cards, sort]);
	const chosen = cards.find((card) => card.id === chosenId);
	const newest = isSearching ? cards.find((card) => card.id === latestFitId) : undefined;
	const selected = chosen ?? (isSearching ? undefined : sorted[0]);
	const shown = selected ?? newest;
	const hasCards = cards.length > 0;
	const hasSide = hasCards || isSearching;

	function pick(ids: ReadonlySet<string>) {
		setPickedIds(ids);
		setCopyWord('Copy as deck list');
	}

	function togglePick(id: string) {
		const next = new Set(pickedIds);
		if (!next.delete(id)) next.add(id);
		pick(next);
	}

	function open(id: string) {
		setChosenId(id);
		openCard(id);
	}

	function choose(id: string) {
		// Phones have no room for a card beside the list.
		if (window.matchMedia('(max-width: 800px)').matches) open(id);
		else setChosenId(id);
	}

	function show(id: string) {
		setChosenId(id);
		showCard(id);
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

	const opened = openId && cards.find((card) => card.id === openId);
	if (opened) {
		return (
			<CardView
				cards={sorted}
				card={opened}
				pickedIds={pickedIds}
				onClose={closeCard}
				onShow={show}
				onTogglePick={togglePick}
			/>
		);
	}

	const list = {
		cards: sorted,
		newestId: newest?.id ?? null,
		pickedIds,
		selectedId: selected?.id ?? null,
		onTogglePick: togglePick,
	};
	return (
		<div className={cx('workspace', !hasSide && 'workspace-wide')}>
			<main className="workspace-main">
				{banner}
				{(title || details) && (
					<div className="results-head">
						{title && (
							<div className="results-count">
								<b aria-live="polite">{title}</b>
								<fieldset className="layout-switch">
									<legend className="sr-only">Show cards as</legend>
									{(['table', 'pictures'] as const).map((option) => (
										<button
											aria-pressed={layout === option}
											key={option}
											type="button"
											onClick={() => setLayout(option)}
										>
											{option === 'table' ? 'Table' : 'Pictures'}
										</button>
									))}
								</fieldset>
								{actions}
							</div>
						)}
						{details}
					</div>
				)}
				{children}
				{hasCards && layout === 'table' && (
					<ResultsTable {...list} sort={sort} onSelect={choose} onSort={setSort} />
				)}
				{hasCards && layout === 'pictures' && <ResultsPictures {...list} onOpen={open} />}
				{isSearching && <SkeletonRows count={Math.max(1, 3 - Math.floor(cards.length / 4))} />}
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
			{hasSide && (
				<aside aria-label="Selected card" className="workspace-card">
					{isSearching && !selected && newest && <h2>Just found</h2>}
					{shown ? (
						<CardPreview card={shown} key={shown.id} onOpen={() => open(shown.id)} />
					) : (
						<div className="preview">
							<div aria-hidden="true" className="card-blank" />
							<p className="muted">The first card that fits shows here.</p>
						</div>
					)}
					<TypeMix types={typeBreakdown} />
				</aside>
			)}
		</div>
	);
}
