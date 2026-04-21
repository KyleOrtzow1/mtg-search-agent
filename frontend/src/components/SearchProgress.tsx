import type { SearchState } from '../hooks/useSearch';
import StatsDisplay from './StatsDisplay';
import StatePanel from './ui/StatePanel';
import StatusChip from './ui/StatusChip';
import { cx } from './ui/cx';

type SearchProgressProps = Pick<
	SearchState,
	'submittedQuery' | 'currentLoop' | 'currentQuery' | 'evalProgress' | 'stats' | 'error'
> & {
	status: Exclude<SearchState['status'], 'idle'>;
};

const statusMeta = {
	connecting: {
		label: 'Connecting',
		title: 'Opening the live search channel',
		description: 'Preparing your workspace and syncing the first query with the backend.',
		tone: 'accent' as const,
	},
	searching: {
		label: 'Searching',
		title: 'Evaluating card candidates',
		description: 'Loop updates, generated queries, and evaluation counts will stream here live.',
		tone: 'accent' as const,
	},
	complete: {
		label: 'Complete',
		title: 'Search finished successfully',
		description: 'The live run has ended and the best matching cards are now available below.',
		tone: 'default' as const,
	},
	cancelled: {
		label: 'Cancelled',
		title: 'Search cancelled',
		description:
			'The active run was stopped before it completed. Filters remain saved for the next run.',
		tone: 'muted' as const,
	},
	error: {
		label: 'Error',
		title: 'Search stopped with an error',
		description:
			'The live run could not complete. Review the error below, then adjust the query and retry.',
		tone: 'error' as const,
	},
};

export default function SearchProgress({
	status,
	submittedQuery,
	currentLoop,
	currentQuery,
	evalProgress,
	stats,
	error,
}: SearchProgressProps) {
	const meta = statusMeta[status];
	const total = evalProgress?.total ?? 0;
	const evaluated = evalProgress?.evaluated ?? 0;
	const progress = total > 0 ? Math.min(100, Math.round((evaluated / total) * 100)) : 0;
	const role = status === 'error' ? undefined : 'status';
	const live = status === 'error' ? undefined : 'polite';

	return (
		<section
			aria-live={live}
			className="grid gap-5 border-t border-outline-variant/20 pt-6"
			role={role}
		>
			<div className="flex flex-wrap items-start justify-between gap-4">
				<div className="grid gap-3">
					<div className="flex flex-wrap gap-2">
						<StatusChip tone={meta.tone}>{meta.label}</StatusChip>
						{currentLoop > 0 && <StatusChip tone="muted">Loop {currentLoop}</StatusChip>}
						{evalProgress && (
							<StatusChip tone="accent">
								{evaluated} / {total} evaluated
							</StatusChip>
						)}
					</div>
					<div className="grid gap-2">
						<h2 className="text-xl font-semibold tracking-[-0.02em]">{meta.title}</h2>
						<p className="max-w-3xl text-sm text-on-surface-variant">{meta.description}</p>
					</div>
				</div>

				<div className="rounded-full border border-outline-variant/20 bg-surface-container px-3 py-2 text-xs font-semibold uppercase tracking-[0.14em] text-on-surface-variant">
					Live status
				</div>
			</div>

			<div className="grid gap-3 md:grid-cols-2">
				{submittedQuery && (
					<div className="grid gap-2 rounded-[1.25rem] bg-surface-container p-4">
						<p className="text-xs font-semibold uppercase tracking-[0.14em] text-on-surface-variant">
							Submitted query
						</p>
						<p className="text-sm leading-6 text-on-surface">{submittedQuery}</p>
					</div>
				)}

				{currentQuery && (
					<div className="grid gap-2 rounded-[1.25rem] bg-surface-container p-4">
						<p className="text-xs font-semibold uppercase tracking-[0.14em] text-on-surface-variant">
							Generated query
						</p>
						<p className="break-words font-mono text-sm leading-6 text-secondary">{currentQuery}</p>
					</div>
				)}
			</div>

			{evalProgress && (
				<div className="grid gap-3 rounded-[1.25rem] bg-surface-container p-4">
					<div className="flex flex-wrap items-center justify-between gap-3">
						<p className="text-sm font-semibold text-on-surface">Evaluation progress</p>
						<p className="text-xs uppercase tracking-[0.14em] text-on-surface-variant">
							{progress}% complete
						</p>
					</div>
					<div className="h-2 overflow-hidden rounded-full bg-surface-container-highest">
						<div
							aria-hidden="true"
							className={cx(
								'h-full rounded-full bg-[linear-gradient(90deg,_rgb(208_149_255_/_0.85),_rgb(0_244_254_/_0.95))] transition-[width] duration-300',
								progress === 0 && 'min-w-0'
							)}
							style={{ width: `${progress}%` }}
						/>
					</div>
				</div>
			)}

			{error && (
				<StatePanel compact title="Search error" variant="error">
					{error}
				</StatePanel>
			)}
			{stats && (
				<div className="grid gap-3">
					<p className="text-xs font-semibold uppercase tracking-[0.14em] text-on-surface-variant">
						Evaluation summary
					</p>
					<StatsDisplay stats={stats} />
				</div>
			)}
		</section>
	);
}
