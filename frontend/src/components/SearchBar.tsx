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
		<form onSubmit={handleSubmit}>
			<input
				type="text"
				value={query}
				onChange={(e) => setQuery(e.target.value)}
				placeholder="Describe the cards you're looking for..."
				disabled={disabled}
			/>
			<button type="submit" disabled={disabled || !query.trim()}>
				Search
			</button>
			{disabled && (
				<button type="button" onClick={onCancel}>
					Cancel
				</button>
			)}
		</form>
	);
}
