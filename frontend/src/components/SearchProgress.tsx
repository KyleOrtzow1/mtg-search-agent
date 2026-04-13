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
		<div>
			<p>Status: {status}</p>
			{currentLoop > 0 && <p>Loop: {currentLoop}</p>}
			{currentQuery && (
				<p>
					Query: <code>{currentQuery}</code>
				</p>
			)}
			{evalProgress && (
				<p>
					Evaluating: {evalProgress.evaluated} / {evalProgress.total} cards
				</p>
			)}
			{error && <p>Error: {error}</p>}
			{stats && <StatsDisplay stats={stats} />}
		</div>
	);
}
