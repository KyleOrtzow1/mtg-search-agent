import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import {
	NO_FILTERS,
	fakeApi,
	json,
	makeCard,
	makeSession,
	pageOf,
	renderApp,
	toSavedCard,
} from './helpers';

vi.mock('../src/api/websocket', () => ({
	createSearchWebSocket: () => ({
		send: vi.fn(),
		close: vi.fn(),
		onMessage: vi.fn(),
		onError: vi.fn(),
		onClose: vi.fn(),
	}),
}));

afterEach(() => {
	vi.unstubAllGlobals();
});

describe('history list', () => {
	it('lists searches and loads older ones', async () => {
		renderApp(
			'/history',
			fakeApi({
				signedIn: true,
				routes: {
					'GET /api/search/history': (url) =>
						url.searchParams.get('offset') === '0'
							? json(pageOf([makeSession('new')], 2))
							: json(pageOf([makeSession('old', { top_card_previews: [] })], 2)),
				},
			})
		);
		const newest = await screen.findByRole('link', { name: /Search new/ });
		expect(newest).toHaveTextContent('12 cards read');

		await userEvent.setup().click(screen.getByRole('button', { name: 'Show older searches' }));
		expect(await screen.findByRole('link', { name: /Search old/ })).toBeInTheDocument();
		expect(screen.getByText('Nothing fit')).toBeInTheDocument();
		expect(screen.getByRole('link', { name: /Search new/ })).toBeInTheDocument();
		expect(screen.queryByRole('button', { name: 'Show older searches' })).not.toBeInTheDocument();
	});

	it('groups searches by day and puts one that found nothing back in the search box', async () => {
		const longAgo = new Date(2020, 0, 5, 12).toISOString();
		renderApp(
			'/history',
			fakeApi({
				signedIn: true,
				routes: {
					'GET /api/search/history': () =>
						json(
							pageOf([
								makeSession('a'),
								makeSession('b'),
								makeSession('c', {
									created_at: longAgo,
									filters: { ...NO_FILTERS, colors: ['B'], format: 'pauper' },
									top_card_previews: [],
								}),
							])
						),
				},
			})
		);
		await screen.findByRole('link', { name: /Search a/ });
		const days = within(screen.getByRole('main')).getAllByRole('heading', { level: 2 }).map((day) => day.textContent);
		expect(days).toEqual(['Today', 'January 5, 2020']);
		expect(screen.getByText('Black, Pauper')).toBeInTheDocument();

		await userEvent.setup().click(screen.getByRole('button', { name: 'Change this search' }));
		expect(window.location.pathname).toBe('/search');
		expect(screen.getByLabelText('Describe the card')).toHaveValue('Search c');
		expect(screen.getByLabelText('Describe the card')).toHaveFocus();
		expect(screen.getByRole('button', { name: 'Black' })).toHaveAttribute('aria-pressed', 'true');
		expect(screen.getByLabelText('Format')).toHaveValue('pauper');
	});

	it('searches with new filters from beside the list', async () => {
		renderApp('/history', fakeApi({ signedIn: true }));
		const user = userEvent.setup();
		const search = await screen.findByRole('button', { name: 'Search with these' });
		await user.click(screen.getByRole('button', { name: 'Creature' }));

		// Without words there is nothing to search for yet.
		await user.click(search);
		expect(window.location.pathname).toBe('/history');
		const box = screen.getByLabelText('Describe the card');
		expect(box).toHaveFocus();

		await user.type(box, 'tokens');
		await user.click(search);
		await waitFor(() => expect(window.location.pathname).toBe('/search'));
		expect(screen.getByRole('button', { name: 'Creature' })).toHaveAttribute(
			'aria-pressed',
			'true'
		);
	});

	it('can try again after a failure', async () => {
		let isBroken = true;
		renderApp(
			'/history',
			fakeApi({
				signedIn: true,
				routes: {
					'GET /api/search/history': () =>
						isBroken ? json({}, 500) : json(pageOf([makeSession('a')])),
				},
			})
		);
		expect(await screen.findByRole('alert')).toHaveTextContent('Your searches did not load');
		isBroken = false;
		await userEvent.setup().click(screen.getByRole('button', { name: 'Try again' }));
		expect(await screen.findByRole('link', { name: /Search a/ })).toBeInTheDocument();
	});
});

describe('past search', () => {
	const fitting = [makeCard('one'), makeCard('two', { power_score: 9 }), makeCard('three')];
	const leftOut = Array.from({ length: 60 }, (_, index) =>
		makeCard(`out-${index}`, { relevant: false })
	);

	it('shows every saved card with the filters it ran with', async () => {
		const cardRequests: string[] = [];
		renderApp(
			'/history/abc',
			fakeApi({
				signedIn: true,
				routes: {
					'GET /api/search/abc': () =>
						json(makeSession('abc', { filters: { ...NO_FILTERS, format: 'pauper' } })),
					'GET /api/search/abc/stats': () => json({ type_breakdown: { Sorcery: 2 } }),
					'GET /api/search/abc/cards': (url) => {
						cardRequests.push(url.search);
						const all = url.searchParams.get('relevant') === 'true' ? fitting : leftOut;
						const offset = Number(url.searchParams.get('offset'));
						// Two cards at a time for the ones that fit, to need a second page.
						const size = all === fitting ? 2 : 50;
						return json(pageOf(all.slice(offset, offset + size).map(toSavedCard), all.length));
					},
				},
			})
		);

		expect(await screen.findByText('3 cards fit')).toBeInTheDocument();
		expect(within(screen.getByRole('table')).getAllByRole('checkbox')).toHaveLength(3);
		await waitFor(() => expect(screen.getByLabelText('Format')).toHaveValue('pauper'));
		expect(screen.getByLabelText('Describe the card')).toHaveValue('Search abc');
		expect(screen.getByText(/This search ran with these filters: Pauper\./)).toBeInTheDocument();
		expect(await screen.findByText('Sorceries')).toBeInTheDocument();
		expect(screen.getByRole('link', { name: /All searches/ })).toHaveAttribute('href', '/history');

		const user = userEvent.setup();
		await user.click(
			await screen.findByRole('button', { name: 'Show 60 cards that were left out' })
		);
		expect(screen.queryByText('Card out-55')).not.toBeInTheDocument();
		await user.click(screen.getByRole('button', { name: 'Show more' }));
		expect(await screen.findByText('Card out-55')).toBeInTheDocument();
		expect(screen.queryByRole('button', { name: 'Show more' })).not.toBeInTheDocument();
		expect(cardRequests.some((search) => search.includes('offset=50'))).toBe(true);
	});

	it('says when the search does not exist', async () => {
		renderApp('/history/nope', fakeApi({ signedIn: true }));
		expect(await screen.findByRole('alert')).toHaveTextContent('This search does not exist.');
	});
});
