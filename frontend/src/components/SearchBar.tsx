import { useState } from 'react';
import Button from './ui/Button';
import Input from './ui/Input';

interface SearchBarProps {
	onSubmit: (query: string) => void;
	onCancel: () => void;
	disabled: boolean;
}

export default function SearchBar({ onSubmit, onCancel, disabled }: SearchBarProps) {
	const [query, setQuery] = useState('');

	function handleSubmit(e: React.FormEvent) {
		e.preventDefault();
		if (query.trim()) onSubmit(query.trim());
	}

	return (
		<form className="grid gap-5" onSubmit={handleSubmit}>
			<div className="grid gap-3 text-center">
				<p className="text-xs font-semibold uppercase tracking-[0.16em] text-on-surface-variant">
					Search
				</p>
				<div className="grid gap-2">
					<h1>Find cards</h1>
					<p className="mx-auto max-w-2xl text-sm text-on-surface-variant sm:text-base">
						Describe what you want, then refine with filters.
					</p>
				</div>
			</div>

			<div className="relative">
				<div className="pointer-events-none absolute -inset-1 rounded-[1.5rem] bg-[linear-gradient(135deg,_rgb(208_149_255_/_0.22),_rgb(0_244_254_/_0.1))] opacity-70 blur-xl" />
				<div className="relative grid gap-3 rounded-[1.5rem] border border-outline-variant/25 bg-surface-container p-3 shadow-ambient sm:grid-cols-[minmax(0,1fr)_auto_auto] sm:items-center">
					<Input
						aria-label="Search query"
						className="min-w-0 border-none bg-transparent px-1 py-2 text-base shadow-none placeholder:text-on-surface-variant/50"
						type="text"
						value={query}
						onChange={(e) => setQuery(e.target.value)}
						placeholder="Search card names, deck patterns, oracle text, or archetypes..."
						disabled={disabled}
					/>
					<Button
						className="whitespace-nowrap rounded-xl px-5 py-3 text-sm font-semibold"
						type="submit"
						variant="primary"
						disabled={disabled || !query.trim()}
					>
						Search
					</Button>
					{disabled && (
						<Button
							className="whitespace-nowrap rounded-xl border-outline-variant/30 bg-surface-container-high px-5 py-3 text-sm font-semibold"
							type="button"
							onClick={onCancel}
						>
							Cancel
						</Button>
					)}
				</div>
			</div>
		</form>
	);
}
