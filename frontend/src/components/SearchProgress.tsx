import type { SearchState } from '../hooks/useSearch';
import StatsDisplay from './StatsDisplay';

type SearchProgressProps = Pick<
	SearchState,
	'status' | 'currentLoop' | 'currentQuery' | 'evalProgress' | 'stats' | 'error'
>;

export default function SearchProgress({
	status,
	currentLoop,
	currentQuery,
	evalProgress,
	stats,
	error,
}: SearchProgressProps) {
	return (
		<div className="grid gap-4 rounded-xl bg-surface-container-low p-4 shadow-ambient">
			<p className="text-xs font-semibold uppercase tracking-[0.12em] text-on-surface-variant">
				Search progress
			</p>
			<div className="flex flex-wrap gap-3 text-sm text-on-surface">
				<p className="rounded-full bg-surface-container-high px-3 py-2">Status: {status}</p>
				{currentLoop > 0 && (
					<p className="rounded-full bg-surface-container-high px-3 py-2">Loop: {currentLoop}</p>
				)}
				{evalProgress && (
					<p className="rounded-full bg-surface-container-high px-3 py-2">
						Evaluating: {evalProgress.evaluated} / {evalProgress.total}
					</p>
				)}
			</div>
			{currentQuery && (
				<p>
					Query: <code>{currentQuery}</code>
				</p>
			)}
			{error && <p className="text-error">Error: {error}</p>}
			{stats && <StatsDisplay stats={stats} />}
		</div>
	);
}
