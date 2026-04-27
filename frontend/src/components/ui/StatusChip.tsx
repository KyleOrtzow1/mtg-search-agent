import type { HTMLAttributes, ReactNode } from 'react';
import { cx } from './cx';

interface StatusChipProps extends HTMLAttributes<HTMLSpanElement> {
	children: ReactNode;
	tone?: 'default' | 'muted' | 'accent' | 'success' | 'error';
}

const toneClasses = {
	default: 'text-on-surface',
	muted: 'text-on-surface-variant',
	accent: 'text-secondary',
	success: 'bg-green-500/15 text-green-300',
	error: 'text-error',
};

export default function StatusChip({
	children,
	className,
	tone = 'default',
	...props
}: StatusChipProps) {
	return (
		<span
			className={cx(
				'inline-flex items-center rounded-full bg-surface-container-high px-3 py-2 text-sm',
				toneClasses[tone],
				className
			)}
			{...props}
		>
			{children}
		</span>
	);
}
