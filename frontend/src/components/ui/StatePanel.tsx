import type { HTMLAttributes, ReactNode } from 'react';
import { cx } from './cx';

interface StatePanelProps extends Omit<HTMLAttributes<HTMLDivElement>, 'title'> {
	children: ReactNode;
	compact?: boolean;
	title?: ReactNode;
	variant?: 'loading' | 'empty' | 'error';
}

const containerClasses = {
	loading: 'bg-surface-container-high text-on-surface-variant',
	empty: 'bg-surface-container-high text-on-surface-variant',
	error: 'border border-error bg-surface-container-high text-error',
};

export default function StatePanel({
	children,
	className,
	compact = false,
	title,
	variant = 'empty',
	...props
}: StatePanelProps) {
	const role = variant === 'error' ? 'alert' : variant === 'loading' ? 'status' : undefined;
	const titleClass = variant === 'error' ? 'text-error' : 'text-on-surface';

	return (
		<div
			aria-live={variant === 'error' ? 'assertive' : variant === 'loading' ? 'polite' : undefined}
			className={cx(
				'grid gap-2 rounded-xl',
				compact ? 'p-3' : 'p-4',
				containerClasses[variant],
				className
			)}
			role={role}
			{...props}
		>
			{title && <p className={cx('text-sm font-semibold', titleClass)}>{title}</p>}
			<div className="text-sm leading-6">{children}</div>
		</div>
	);
}
