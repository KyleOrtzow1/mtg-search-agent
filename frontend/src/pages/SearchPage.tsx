import { useAuth } from '../auth/AuthProvider';
import CardGrid from '../components/CardGrid';
import FilterPanel from '../components/FilterPanel';
import PageHeader from '../components/PageHeader';
import SearchBar from '../components/SearchBar';
import SearchProgress from '../components/SearchProgress';
import StatsDisplay from '../components/StatsDisplay';
import { useFilters } from '../hooks/useFilters';
import { useSearch } from '../hooks/useSearch';
import type { FilterState } from '../types/generated';

export default function SearchPage() {
	const { token } = useAuth();
	const { filters, updateFilters } = useFilters();
	const search = useSearch(token);

	const isSearching = search.status === 'connecting' || search.status === 'searching';
	const showSearchSurfaces = search.status !== 'idle';
	const showLoadingResults = isSearching && search.cards.length === 0;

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
					error={search.error}
				/>
			)}
			{showSearchSurfaces && (
				<div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_22rem] xl:items-start">
					<div className="min-w-0">
						<CardGrid
							animateFilteredResults
							cards={search.cards}
							emptyDescription={
								search.status === 'complete'
									? 'Try broadening the query or relaxing one of the filters.'
									: 'Cards will appear here as soon as Scryfall returns them.'
							}
							emptyTitle={
								search.status === 'complete' ? 'No matches returned' : 'Awaiting card results'
							}
							label="Search results"
							loading={showLoadingResults}
							loadingTitle="Loading live results"
						/>
					</div>

					<div className="xl:sticky xl:top-6">
						<StatsDisplay
							loading={isSearching && !search.stats}
							stats={search.stats}
							title="Deck statistics"
						/>
					</div>
				</div>
			)}
		</div>
	);
}
