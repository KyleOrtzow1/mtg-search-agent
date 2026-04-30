import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { FilterState } from '../src/types/generated';

const useAuthMock = vi.fn();
const useFiltersMock = vi.fn();
const useSearchMock = vi.fn();

vi.mock('../src/auth/AuthProvider', () => ({
	useAuth: () => useAuthMock(),
}));

vi.mock('../src/hooks/useFilters', () => ({
	useFilters: () => useFiltersMock(),
}));

vi.mock('../src/hooks/useSearch', () => ({
	useSearch: () => useSearchMock(),
}));

import SearchPage from '../src/pages/SearchPage';

const DEFAULT_FILTERS: FilterState = {
	colors: [],
	format: null,
	maxCmc: null,
	cardTypes: [],
	colorFilterMode: 'identity',
};

describe('SearchPage filters dropdown', () => {
	beforeEach(() => {
		useAuthMock.mockReturnValue({ token: 'token-123' });
		useFiltersMock.mockReturnValue({
			filters: DEFAULT_FILTERS,
			updateFilters: vi.fn(),
		});
		useSearchMock.mockReturnValue({
			status: 'idle',
			submittedQuery: null,
			currentLoop: 0,
			currentQuery: null,
			evalProgress: null,
			stats: null,
			topCards: [],
			error: null,
			startSearch: vi.fn(),
			cancel: vi.fn(),
		});
	});

	it('keeps filters collapsed until the trigger is toggled', async () => {
		const user = userEvent.setup();

		render(<SearchPage />);

		expect(screen.queryByLabelText('Format')).not.toBeInTheDocument();
		expect(screen.getByText('No filters applied')).toBeInTheDocument();

		await user.click(screen.getByRole('button', { name: /filters/i }));

		expect(screen.getByLabelText('Format')).toBeInTheDocument();
		expect(screen.getByLabelText('Max CMC')).toBeInTheDocument();
		expect(screen.getByText('Card Types')).toBeInTheDocument();

		await user.click(screen.getByRole('button', { name: /filters/i }));

		expect(screen.queryByLabelText('Format')).not.toBeInTheDocument();
	});
});
