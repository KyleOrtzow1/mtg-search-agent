import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import FilterPanel from '../src/components/FilterPanel';
import SearchBar from '../src/components/SearchBar';
import SearchProgress from '../src/components/SearchProgress';
import { useSearch } from '../src/hooks/useSearch';
import type { EvalStats, FilterState } from '../src/types/generated';
import { createSearchWebSocket } from '../src/api/websocket';

vi.mock('../src/api/websocket', () => ({
	createSearchWebSocket: vi.fn(),
}));

const DEFAULT_FILTERS: FilterState = {
	colors: [],
	format: null,
	maxCmc: null,
	cardTypes: [],
	colorFilterMode: 'identity',
};

const DEFAULT_STATS: EvalStats = {
	total_returned: 48,
	new_cards_evaluated: 20,
	cache_hit_count: 28,
	relevant_count: 12,
	relevant_percentage: 0.25,
	avg_score_relevant: 8.2,
	avg_score_top_10_pct: 9.1,
	score_distribution: { '8-10': 12 },
	avg_cmc_relevant: 2.7,
	color_distribution: { U: 8, B: 4 },
	type_breakdown: { Creature: 7, Instant: 5 },
};

function FilterHarness({ isSearching = false }: { isSearching?: boolean }) {
	const [filters, setFilters] = useState<FilterState>(DEFAULT_FILTERS);

	return (
		<>
			<FilterPanel filters={filters} onChange={setFilters} isSearching={isSearching} />
			<output aria-label="filters-json">{JSON.stringify(filters)}</output>
		</>
	);
}

function UseSearchHarness() {
	const search = useSearch('token-123');

	return (
		<div>
			<button type="button" onClick={() => search.startSearch('flash creatures', DEFAULT_FILTERS)}>
				Start
			</button>
			<button type="button" onClick={search.cancel}>
				Cancel hook search
			</button>
			<p>{search.status}</p>
			<p>{search.submittedQuery ?? 'no query'}</p>
		</div>
	);
}

function readFilters() {
	return JSON.parse(screen.getByLabelText('filters-json').textContent ?? '{}') as FilterState;
}

describe('search controls', () => {
	beforeEach(() => {
		vi.clearAllMocks();
	});

	it('submits a trimmed query and exposes cancel only while disabled', async () => {
		const user = userEvent.setup();
		const onSubmit = vi.fn();
		const onCancel = vi.fn();
		const { rerender } = render(
			<SearchBar onSubmit={onSubmit} onCancel={onCancel} disabled={false} />
		);

		await user.type(screen.getByLabelText('Search query'), '  flash creatures  ');
		await user.click(screen.getByRole('button', { name: 'Search' }));

		expect(onSubmit).toHaveBeenCalledWith('flash creatures');
		expect(screen.queryByRole('button', { name: 'Cancel' })).not.toBeInTheDocument();

		rerender(<SearchBar onSubmit={onSubmit} onCancel={onCancel} disabled />);
		await user.click(screen.getByRole('button', { name: 'Cancel' }));

		expect(onCancel).toHaveBeenCalledTimes(1);
	});

	it('keeps filter mappings intact while warning that active-search edits apply next run', async () => {
		const user = userEvent.setup();

		render(<FilterHarness isSearching />);

		expect(screen.getByText('These filters apply to the next search.')).toBeInTheDocument();

		await user.click(screen.getByLabelText('Blue'));
		expect(readFilters().colors).toEqual(['U']);

		await user.click(screen.getByRole('button', { name: 'Color' }));
		expect(readFilters().colorFilterMode).toBe('color');

		await user.selectOptions(screen.getByLabelText('Format'), 'modern');
		expect(readFilters().format).toBe('modern');

		await user.type(screen.getByLabelText('Max CMC'), '5');
		expect(readFilters().maxCmc).toBe(5);

		await user.click(screen.getByRole('button', { name: 'Creature' }));
		expect(readFilters().cardTypes).toEqual(['Creature']);
	});

	it('renders clear live status details while searching', () => {
		render(
			<SearchProgress
				status="searching"
				submittedQuery="flash creatures"
				currentLoop={2}
				currentQuery="ci<=u legal:modern t:creature"
				evalProgress={{ evaluated: 12, total: 48 }}
				stats={null}
				error={null}
			/>
		);

		expect(screen.getByText('Evaluating card candidates')).toBeInTheDocument();
		expect(screen.getByText('flash creatures')).toBeInTheDocument();
		expect(screen.getByText('ci<=u legal:modern t:creature')).toBeInTheDocument();
		expect(screen.getByText('12 / 48 evaluated')).toBeInTheDocument();
		expect(screen.getByText('25% complete')).toBeInTheDocument();
	});

	it.each([
		['cancelled', 'Search cancelled'],
		['complete', 'Search finished successfully'],
	] as const)('renders %s state copy', (status, heading) => {
		render(
			<SearchProgress
				status={status}
				submittedQuery="flash creatures"
				currentLoop={0}
				currentQuery={null}
				evalProgress={null}
				stats={status === 'complete' ? DEFAULT_STATS : null}
				error={null}
			/>
		);

		expect(screen.getByText(heading)).toBeInTheDocument();
	});

	it('renders the error state clearly', () => {
		render(
			<SearchProgress
				status="error"
				submittedQuery="flash creatures"
				currentLoop={1}
				currentQuery={null}
				evalProgress={null}
				stats={null}
				error="Network error reaching Scryfall"
			/>
		);

		expect(screen.getByText('Search stopped with an error')).toBeInTheDocument();
		expect(screen.getByRole('alert')).toHaveTextContent('Network error reaching Scryfall');
	});

	it('stores the submitted query immediately when a search starts', async () => {
		const user = userEvent.setup();
		const send = vi.fn();
		const close = vi.fn();
		let onMessage: ((msg: { type: string; [key: string]: unknown }) => void) | null = null;

		vi.mocked(createSearchWebSocket).mockReturnValue({
			send,
			close,
			onMessage(cb) {
				onMessage = cb as (msg: { type: string; [key: string]: unknown }) => void;
			},
		});

		render(<UseSearchHarness />);
		await user.click(screen.getByRole('button', { name: 'Start' }));

		expect(screen.getByText('connecting')).toBeInTheDocument();
		expect(screen.getByText('flash creatures')).toBeInTheDocument();

		await waitFor(() => {
			expect(send).toHaveBeenCalledWith({
				type: 'start_search',
				query: 'flash creatures',
				filters: DEFAULT_FILTERS,
			});
		});

		act(() => {
			onMessage?.({ type: 'search_started', max_loops: 3 });
		});

		expect(screen.getByText('searching')).toBeInTheDocument();

		await user.click(screen.getByRole('button', { name: 'Cancel hook search' }));
		expect(send).toHaveBeenCalledWith({ type: 'cancel' });
		expect(close).not.toHaveBeenCalled();
	});
});
