import { useAuth } from '../auth/AuthProvider';
import CardGrid from '../components/CardGrid';
import FilterPanel from '../components/FilterPanel';
import PageHeader from '../components/PageHeader';
import SearchBar from '../components/SearchBar';
import SearchProgress from '../components/SearchProgress';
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
			{search.status === 'complete' && <CardGrid cards={search.topCards} />}
		</div>
	);
}
