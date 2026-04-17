import type { EvalStats } from '../types/generated';

interface StatsDisplayProps {
	stats: EvalStats;
}

export default function StatsDisplay({ stats }: StatsDisplayProps) {
	return (
		<dl>
			<dt>Total returned</dt>
			<dd>{stats.total_returned}</dd>

			<dt>New evaluated</dt>
			<dd>{stats.new_cards_evaluated}</dd>

			<dt>Cache hits</dt>
			<dd>{stats.cache_hit_count}</dd>

			<dt>Relevant</dt>
			<dd>
				{stats.relevant_count} ({(stats.relevant_percentage * 100).toFixed(1)}%)
			</dd>

			<dt>Avg score (relevant)</dt>
			<dd>{stats.avg_score_relevant?.toFixed(2) ?? '—'}</dd>

			<dt>Avg score (top 10%)</dt>
			<dd>{stats.avg_score_top_10_pct?.toFixed(2) ?? '—'}</dd>

			<dt>Avg CMC (relevant)</dt>
			<dd>{stats.avg_cmc_relevant?.toFixed(2) ?? '—'}</dd>

			<dt>Score distribution</dt>
			<dd>
				{Object.entries(stats.score_distribution).map(([range, count]) => (
					<span key={range}>
						{range}: {count}{' '}
					</span>
				))}
			</dd>

			<dt>Colors</dt>
			<dd>
				{Object.entries(stats.color_distribution).map(([color, count]) => (
					<span key={color}>
						{color}: {count}{' '}
					</span>
				))}
			</dd>

			<dt>Types</dt>
			<dd>
				{Object.entries(stats.type_breakdown).map(([type, count]) => (
					<span key={type}>
						{type}: {count}{' '}
					</span>
				))}
			</dd>
		</dl>
	);
}
