import { useAuth } from '../auth/AuthProvider';
import CardGrid from '../components/CardGrid';
import FilterPanel from '../components/FilterPanel';
import PageHeader from '../components/PageHeader';
import SearchBar from '../components/SearchBar';
import SearchProgress from '../components/SearchProgress';
import StatePanel from '../components/ui/StatePanel';
import { useFilters } from '../hooks/useFilters';
import { useSearch } from '../hooks/useSearch';
import type { FilterState } from '../types/generated';

export default function SearchPage() {
	const { token } = useAuth();
	const { filters, updateFilters } = useFilters();
	const search = useSearch(token);

	const isSearching = search.status === 'connecting' || search.status === 'searching';

	function handleSubmit(query: string) {
		search.startSearch(query, filters);
	}

	function handleFilterChange(updated: FilterState) {
		updateFilters(updated);
	}

	return (
		<div className="grid gap-6">
			<PageHeader
				eyebrow="Search"
				title="Search workspace"
				description="Describe the deck or card pattern you want, adjust filters, and track evaluation progress in one place."
			/>
			<SearchBar onSubmit={handleSubmit} onCancel={search.cancel} disabled={isSearching} />
			<FilterPanel filters={filters} onChange={handleFilterChange} />
			{search.status !== 'idle' && (
				<SearchProgress
					status={search.status}
					currentLoop={search.currentLoop}
					currentQuery={search.currentQuery}
					evalProgress={search.evalProgress}
					stats={search.stats}
					error={search.error}
				/>
			)}
			{search.status === 'complete' && search.topCards.length > 0 && (
				<CardGrid cards={search.topCards} />
			)}
			{search.status === 'complete' && search.topCards.length === 0 && (
				<StatePanel title="No matches returned" variant="empty">
					Try broadening the query or relaxing one of the filters.
				</StatePanel>
			)}
		</div>
	);
}
