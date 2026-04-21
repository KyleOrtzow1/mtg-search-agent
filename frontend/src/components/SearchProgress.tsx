import type { SearchState } from '../hooks/useSearch';
import Panel from './ui/Panel';
import SectionHeader from './ui/SectionHeader';
import StatePanel from './ui/StatePanel';
import StatusChip from './ui/StatusChip';

type SearchProgressProps = Pick<
	SearchState,
	'status' | 'currentLoop' | 'currentQuery' | 'evalProgress' | 'error'
>;

export default function SearchProgress({
	status,
	currentLoop,
	currentQuery,
	evalProgress,
	error,
}: SearchProgressProps) {
	return (
		<Panel className="grid gap-4">
			<SectionHeader eyebrow="Live status" title="Search activity" titleAs="h3" />
			<div className="flex flex-wrap gap-3 text-sm text-on-surface">
				<StatusChip>Status: {status}</StatusChip>
				{currentLoop > 0 && <StatusChip>Loop: {currentLoop}</StatusChip>}
				{evalProgress && (
					<StatusChip>
						Evaluating: {evalProgress.evaluated} / {evalProgress.total}
					</StatusChip>
				)}
			</div>
			{currentQuery && (
				<p className="text-sm text-on-surface-variant">
					Query: <code>{currentQuery}</code>
				</p>
			)}
			{error && (
				<StatePanel compact title="Search error" variant="error">
					{error}
				</StatePanel>
			)}
		</Panel>
	);
}
