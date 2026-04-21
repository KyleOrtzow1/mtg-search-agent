import type { HTMLAttributes, ReactNode } from 'react';
import { cx } from './cx';

interface StatBlockProps extends HTMLAttributes<HTMLDivElement> {
	label: ReactNode;
	value: ReactNode;
}

export default function StatBlock({ className, label, value, ...props }: StatBlockProps) {
	return (
		<div className={cx('rounded-xl bg-surface-container-high p-4', className)} {...props}>
			<dt className="text-xs font-semibold uppercase tracking-[0.12em] text-on-surface-variant">
				{label}
			</dt>
			<dd className="mt-2 text-sm leading-6 text-on-surface">{value}</dd>
		</div>
	);
}
