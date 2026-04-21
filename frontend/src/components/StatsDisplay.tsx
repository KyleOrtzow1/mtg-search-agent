import type { EvalStats } from '../types/generated';
import { cx } from './ui/cx';

interface StatsDisplayProps {
	stats?: EvalStats | null;
	loading?: boolean;
	placeholder?: boolean;
	title?: string;
}

interface DistributionItem {
	label: string;
	value: number;
	width: number;
	colorClass: string;
}

const MOCK_SCORE_DISTRIBUTION: Record<string, number> = { '1-3': 6, '4-6': 14, '7-10': 9 };
const MOCK_COLOR_DISTRIBUTION: Record<string, number> = { U: 12, B: 9, R: 4, C: 3 };
const MOCK_TYPE_BREAKDOWN: Record<string, number> = {
	Creatures: 18,
	Instants: 10,
	Sorceries: 7,
	Artifacts: 4,
};
const SUMMARY_SKELETON_KEYS = ['cards', 'relevant', 'score', 'cmc'] as const;
const BAR_SKELETON_HEIGHTS = [50, 65, 80] as const;
const LEGEND_SKELETON_KEYS = ['a', 'b', 'c', 'd'] as const;

function buildDistribution(entries: Record<string, number>, palette: string[]): DistributionItem[] {
	const total = Object.values(entries).reduce((sum, value) => sum + value, 0);

	return Object.entries(entries)
		.filter(([, value]) => value > 0)
		.sort((left, right) => right[1] - left[1])
		.map(([label, value], index) => ({
			label,
			value,
			width: total > 0 ? (value / total) * 100 : 0,
			colorClass: palette[index % palette.length] ?? 'bg-primary',
		}));
}

function SkeletonRow() {
	return <div className="h-3 animate-pulse rounded-full bg-surface-container-high" />;
}

function LoadingStats({ title }: { title: string }) {
	return (
		<div className="grid gap-6 rounded-[1.5rem] bg-surface-container-low p-5 shadow-ambient">
			<div className="grid gap-3">
				<p className="text-xs font-semibold uppercase tracking-[0.16em] text-secondary">{title}</p>
				<div className="h-6 w-1/2 animate-pulse rounded bg-surface-container-high" />
			</div>
			<div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-1">
				{SUMMARY_SKELETON_KEYS.map((key) => (
					<div className="rounded-xl bg-surface-container-high p-4" key={key}>
						<div className="h-3 w-1/3 animate-pulse rounded bg-surface-container-highest" />
						<div className="mt-3 h-5 w-2/3 animate-pulse rounded bg-surface-container-highest" />
					</div>
				))}
			</div>
			<div className="grid gap-3 rounded-xl bg-surface-container-high p-4">
				<div className="h-3 w-1/3 animate-pulse rounded bg-surface-container-highest" />
				<div className="flex h-16 items-end gap-2">
					{BAR_SKELETON_HEIGHTS.map((height) => (
						<div
							className="flex-1 animate-pulse rounded-t-sm bg-surface-container-highest"
							key={height}
							style={{ height: `${height}%` }}
						/>
					))}
				</div>
			</div>
			<div className="grid gap-3 rounded-xl bg-surface-container-high p-4">
				<div className="h-3 w-1/3 animate-pulse rounded bg-surface-container-highest" />
				<div className="h-3 overflow-hidden rounded-full bg-surface-container-highest">
					<div className="h-full w-3/5 animate-pulse rounded-full bg-secondary/35" />
				</div>
				<div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-1">
					{LEGEND_SKELETON_KEYS.map((key) => (
						<SkeletonRow key={key} />
					))}
				</div>
			</div>
		</div>
	);
}

function DistributionSection({
	items,
	title,
	showLegend = true,
}: {
	items: DistributionItem[];
	title: string;
	showLegend?: boolean;
}) {
	return (
		<section className="grid gap-4 rounded-xl bg-surface-container-high p-4">
			<p className="text-xs font-semibold uppercase tracking-[0.14em] text-on-surface-variant">
				{title}
			</p>
			<div className="flex h-3 overflow-hidden rounded-full bg-surface-container-highest">
				{items.length === 0 && <div className="h-full w-full bg-surface-container-highest" />}
				{items.map((item) => (
					<div
						className={cx('h-full', item.colorClass)}
						key={item.label}
						style={{ width: `${item.width}%` }}
						title={`${item.label}: ${item.value}`}
					/>
				))}
			</div>

			{showLegend && (
				<div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-1">
					{items.length === 0 && (
						<p className="text-sm text-on-surface-variant">No distribution data yet.</p>
					)}
					{items.map((item) => (
						<div className="flex items-center justify-between gap-3 text-sm" key={item.label}>
							<div className="flex items-center gap-2">
								<span className={cx('h-2.5 w-2.5 rounded-full', item.colorClass)} />
								<span className="text-on-surface-variant">{item.label}</span>
							</div>
							<span className="font-semibold text-on-surface">{item.value}</span>
						</div>
					))}
				</div>
			)}
		</section>
	);
}

export default function StatsDisplay({
	stats,
	loading = false,
	placeholder = false,
	title = 'Deck statistics',
}: StatsDisplayProps) {
	if (loading) return <LoadingStats title={title} />;

	const source = placeholder
		? {
				total_returned: 28,
				new_cards_evaluated: 28,
				cache_hit_count: 0,
				relevant_count: 17,
				relevant_percentage: 17 / 28,
				avg_score_relevant: 8.2,
				avg_score_top_10_pct: 9.4,
				avg_cmc_relevant: 2.7,
				score_distribution: MOCK_SCORE_DISTRIBUTION,
				color_distribution: MOCK_COLOR_DISTRIBUTION,
				type_breakdown: MOCK_TYPE_BREAKDOWN,
			}
		: stats;

	if (!source) {
		return (
			<div className="grid gap-6 rounded-[1.5rem] bg-surface-container-low p-5 shadow-ambient">
				<div className="grid gap-3">
					<p className="text-xs font-semibold uppercase tracking-[0.16em] text-secondary">
						{title}
					</p>
					<h3 className="font-display text-2xl font-semibold text-on-surface">Awaiting stats</h3>
					<p className="text-sm text-on-surface-variant">
						Run a search loop to populate the sidebar with live evaluation data.
					</p>
				</div>
			</div>
		);
	}

	const scoreItems = buildDistribution(source.score_distribution, [
		'bg-primary/25',
		'bg-primary/55',
		'bg-primary',
	]);
	const colorItems = buildDistribution(source.color_distribution, [
		'bg-secondary',
		'bg-primary',
		'bg-tertiary',
		'bg-surface-container-highest',
		'bg-secondary/55',
		'bg-primary/45',
	]);
	const typeItems = buildDistribution(source.type_breakdown, [
		'bg-secondary',
		'bg-primary',
		'bg-tertiary',
		'bg-secondary/50',
	]);

	return (
		<div className="grid gap-6 rounded-[1.5rem] bg-surface-container-low p-5 shadow-ambient">
			<div className="grid gap-2">
				<p className="text-xs font-semibold uppercase tracking-[0.16em] text-secondary">{title}</p>
				<h3 className="font-display text-2xl font-semibold text-on-surface">
					{placeholder ? 'Historical preview' : 'Search totals'}
				</h3>
				<p className="text-sm text-on-surface-variant">
					{placeholder
						? 'This mock preserves the final layout until historical deck stats are exposed by the API.'
						: 'Live metrics accumulate across every loop so the sidebar reflects the full search as it evolves.'}
				</p>
			</div>

			<div className="rounded-xl bg-surface-container-high p-4">
				<p className="text-xs font-semibold uppercase tracking-[0.14em] text-on-surface-variant">
					Cards returned
				</p>
				<p className="mt-2 font-display text-2xl font-semibold text-on-surface">
					{source.total_returned}
				</p>
				<p className="mt-2 text-sm text-on-surface-variant">
					{source.new_cards_evaluated} newly evaluated · {source.cache_hit_count} cache hits
				</p>
			</div>

			<DistributionSection items={scoreItems} title="Score distribution" />
			<DistributionSection items={colorItems} title="Color distribution" />

			<section className="grid gap-4 rounded-xl bg-surface-container-high p-4">
				<p className="text-xs font-semibold uppercase tracking-[0.14em] text-on-surface-variant">
					Card types
				</p>
				{typeItems.length === 0 && (
					<p className="text-sm text-on-surface-variant">No type data yet.</p>
				)}
				<div className="grid gap-4">
					{typeItems.map((item) => (
						<div className="grid gap-2" key={item.label}>
							<div className="flex items-center justify-between gap-3 text-sm">
								<span className="text-on-surface-variant">{item.label}</span>
								<span className="font-semibold text-on-surface">{item.value}</span>
							</div>
							<div className="h-2 overflow-hidden rounded-full bg-surface-container-highest">
								<div
									className={cx('h-full rounded-full', item.colorClass)}
									style={{ width: `${item.width}%` }}
								/>
							</div>
						</div>
					))}
				</div>
			</section>
		</div>
	);
}
