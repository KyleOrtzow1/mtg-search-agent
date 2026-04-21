import type { ButtonHTMLAttributes } from 'react';
import { cx } from './cx';

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
	variant?: 'default' | 'primary';
}

const variantClasses = {
	default: '',
	primary: 'border-none bg-primary text-on-primary',
};

export default function Button({
	className,
	variant = 'default',
	type = 'button',
	...props
}: ButtonProps) {
	return <button className={cx(variantClasses[variant], className)} type={type} {...props} />;
}
