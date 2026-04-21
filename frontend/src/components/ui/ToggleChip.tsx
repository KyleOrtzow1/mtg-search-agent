import type { ButtonHTMLAttributes, ReactNode } from 'react';
import { cx } from './cx';

interface ToggleChipProps extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'children'> {
	children: ReactNode;
	selected?: boolean;
}

export default function ToggleChip({
	children,
	className,
	selected = false,
	type = 'button',
	...props
}: ToggleChipProps) {
	return (
		<button
			aria-pressed={selected}
			className={cx(
				'rounded-full px-3 py-2 text-sm shadow-none',
				selected
					? 'border-primary bg-primary text-on-primary'
					: 'bg-surface-container-high text-on-surface-variant',
				className
			)}
			type={type}
			{...props}
		>
			{children}
		</button>
	);
}
