import type { EvalStats } from '../types/generated';

interface StatsDisplayProps {
	stats: EvalStats;
}

function formatDistribution(entries: Record<string, number>): string {
	const parts = Object.entries(entries).map(([label, count]) => `${label}: ${count}`);
	return parts.length > 0 ? parts.join(' · ') : '—';
}

export default function StatsDisplay({ stats }: StatsDisplayProps) {
	const items = [
		{ label: 'Total returned', value: String(stats.total_returned) },
		{ label: 'New evaluated', value: String(stats.new_cards_evaluated) },
		{ label: 'Cache hits', value: String(stats.cache_hit_count) },
		{
			label: 'Relevant',
			value: `${stats.relevant_count} (${(stats.relevant_percentage * 100).toFixed(1)}%)`,
		},
		{ label: 'Avg score (relevant)', value: stats.avg_score_relevant?.toFixed(2) ?? '—' },
		{ label: 'Avg score (top 10%)', value: stats.avg_score_top_10_pct?.toFixed(2) ?? '—' },
		{ label: 'Avg CMC (relevant)', value: stats.avg_cmc_relevant?.toFixed(2) ?? '—' },
		{
			label: 'Score distribution',
			value: formatDistribution(stats.score_distribution),
			fullWidth: true,
		},
		{
			label: 'Colors',
			value: formatDistribution(stats.color_distribution),
			fullWidth: true,
		},
		{
			label: 'Types',
			value: formatDistribution(stats.type_breakdown),
			fullWidth: true,
		},
	];

	return (
		<dl className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
			{items.map((item) => (
				<div
					key={item.label}
					className={`rounded-xl bg-surface-container-high p-4 ${item.fullWidth ? 'sm:col-span-2 xl:col-span-3' : ''}`}
				>
					<dt className="text-xs font-semibold uppercase tracking-[0.12em] text-on-surface-variant">
						{item.label}
					</dt>
					<dd className="mt-2 text-sm leading-6 text-on-surface">{item.value}</dd>
				</div>
			))}
		</dl>
	);
}
