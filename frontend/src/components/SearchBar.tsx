import { useState } from 'react';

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
		<form
			onSubmit={handleSubmit}
			className="grid gap-3 rounded-xl bg-surface-container-low p-4 shadow-ambient sm:grid-cols-[minmax(0,1fr)_auto_auto] sm:items-end"
		>
			<input
				className="sm:min-w-0"
				type="text"
				value={query}
				onChange={(e) => setQuery(e.target.value)}
				placeholder="Describe the cards you're looking for..."
				disabled={disabled}
			/>
			<button
				className="whitespace-nowrap border-none bg-primary text-on-primary"
				type="submit"
				disabled={disabled || !query.trim()}
			>
				Search
			</button>
			{disabled && (
				<button className="whitespace-nowrap" type="button" onClick={onCancel}>
					Cancel
				</button>
			)}
		</form>
	);
}
