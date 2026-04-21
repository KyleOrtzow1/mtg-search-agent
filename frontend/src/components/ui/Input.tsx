import type { InputHTMLAttributes } from 'react';
import { cx } from './cx';

interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
	hasError?: boolean;
}

export default function Input({ className, hasError = false, ...props }: InputProps) {
	const invalid = hasError || props['aria-invalid'] === true || props['aria-invalid'] === 'true';

	return (
		<input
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
