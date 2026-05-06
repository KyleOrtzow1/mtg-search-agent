import { createElement } from 'react';
import type { HTMLAttributes, ReactNode } from 'react';
import { cx } from './cx';

interface SectionHeaderProps extends Omit<HTMLAttributes<HTMLDivElement>, 'title'> {
	eyebrow?: ReactNode;
	title: ReactNode;
	description?: ReactNode;
	titleAs?: 'h1' | 'h2' | 'h3';
}

export default function SectionHeader({
	className,
	description,
	eyebrow,
	title,
	titleAs = 'h2',
	...props
}: SectionHeaderProps) {
	return (
		<div className={cx('grid min-w-0 gap-2', className)} {...props}>
			{eyebrow && (
				<p className="text-xs font-semibold uppercase tracking-[0.12em] text-on-surface-variant">
					{eyebrow}
				</p>
			)}
			{createElement(titleAs, { className: 'min-w-0 break-words' }, title)}
			{description && <p className="text-sm text-on-surface-variant">{description}</p>}
		</div>
	);
}
