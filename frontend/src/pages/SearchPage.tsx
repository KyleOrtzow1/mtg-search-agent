import { useState } from 'react';
import { useAuth } from '../auth/AuthProvider';
import CardGrid from '../components/CardGrid';
import FilterPanel from '../components/FilterPanel';
import SearchBar from '../components/SearchBar';
import SearchProgress from '../components/SearchProgress';
import StatsDisplay from '../components/StatsDisplay';
import Panel from '../components/ui/Panel';
import { cx } from '../components/ui/cx';
import { useFilters } from '../hooks/useFilters';
import { useSearch } from '../hooks/useSearch';
import type { FilterState } from '../types/generated';

const SEARCH_FILTERS_PANEL_ID = 'search-filters-panel';

function formatFilterSummary(filters: FilterState): string {
	const parts: string[] = [];
	const colors = filters.colors ?? [];
	const cardTypes = filters.cardTypes ?? [];

	if (colors.length > 0) {
		parts.push(`${colors.length} color${colors.length === 1 ? '' : 's'}`);
	}
	if (filters.format) {
		parts.push(filters.format.charAt(0).toUpperCase() + filters.format.slice(1));
	}
	if (filters.maxCmc !== null && filters.maxCmc !== undefined) {
		parts.push(`CMC <= ${filters.maxCmc}`);
	}
	if (cardTypes.length > 0) {
		parts.push(`${cardTypes.length} type${cardTypes.length === 1 ? '' : 's'}`);
	}
	if ((filters.colorFilterMode ?? 'identity') === 'color') {
		parts.push('Color mode');
	}

	return parts.length > 0 ? parts.slice(0, 3).join(' • ') : 'No filters applied';
}

function countActiveFilters(filters: FilterState): number {
	return (
		(filters.colors?.length ?? 0) +
		(filters.cardTypes?.length ?? 0) +
		(filters.format ? 1 : 0) +
		(filters.maxCmc !== null && filters.maxCmc !== undefined ? 1 : 0) +
		((filters.colorFilterMode ?? 'identity') === 'color' ? 1 : 0)
	);
}

export default function SearchPage() {
	const { token } = useAuth();
	const { filters, updateFilters } = useFilters();
	const search = useSearch(token);
	const [filtersOpen, setFiltersOpen] = useState(false);

	const isSearching = search.status === 'connecting' || search.status === 'searching';
	const activeFilterCount = countActiveFilters(filters);
	const filterSummary = formatFilterSummary(filters);
	const showSearchSurfaces = search.status !== 'idle';
	const progressStatus = search.status === 'idle' ? null : search.status;
	const showLoadingResults = isSearching && search.cards.length === 0;

	function handleSubmit(query: string) {
		search.startSearch(query, filters);
	}

	function handleFilterChange(updated: FilterState) {
		updateFilters(updated);
	}

	return (
		<div className="grid gap-6">
			<Panel
				padding="lg"
				className="relative mx-auto w-full max-w-4xl overflow-hidden rounded-[1.75rem] border border-outline-variant/20 bg-surface-container-low"
			>
				<div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_top,_rgb(208_149_255_/_0.18),_transparent_42%),radial-gradient(circle_at_right,_rgb(0_244_254_/_0.1),_transparent_24%)]" />
				<div className="relative grid gap-8">
					<SearchBar onSubmit={handleSubmit} onCancel={search.cancel} disabled={isSearching} />
					<div className="grid gap-2">
						<button
							aria-controls={SEARCH_FILTERS_PANEL_ID}
							aria-expanded={filtersOpen}
							className={cx(
								'flex w-full items-center justify-between gap-4 rounded-xl border px-3.5 py-2.5 text-left transition',
								filtersOpen
									? 'border-outline-variant/16 bg-surface-container-high/80'
									: 'border-transparent bg-surface-container/40 hover:bg-surface-container-high/60'
							)}
							type="button"
							onClick={() => setFiltersOpen((prev) => !prev)}
						>
							<div className="min-w-0 grid gap-1">
								<p className="text-xs font-semibold uppercase tracking-[0.14em] text-on-surface-variant">
									Filters
								</p>
								<p className="truncate text-sm text-on-surface">{filterSummary}</p>
							</div>
							<div className="flex shrink-0 items-center gap-3">
								{activeFilterCount > 0 && (
									<span className="rounded-full border border-outline-variant/12 bg-surface-container-high px-2.5 py-1 text-[11px] font-medium text-on-surface-variant">
										{activeFilterCount} active
									</span>
								)}
								<svg
									aria-hidden="true"
									className={cx(
										'h-4 w-4 text-on-surface-variant/80 transition-transform',
										filtersOpen && 'rotate-180'
									)}
									viewBox="0 0 16 16"
									fill="none"
									xmlns="http://www.w3.org/2000/svg"
								>
									<path
										d="M3.5 6L8 10.5L12.5 6"
										stroke="currentColor"
										strokeLinecap="round"
										strokeLinejoin="round"
										strokeWidth="1.5"
									/>
								</svg>
							</div>
						</button>
						{filtersOpen && (
							<div
								className="rounded-[1.25rem] border border-outline-variant/14 bg-surface-container-low p-1"
								id={SEARCH_FILTERS_PANEL_ID}
							>
								<FilterPanel
									filters={filters}
									onChange={handleFilterChange}
									isSearching={isSearching}
								/>
							</div>
						)}
					</div>
					{progressStatus && (
						<SearchProgress
							status={progressStatus}
							submittedQuery={search.submittedQuery}
							currentLoop={search.currentLoop}
							currentQuery={search.currentQuery}
							evalProgress={search.evalProgress}
							stats={search.stats}
							error={search.error}
						/>
					)}
				</div>
			</Panel>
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
