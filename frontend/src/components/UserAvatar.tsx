import type { HTMLAttributes } from 'react';
import { cx } from './ui/cx';

interface UserAvatarProps extends HTMLAttributes<HTMLDivElement> {
	name: string;
	size?: 'md' | 'lg';
}

const sizeClasses = {
	md: 'h-11 w-11 text-sm',
	lg: 'h-20 w-20 text-2xl',
};

function getInitials(name: string): string {
	const parts = name.trim().split(/\s+/).filter(Boolean).slice(0, 2);

	if (parts.length === 0) return 'A';
	return parts.map((part) => part.charAt(0).toUpperCase()).join('');
}

export default function UserAvatar({ className, name, size = 'md', ...props }: UserAvatarProps) {
	const label = name.trim() || 'Arcane user';

	return (
		<div
			className={cx(
				'shrink-0 overflow-hidden rounded-full bg-surface-container-high',
				sizeClasses[size],
				className
			)}
			{...props}
		>
			<span className="flex h-full w-full items-center justify-center bg-primary font-bold text-on-primary">
				{getInitials(label)}
			</span>
		</div>
	);
}
