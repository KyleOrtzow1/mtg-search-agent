import { createElement } from 'react';
import type { HTMLAttributes } from 'react';
import { cx } from './cx';

type PanelTag = 'div' | 'section' | 'nav' | 'form';

interface PanelProps extends HTMLAttributes<HTMLElement> {
	as?: PanelTag;
	padding?: 'md' | 'lg';
}

const paddingClasses = {
	md: 'p-4',
	lg: 'p-6',
};

export default function Panel({ as = 'div', className, padding = 'md', ...props }: PanelProps) {
	return createElement(as, {
		...props,
		className: cx(
			'rounded-xl bg-surface-container-low shadow-ambient',
			paddingClasses[padding],
			className
		),
	});
}
