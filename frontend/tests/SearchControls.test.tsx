import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import FilterPanel from '../src/components/FilterPanel';
import SearchBar from '../src/components/SearchBar';
import SearchProgress from '../src/components/SearchProgress';
import { useSearch } from '../src/hooks/useSearch';
import type { FilterState } from '../src/types/generated';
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
	const search = useSearch();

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

	it('renders the active phase label and status while searching', () => {
		render(
			<SearchProgress
				status="searching"
				currentLoop={2}
				maxLoops={5}
				phase="evaluating"
				error={null}
			/>
		);

		expect(screen.getByText('Evaluating')).toBeInTheDocument();
		expect(screen.getByText('Searching')).toBeInTheDocument();
	});

	it.each([
		['cancelled', 'Cancelled'],
		['complete', 'Complete'],
	] as const)('renders %s state copy', (status, label) => {
		render(
			<SearchProgress status={status} currentLoop={0} maxLoops={5} phase={null} error={null} />
		);

		expect(screen.getByText(label)).toBeInTheDocument();
	});

	it('renders the error state clearly', () => {
		render(
			<SearchProgress
				status="error"
				currentLoop={1}
				maxLoops={5}
				phase={null}
				error="Network error reaching Scryfall"
			/>
		);

		expect(screen.getByText('Error')).toBeInTheDocument();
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
			onError: vi.fn(),
			onClose: vi.fn(),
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
