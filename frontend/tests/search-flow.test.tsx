import { act, cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { createSearchWebSocket } from '../src/api/websocket';
import type { ClientMessage, EvalStats, ServerMessage } from '../src/types/generated';
import {
	NO_FILTERS,
	fakeApi,
	installGoogle,
	json,
	makeCard,
	makeSession,
	pageOf,
	renderApp,
} from './helpers';

vi.mock('../src/api/websocket', () => ({ createSearchWebSocket: vi.fn() }));

const STATS: EvalStats = {
	total_returned: 3,
	new_cards_evaluated: 3,
	cache_hit_count: 0,
	relevant_count: 2,
	relevant_percentage: 0.66,
	avg_score_relevant: 7,
	avg_score_top_10_pct: 9,
	score_distribution: {},
	avg_cmc_relevant: 2,
	color_distribution: {},
	type_breakdown: {},
};

const BEST = makeCard('best', { name: 'Best Card', power_score: 9, cmc: 5 });
const CHEAP = makeCard('cheap', { name: 'Zed the Cheap', power_score: 6, cmc: 1 });
const REJECTED = makeCard('rejected', { name: 'Rejected Card', relevant: false });

function installSocket() {
	let onMessage: (message: ServerMessage) => void = () => {};
	const send = vi.fn<(message: ClientMessage) => void>();
	const close = vi.fn();
	vi.mocked(createSearchWebSocket).mockReturnValue({
		send,
		close,
		onMessage: (callback) => {
			onMessage = callback;
		},
		onError: vi.fn(),
		onClose: vi.fn(),
	});
	return {
		send,
		emit: (...messages: ServerMessage[]) =>
			act(() => {
				for (const message of messages) onMessage(message);
			}),
	};
}

function firstRound(cards = [BEST, CHEAP, REJECTED]): ServerMessage[] {
	return [
		{ type: 'search_started', max_loops: 5 },
		{ type: 'loop_started', iteration: 1 },
		{ type: 'query_generated', query: 'o:sacrifice', explanation: 'Sacrifice cards.' },
		{ type: 'scryfall_results', total_returned: 3, new_cards: 3, cached: 0, cards },
		{ type: 'evaluation_batch', results: cards },
		{ type: 'evaluation_progress', cards_evaluated: 3, total_cards: 3 },
	];
}

const FINISHED: ServerMessage[] = [
	{ type: 'evaluation_complete', stats: STATS },
	{ type: 'search_complete', top_cards: [], total_loops: 1 },
];

function shownNames() {
	return within(screen.getByRole('table'))
		.getAllByRole('checkbox')
		.map((box) => box.getAttribute('aria-label')?.replace('Pick ', ''));
}

/** The test browser cannot go back, so this plays the part of its Back button. */
function installBackButton(path: string) {
	return vi.spyOn(window.history, 'go').mockImplementation(() => {
		window.history.replaceState(null, '', path);
		window.dispatchEvent(new PopStateEvent('popstate'));
	});
}

async function searchFromLanding(text: string) {
	const user = userEvent.setup();
	await user.type(await screen.findByLabelText('Describe the card'), text);
	await user.click(screen.getByRole('button', { name: 'Search' }));
	return user;
}

describe('searching', () => {
	let socket: ReturnType<typeof installSocket>;

	beforeEach(() => {
		socket = installSocket();
	});

	afterEach(() => {
		Reflect.deleteProperty(window, 'google');
		vi.unstubAllEnvs();
		vi.unstubAllGlobals();
		vi.restoreAllMocks();
	});

	it('asks a signed-out visitor to sign in, then runs the search they typed', async () => {
		installGoogle();
		renderApp('/');
		await screen.findByRole('button', { name: 'Sign in' });
		const user = await searchFromLanding('sacrifice outlets');

		expect(await screen.findByRole('dialog', { name: 'Sign in to search' })).toBeInTheDocument();
		expect(createSearchWebSocket).not.toHaveBeenCalled();

		await user.click(screen.getByRole('button', { name: 'Continue with Google' }));

		await waitFor(() =>
			expect(socket.send).toHaveBeenCalledWith({
				type: 'start_search',
				query: 'sacrifice outlets',
				filters: NO_FILTERS,
			})
		);
		await waitFor(() => expect(window.location.pathname).toBe('/search'));
		expect(createSearchWebSocket).toHaveBeenCalledTimes(1);
		expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
	});

	it('forgets the search when the visitor chooses not to sign in', async () => {
		renderApp('/search');
		await screen.findByRole('button', { name: 'Sign in' });
		const user = await searchFromLanding('sacrifice outlets');
		await user.click(await screen.findByRole('button', { name: 'Not now' }));

		expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
		expect(screen.getByRole('heading', { name: 'Sign in to run this search' })).toBeInTheDocument();
		expect(createSearchWebSocket).not.toHaveBeenCalled();
	});

	it('keeps filters chosen before signing in over the saved ones', async () => {
		installGoogle();
		const api = fakeApi({
			routes: { 'GET /api/preferences': () => json({ ...NO_FILTERS, format: 'modern' }) },
		});
		renderApp('/search', api);
		const user = userEvent.setup();
		await user.click(await screen.findByRole('button', { name: 'Black' }));
		await searchFromLanding('outlets');
		await user.click(await screen.findByRole('button', { name: 'Continue with Google' }));

		await waitFor(() =>
			expect(socket.send).toHaveBeenCalledWith({
				type: 'start_search',
				query: 'outlets',
				filters: { ...NO_FILTERS, colors: ['B'] },
			})
		);
	});

	it('uses the saved filters of a signed-in user', async () => {
		const saved = { ...NO_FILTERS, format: 'modern' };
		renderApp(
			'/',
			fakeApi({ signedIn: true, routes: { 'GET /api/preferences': () => json(saved) } })
		);
		await searchFromLanding('outlets');
		await waitFor(() =>
			expect(socket.send).toHaveBeenCalledWith({
				type: 'start_search',
				query: 'outlets',
				filters: saved,
			})
		);
	});

	it('shows progress, then sorts, selects and picks the cards that fit', async () => {
		renderApp('/search', fakeApi({ signedIn: true }));
		const user = await searchFromLanding('outlets');
		await waitFor(() => expect(socket.send).toHaveBeenCalled());

		socket.emit(...firstRound());
		expect(screen.getByText('2 cards fit so far')).toBeInTheDocument();
		expect(screen.getByText('Read 3 of 3 cards')).toBeInTheDocument();
		expect(screen.getByRole('button', { name: 'Search' })).toBeDisabled();

		socket.emit(...FINISHED);
		expect(screen.getByText('2 cards fit')).toBeInTheDocument();
		expect(shownNames()).toEqual(['Best Card', 'Zed the Cheap']);
		expect(screen.getByRole('button', { name: 'Best Card' })).toHaveAttribute(
			'aria-pressed',
			'true'
		);

		await user.click(screen.getByRole('button', { name: /^Cost/ }));
		expect(shownNames()).toEqual(['Zed the Cheap', 'Best Card']);
		await user.click(screen.getByRole('button', { name: /^Cost/ }));
		expect(shownNames()).toEqual(['Best Card', 'Zed the Cheap']);
		await user.click(screen.getByRole('button', { name: /^Name/ }));
		expect(shownNames()).toEqual(['Best Card', 'Zed the Cheap']);

		await user.click(screen.getByRole('button', { name: 'Zed the Cheap' }));
		const chosen = screen.getByRole('complementary', { name: 'Selected card' });
		expect(within(chosen).getByRole('img', { name: 'Zed the Cheap' })).toHaveAttribute(
			'src',
			'https://img.example/cheap.jpg'
		);
		expect(within(chosen).getByText('Reason for cheap.')).toBeInTheDocument();

		await user.click(screen.getByLabelText('Pick Best Card'));
		await user.click(screen.getByLabelText('Pick Zed the Cheap'));
		await user.click(screen.getByRole('button', { name: 'Copy as deck list' }));
		expect(await navigator.clipboard.readText()).toBe('1 Best Card\n1 Zed the Cheap');
		expect(screen.getByRole('button', { name: 'Copied' })).toBeInTheDocument();
		await user.click(screen.getByRole('button', { name: 'Clear' }));
		expect(screen.queryByText(/picked$/)).not.toBeInTheDocument();
	});

	it('shows the card just found until the user chooses one', async () => {
		renderApp('/search', fakeApi({ signedIn: true }));
		const user = await searchFromLanding('outlets');
		await waitFor(() => expect(socket.send).toHaveBeenCalled());

		const side = () => within(screen.getByRole('complementary', { name: 'Selected card' }));
		expect(side().getByText('The first card that fits shows here.')).toBeInTheDocument();

		socket.emit(...firstRound());
		expect(side().getByRole('heading', { name: 'Just found' })).toBeInTheDocument();
		expect(side().getByRole('img', { name: 'Zed the Cheap' })).toBeInTheDocument();

		await user.click(screen.getByRole('button', { name: 'Best Card' }));
		expect(side().queryByRole('heading', { name: 'Just found' })).not.toBeInTheDocument();
		socket.emit({ type: 'evaluation_batch', results: [makeCard('later')] }, ...FINISHED);
		expect(side().getByRole('img', { name: 'Best Card' })).toBeInTheDocument();
	});

	it('opens a card large, steps through the list and goes back to it', async () => {
		const goBack = installBackButton('/search');
		renderApp('/search', fakeApi({ signedIn: true }));
		const user = await searchFromLanding('outlets');
		await waitFor(() => expect(socket.send).toHaveBeenCalled());
		socket.emit(...firstRound(), ...FINISHED);

		await user.click(screen.getByRole('button', { name: 'Pictures' }));
		expect(screen.queryByRole('table')).not.toBeInTheDocument();
		await user.click(screen.getByRole('button', { name: 'Open Best Card' }));
		expect(window.location.search).toBe('?card=best');
		expect(screen.getByText('1 of 2')).toBeInTheDocument();
		expect(screen.getByRole('link', { name: 'See on Scryfall' })).toHaveAttribute(
			'href',
			`https://scryfall.com/search?q=${encodeURIComponent('!"Best Card"')}`
		);
		await user.click(screen.getByRole('button', { name: 'Pick this card' }));
		expect(screen.getByRole('button', { name: 'Picked' })).toBeInTheDocument();

		await user.keyboard('{ArrowRight}');
		expect(screen.getByRole('heading', { name: 'Zed the Cheap' })).toBeInTheDocument();
		await user.click(screen.getByRole('button', { name: 'Next' }));
		expect(screen.getByRole('heading', { name: 'Best Card' })).toBeInTheDocument();
		await user.click(screen.getByRole('button', { name: 'Previous' }));
		expect(screen.getByText('2 of 2')).toBeInTheDocument();

		await user.click(screen.getByRole('button', { name: 'All cards' }));
		expect(goBack).toHaveBeenCalledWith(-1);
		expect(await screen.findByRole('button', { name: 'Open Zed the Cheap' })).toHaveFocus();
		expect(screen.getByLabelText('Pick Best Card')).toBeChecked();
	});

	it('opens a tapped card large on a phone', async () => {
		vi.stubGlobal('matchMedia', () => ({ matches: true }));
		installBackButton('/search');
		renderApp('/search', fakeApi({ signedIn: true }));
		const user = await searchFromLanding('outlets');
		await waitFor(() => expect(socket.send).toHaveBeenCalled());
		socket.emit(...firstRound(), ...FINISHED);

		await user.click(screen.getByRole('button', { name: 'Best Card' }));
		expect(screen.getByRole('heading', { name: 'Best Card' })).toBeInTheDocument();
		await user.keyboard('{Escape}');
		expect(await screen.findByRole('table')).toBeInTheDocument();
	});

	it('opens the Scryfall queries and the cards left out on request', async () => {
		renderApp('/search', fakeApi({ signedIn: true }));
		const user = await searchFromLanding('outlets');
		await waitFor(() => expect(socket.send).toHaveBeenCalled());
		socket.emit(...firstRound(), ...FINISHED);

		expect(screen.queryByText('o:sacrifice')).not.toBeInTheDocument();
		await user.click(screen.getByRole('button', { name: '1 Scryfall search' }));
		expect(screen.getByRole('link', { name: 'o:sacrifice' })).toHaveAttribute(
			'href',
			'https://scryfall.com/search?q=o%3Asacrifice'
		);
		expect(screen.getByText('3 read, 2 new fits')).toBeInTheDocument();

		expect(screen.queryByText('Rejected Card')).not.toBeInTheDocument();
		await user.click(screen.getByRole('button', { name: 'Show 1 card that was left out' }));
		expect(screen.getByText('Rejected Card')).toBeInTheDocument();
		expect(screen.getByText('Reason for rejected.')).toBeInTheDocument();
	});

	it('says when the filters no longer match the cards', async () => {
		renderApp('/search', fakeApi({ signedIn: true }));
		const user = await searchFromLanding('outlets');
		await waitFor(() => expect(socket.send).toHaveBeenCalled());
		socket.emit(...firstRound(), ...FINISHED);

		await user.click(screen.getByRole('button', { name: 'Black' }));
		await user.click(screen.getByRole('button', { name: 'Search with the new ones' }));
		await waitFor(() =>
			expect(socket.send).toHaveBeenLastCalledWith({
				type: 'start_search',
				query: 'outlets',
				filters: { ...NO_FILTERS, colors: ['B'] },
			})
		);
	});

	it('offers to search without filters when nothing fits', async () => {
		renderApp(
			'/search',
			fakeApi({
				signedIn: true,
				routes: { 'GET /api/preferences': () => json({ ...NO_FILTERS, maxCmc: 1 }) },
			})
		);
		await waitFor(() => expect(screen.getByLabelText('Highest mana cost')).toHaveValue(1));
		const user = await searchFromLanding('outlets');
		await waitFor(() => expect(socket.send).toHaveBeenCalled());
		socket.emit(...firstRound([REJECTED]), ...FINISHED);

		expect(screen.getByRole('heading', { name: 'No cards fit' })).toBeInTheDocument();
		await user.click(screen.getByRole('button', { name: 'Change the wording' }));
		expect(screen.getByLabelText('Describe the card')).toHaveFocus();
		await user.click(screen.getByRole('button', { name: 'Search without filters' }));
		await waitFor(() =>
			expect(socket.send).toHaveBeenLastCalledWith({
				type: 'start_search',
				query: 'outlets',
				filters: NO_FILTERS,
			})
		);
	});

	it('keeps the cards it has when the search breaks off', async () => {
		renderApp('/search', fakeApi({ signedIn: true }));
		await searchFromLanding('outlets');
		await waitFor(() => expect(socket.send).toHaveBeenCalled());
		socket.emit(...firstRound(), { type: 'error', message: 'It broke.', recoverable: false });

		const alert = screen.getByRole('alert');
		expect(alert).toHaveTextContent('It broke.');
		expect(alert).toHaveTextContent('2 cards came through before that.');
		expect(shownNames()).toHaveLength(2);
	});

	it('stops a running search', async () => {
		renderApp('/search', fakeApi({ signedIn: true }));
		const user = await searchFromLanding('outlets');
		await waitFor(() => expect(socket.send).toHaveBeenCalled());
		socket.emit(...firstRound());

		await user.click(screen.getByRole('button', { name: 'Stop here' }));
		expect(socket.send).toHaveBeenLastCalledWith({ type: 'cancel' });
		expect(screen.getByRole('button', { name: 'Stopping' })).toBeDisabled();
		socket.emit({ type: 'cancelled' });
		expect(screen.getByText(/You stopped this search/)).toBeInTheDocument();
	});
});

describe('landing page', () => {
	afterEach(() => {
		vi.unstubAllGlobals();
	});

	it('counts the sample cards that fit as the visitor types', async () => {
		renderApp('/');
		const user = userEvent.setup();
		await user.click(await screen.findByRole('button', { name: 'Mill a player’s whole library' }));
		expect(screen.getByText('1 of these 12 cards fits')).toBeInTheDocument();

		const box = screen.getByLabelText('Describe the card');
		await user.clear(box);
		await user.type(box, 'goat');
		expect(screen.getByText('1 of these 12 cards fits')).toBeInTheDocument();
		await user.clear(box);
		await user.type(box, 'zzzz');
		expect(
			screen.getByText('None of these 12 fit, but a search covers every card')
		).toBeInTheDocument();
	});

	it('searches with filters set on the landing page', async () => {
		const socket = installSocket();
		installGoogle();
		renderApp('/');
		const user = userEvent.setup();
		await user.click(await screen.findByRole('button', { name: 'Red' }));
		expect(screen.getByText('2 of these 12 cards fit')).toBeInTheDocument();
		await user.click(screen.getByRole('button', { name: 'Any card type' }));
		await user.click(screen.getByLabelText('Creature'));
		expect(screen.getByText(/None of these 12 fit/)).toBeInTheDocument();
		await user.click(screen.getByLabelText('Artifact'));
		expect(screen.getByText(/all of these at once/)).toBeInTheDocument();
		await user.click(screen.getByLabelText('Artifact'));
		await user.keyboard('{Escape}');
		expect(screen.getByRole('button', { name: 'Creature' })).toHaveFocus();
		expect(screen.queryByLabelText('Creature')).not.toBeInTheDocument();
		await user.selectOptions(screen.getByLabelText('Match colors by'), 'By card color');
		await user.selectOptions(screen.getByLabelText('Match colors by'), 'By color identity');
		await user.selectOptions(screen.getByLabelText('Format'), 'Pauper');
		expect(screen.getByText('A search covers every card in the format')).toBeInTheDocument();

		await searchFromLanding('goats');
		await user.click(await screen.findByRole('button', { name: 'Continue with Google' }));
		await waitFor(() =>
			expect(socket.send).toHaveBeenCalledWith({
				type: 'start_search',
				query: 'goats',
				filters: { ...NO_FILTERS, colors: ['R'], cardTypes: ['Creature'], format: 'pauper' },
			})
		);
	});

	it('is skipped by signed-in users, who get the search page', async () => {
		renderApp(
			'/',
			fakeApi({
				signedIn: true,
				routes: {
					'GET /api/search/history': () => json(pageOf([makeSession('a'), makeSession('b')])),
				},
			})
		);
		expect(await screen.findByRole('heading', { name: 'Search a' })).toBeInTheDocument();
		expect(screen.getByRole('link', { name: 'Open these cards' })).toHaveAttribute(
			'href',
			'/history/a'
		);
		expect(screen.getByRole('link', { name: /Search b/ })).toHaveAttribute('href', '/history/b');
		expect(window.location.pathname).toBe('/search');
	});

	it('offers examples to signed-in users without a history', async () => {
		renderApp('/search', fakeApi({ signedIn: true }));
		await userEvent
			.setup()
			.click(await screen.findByRole('button', { name: 'Sacrifice a creature for mana' }));
		expect(screen.getByLabelText('Describe the card')).toHaveValue('Sacrifice a creature for mana');
	});

	it('offers to change a last search that found nothing', async () => {
		const nothing = makeSession('a', { top_card_previews: [] });
		renderApp(
			'/search',
			fakeApi({
				signedIn: true,
				routes: { 'GET /api/search/history': () => json(pageOf([nothing])) },
			})
		);
		await userEvent
			.setup()
			.click(await screen.findByRole('button', { name: 'Change this search' }));
		expect(screen.getByLabelText('Describe the card')).toHaveValue('Search a');
	});
});

describe('the top of the page', () => {
	afterEach(() => {
		// Unmount first, so that late requests never reach the real fetch.
		cleanup();
		vi.unstubAllGlobals();
	});

	it.each([
		['/search', 1],
		['/history', 0],
		['/settings', 0],
	])('has a search box on %s, with filters where they matter', async (path, filterCount) => {
		renderApp(path, fakeApi({ signedIn: true }));
		expect(await screen.findByLabelText('Describe the card')).toBeInTheDocument();
		expect(screen.queryAllByRole('complementary', { name: 'Filters' })).toHaveLength(filterCount);
	});

	it('opens an empty search page from the site name', async () => {
		const socket = installSocket();
		renderApp('/search', fakeApi({ signedIn: true }));
		const user = await searchFromLanding('outlets');
		await waitFor(() => expect(socket.send).toHaveBeenCalled());
		socket.emit(...firstRound());

		// A running search is kept.
		await user.click(screen.getByRole('link', { name: 'Oracle Search' }));
		expect(shownNames()).toHaveLength(2);

		socket.emit(...FINISHED);
		await user.click(screen.getByRole('link', { name: 'Oracle Search' }));
		expect(window.location.pathname).toBe('/search');
		expect(
			await screen.findByRole('heading', { name: 'Describe the card you want' })
		).toBeInTheDocument();
		expect(screen.getByLabelText('Describe the card')).toHaveValue('');
		expect(screen.getByLabelText('Describe the card')).toHaveFocus();
	});

	it('edits every filter, and clears them', async () => {
		const { api } = renderApp('/search', fakeApi({ signedIn: true }));
		const user = userEvent.setup();
		await user.click(await screen.findByRole('button', { name: 'Black' }));
		await user.click(screen.getByLabelText('Go by card color, not color identity'));
		await user.click(screen.getByRole('button', { name: 'Creature' }));
		await user.click(screen.getByRole('button', { name: 'Artifact' }));
		expect(screen.getByText(/all of these at once/)).toBeInTheDocument();
		await user.type(screen.getByLabelText('Highest mana cost'), '3');
		expect(
			screen.getByRole('button', { name: /Black, Creature, Artifact, Cost up to 3/ })
		).toBeInTheDocument();

		await waitFor(() =>
			expect(api).toHaveBeenCalledWith(
				expect.stringContaining('/api/preferences'),
				expect.objectContaining({ method: 'PUT' })
			)
		);
		await user.click(screen.getByRole('button', { name: 'Clear filters' }));
		expect(screen.queryByRole('button', { name: 'Clear filters' })).not.toBeInTheDocument();
		expect(screen.getByLabelText('Highest mana cost')).toHaveValue(null);
	});
});
