interface PageHeaderProps {
	eyebrow: string;
	title: string;
	description: string;
}

export default function PageHeader({ eyebrow, title, description }: PageHeaderProps) {
	return (
		<header className="grid gap-3">
			<p className="text-xs font-semibold uppercase tracking-[0.14em] text-on-surface-variant">
				{eyebrow}
			</p>
			<div className="grid gap-2">
				<h1>{title}</h1>
				<p className="max-w-3xl text-sm text-on-surface-variant sm:text-base">{description}</p>
			</div>
		</header>
	);
}
