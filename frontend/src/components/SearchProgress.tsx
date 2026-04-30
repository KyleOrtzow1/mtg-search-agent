import StatePanel from './ui/StatePanel';
import StatusChip from './ui/StatusChip';
import { cx } from './ui/cx';

export type SearchProgressPhase = 'generating' | 'searching' | 'evaluating';
export type SearchProgressStatus = 'connecting' | 'searching' | 'complete' | 'cancelled' | 'error';

interface SearchProgressProps {
	status: SearchProgressStatus;
	currentLoop: number;
	maxLoops: number;
	phase: SearchProgressPhase | null;
	error: string | null;
}

const statusMeta = {
	connecting: { label: 'Connecting', tone: 'accent' as const },
	searching: { label: 'Searching', tone: 'accent' as const },
	complete: { label: 'Complete', tone: 'success' as const },
	cancelled: { label: 'Cancelled', tone: 'muted' as const },
	error: { label: 'Error', tone: 'error' as const },
};

const phaseLabel: Record<SearchProgressPhase, string> = {
	generating: 'Generating',
	searching: 'Searching',
	evaluating: 'Evaluating',
};

function Spinner() {
	return (
		<span
			aria-hidden="true"
			className="inline-block h-3.5 w-3.5 animate-spin rounded-full border-[1.5px] border-green-400/30 border-t-green-400"
		/>
	);
}

export default function SearchProgress({
	status,
	currentLoop,
	maxLoops,
	phase,
	error,
}: SearchProgressProps) {
	const meta = statusMeta[status];
	const isActive = status === 'connecting' || status === 'searching';
	const dotCount = Math.max(1, maxLoops);
	const fillPercent =
		dotCount > 1 ? Math.min(100, Math.max(0, ((currentLoop - 1) / (dotCount - 1)) * 100)) : 0;
	const activeLabel = phase ? phaseLabel[phase] : status === 'connecting' ? 'Connecting' : null;

	return (
		<section
			aria-live={status === 'error' ? undefined : 'polite'}
			className="grid gap-3 border-t border-outline-variant/20 pt-4"
			role={status === 'error' ? undefined : 'status'}
		>
			<div className="flex items-center gap-4">
				{/* Left: spinner + active phase label */}
				<div className="flex w-28 shrink-0 items-center gap-2">
					{isActive && (
						<>
							<Spinner />
							<span className="text-xs font-semibold uppercase tracking-[0.14em] text-on-surface">
								{activeLabel}
							</span>
						</>
					)}
				</div>

				{/* Middle: dot track spread evenly across full width */}
				<div className="relative flex h-3 min-w-0 flex-1 items-center">
					<div className="absolute inset-x-0 top-1/2 h-px -translate-y-1/2 bg-outline-variant/30" />
					<div
						className="absolute left-0 top-1/2 h-px -translate-y-1/2 bg-primary/70 transition-[width] duration-700 ease-out"
						style={{ width: `${fillPercent}%` }}
					/>
					<div className="relative flex w-full justify-between">
						{Array.from({ length: dotCount }, (_, i) => {
							const loopNum = i + 1;
							const isPast = loopNum < currentLoop;
							const isCurrent = loopNum === currentLoop && currentLoop > 0;
							const isFuture = loopNum > currentLoop;
							const isCurrentActive = isCurrent && isActive;
							const isCurrentDone = isCurrent && !isActive;

							return (
								<span
									key={`loop-${loopNum}`}
									className="relative flex h-3 w-3 items-center justify-center"
								>
									{isCurrentActive && (
										<span className="absolute inline-flex h-3 w-3 animate-ping rounded-full bg-green-400 opacity-50" />
									)}
									<span
										className={cx(
											'relative inline-flex h-3 w-3 rounded-full border transition-colors duration-500',
											isPast && 'border-primary bg-primary',
											isCurrentActive && 'border-green-400 bg-green-400',
											isCurrentDone && 'border-primary bg-primary',
											isFuture && 'border-outline-variant/50 bg-surface-container'
										)}
									/>
								</span>
							);
						})}
					</div>
				</div>

				{/* Right: status chip */}
				<div className="shrink-0">
					<StatusChip tone={meta.tone}>{meta.label}</StatusChip>
				</div>
			</div>

			{error && (
				<StatePanel compact title="Search error" variant="error">
					{error}
				</StatePanel>
			)}
		</section>
	);
}
