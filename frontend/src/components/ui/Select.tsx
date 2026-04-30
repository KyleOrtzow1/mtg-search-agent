import type { SelectHTMLAttributes } from 'react';
import { cx } from './cx';

interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
	hasError?: boolean;
}

export default function Select({ className, hasError = false, ...props }: SelectProps) {
	const invalid = hasError || props['aria-invalid'] === true || props['aria-invalid'] === 'true';

	return (
		<select
			aria-invalid={invalid || undefined}
			className={cx(
				'disabled:cursor-not-allowed disabled:opacity-55',
				invalid && 'border-error bg-surface-container-highest shadow-none',
				className
			)}
			{...props}
		/>
	);
}
