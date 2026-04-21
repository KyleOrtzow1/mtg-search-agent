import { useState } from 'react';
import Button from './ui/Button';
import Input from './ui/Input';
import Panel from './ui/Panel';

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
		<Panel
			as="form"
			onSubmit={handleSubmit}
			className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto_auto] sm:items-end"
		>
			<Input
				className="sm:min-w-0"
				type="text"
				value={query}
				onChange={(e) => setQuery(e.target.value)}
				placeholder="Describe the cards you're looking for..."
				disabled={disabled}
			/>
			<Button
				className="whitespace-nowrap"
				type="submit"
				variant="primary"
				disabled={disabled || !query.trim()}
			>
				Search
			</Button>
			{disabled && (
				<Button className="whitespace-nowrap" type="button" onClick={onCancel}>
					Cancel
				</Button>
			)}
		</Panel>
	);
}
