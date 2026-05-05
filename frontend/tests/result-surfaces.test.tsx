import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { act } from 'react';
import { describe, expect, it, vi } from 'vitest';
import CardGrid from '../src/components/CardGrid';
import CardTile from '../src/components/CardTile';
import StatsDisplay from '../src/components/StatsDisplay';
import type { CardFace, EvalStats } from '../src/types/generated';
import type { ResultCardItem } from '../src/types/results';

function makeCard(overrides: Partial<ResultCardItem> = {}): ResultCardItem {
	return {
		id: 'card-1',
		name: 'Chronos Weaver',
		mana_cost: '{2}{U}',
		type_line: 'Creature — Wizard',
		oracle_text: 'Flash',
		colors: ['U'],
		color_identity: ['U'],
		cmc: 3,
		power: null,
		toughness: null,
		loyalty: null,
		image_uris: { normal: 'https://example.com/front.png' },
		card_faces: undefined,
		power_score: 9,
		relevant: true,
		reasoning: 'High synergy with flash strategies.',
		evaluationState: 'evaluated',
		insertionIndex: 0,
		...overrides,
	};
}

describe('result surfaces', () => {
	it('supports score and cmc sorting controls', async () => {
		const user = userEvent.setup();
		const cards = [
			makeCard({ id: 'alpha', name: 'Aether Flow', power_score: 7.4, cmc: 2, insertionIndex: 0 }),
			makeCard({ id: 'beta', name: 'Void Rift', power_score: 9.1, cmc: 5, insertionIndex: 1 }),
		];

		render(<CardGrid cards={cards} defaultRelevantOnly={false} />);

		expect(screen.getAllByRole('heading', { level: 3 }).map((node) => node.textContent)).toEqual([
			'Void Rift',
			'Aether Flow',
		]);

		await user.click(screen.getByRole('button', { name: 'CMC' }));
		await user.click(screen.getByRole('button', { name: 'Asc' }));

		expect(screen.getAllByRole('heading', { level: 3 }).map((node) => node.textContent)).toEqual([
			'Aether Flow',
			'Void Rift',
		]);
	});

	it('keeps pending cards visible and dismisses newly irrelevant cards after evaluation', () => {
		vi.useFakeTimers();
		const pending = makeCard({
			name: 'Pending Relic',
			power_score: undefined,
			relevant: undefined,
			reasoning: undefined,
			evaluationState: 'pending',
		});
		const evaluatedIrrelevant = makeCard({
			id: pending.id,
			name: pending.name,
			power_score: 2.5,
			relevant: false,
			reasoning: 'Does not fit the requested deck plan.',
			evaluationState: 'evaluated',
		});

		const { rerender } = render(<CardGrid animateFilteredResults cards={[pending]} />);
		expect(screen.getByRole('heading', { name: 'Pending Relic' })).toBeInTheDocument();

		rerender(<CardGrid animateFilteredResults cards={[evaluatedIrrelevant]} />);

		act(() => {
			vi.advanceTimersByTime(500);
		});

		expect(screen.queryByRole('heading', { name: 'Pending Relic' })).not.toBeInTheDocument();
		vi.useRealTimers();
	});

	it('opens a detail modal with high-resolution art, metadata, and reasoning', async () => {
		const user = userEvent.setup();
		const card = makeCard({
			image_uris: {
				small: 'https://example.com/chronos-small.png',
				normal: 'https://example.com/chronos-normal.png',
				large: 'https://example.com/chronos-large.png',
			},
			oracle_text: 'Flash\nWhen Chronos Weaver enters, draw a card.',
			power: '2',
			toughness: '4',
		});

		render(<CardGrid cards={[card]} defaultRelevantOnly={false} />);

		await user.click(screen.getByRole('button', { name: 'Open details for Chronos Weaver' }));

		const dialog = screen.getByRole('dialog', { name: 'Chronos Weaver' });
		expect(within(dialog).getByRole('img', { name: 'Chronos Weaver card' })).toHaveAttribute(
			'src',
			'https://example.com/chronos-large.png'
		);
		expect(within(dialog).getByText('Creature — Wizard')).toBeInTheDocument();
		expect(within(dialog).getByText('2/4')).toBeInTheDocument();
		expect(within(dialog).getByText('High synergy with flash strategies.')).toBeInTheDocument();

		await user.click(within(dialog).getByRole('button', { name: 'Close card details' }));

		expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
	});

	it('focuses the close button when the modal opens', async () => {
		const user = userEvent.setup();
		const card = makeCard();

		render(<CardGrid cards={[card]} defaultRelevantOnly={false} />);

		await user.click(screen.getByRole('button', { name: 'Open details for Chronos Weaver' }));

		const dialog = screen.getByRole('dialog', { name: 'Chronos Weaver' });
		const closeButton = within(dialog).getByRole('button', { name: 'Close card details' });
		expect(closeButton).toHaveFocus();
	});

	it('traps Tab focus within the modal', async () => {
		const user = userEvent.setup();
		const card = makeCard();

		render(<CardGrid cards={[card]} defaultRelevantOnly={false} />);

		await user.click(screen.getByRole('button', { name: 'Open details for Chronos Weaver' }));

		const dialog = screen.getByRole('dialog', { name: 'Chronos Weaver' });
		const closeButton = within(dialog).getByRole('button', { name: 'Close card details' });

		closeButton.focus();
		await user.keyboard('{Shift>}{Tab}{/Shift}');
		expect(closeButton).toHaveFocus();
	});

	it('restores focus to the opener button after the modal closes', async () => {
		const user = userEvent.setup();
		const card = makeCard();

		render(<CardGrid cards={[card]} defaultRelevantOnly={false} />);

		const opener = screen.getByRole('button', { name: 'Open details for Chronos Weaver' });
		await user.click(opener);

		const dialog = screen.getByRole('dialog', { name: 'Chronos Weaver' });
		await user.click(within(dialog).getByRole('button', { name: 'Close card details' }));

		expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
		expect(opener).toHaveFocus();
	});

	it('renders MDFC face controls and swaps to the selected face', async () => {
		const user = userEvent.setup();
		const faces: CardFace[] = [
			{
				name: 'Front Face',
				mana_cost: '{U}',
				type_line: 'Instant',
				oracle_text: 'Draw a card.',
				image_uris: { normal: 'https://example.com/front-face.png' },
			},
			{
				name: 'Back Face',
				mana_cost: '{3}{U}',
				type_line: 'Sorcery',
				oracle_text: 'Return target spell to its owner\'s hand.',
				image_uris: { normal: 'https://example.com/back-face.png' },
			},
		];

		render(
			<CardTile
				card={makeCard({
					name: 'Front Face',
					mana_cost: undefined,
					type_line: 'Instant',
					oracle_text: 'Draw a card.',
					image_uris: undefined,
					card_faces: faces,
				})}
			/>
		);

		expect(screen.getByRole('heading', { name: 'Front Face' })).toBeInTheDocument();

		await user.click(screen.getByRole('button', { name: 'Back Face' }));

		expect(screen.getByRole('heading', { name: 'Back Face' })).toBeInTheDocument();
	});

	it('renders placeholder stats content for historical sessions', () => {
		render(<StatsDisplay placeholder title="Deck statistics" />);

		expect(screen.getByText('Historical preview')).toBeInTheDocument();
		expect(
			screen.getByText(
				'This mock preserves the final layout until historical deck stats are exposed by the API.'
			)
		).toBeInTheDocument();
		expect(screen.getByText('Score distribution')).toBeInTheDocument();
	});

	it('renders live stats using the current eval stats payload', () => {
		const stats: EvalStats = {
			total_returned: 18,
			new_cards_evaluated: 14,
			cache_hit_count: 4,
			relevant_count: 9,
			relevant_percentage: 0.5,
			avg_score_relevant: 8.1,
			avg_score_top_10_pct: 9.3,
			avg_cmc_relevant: 2.4,
			score_distribution: { '1-3': 2, '4-6': 4, '7-10': 8 },
			color_distribution: { U: 7, B: 4, R: 1, W: 0, G: 0, C: 2 },
			type_breakdown: { Creature: 8, Instant: 4, Artifact: 2 },
		};

		render(<StatsDisplay stats={stats} title="Deck statistics" />);

		expect(screen.getByText('Search totals')).toBeInTheDocument();
		expect(screen.getByText('Cards returned')).toBeInTheDocument();
		expect(screen.getByText('18')).toBeInTheDocument();
		expect(screen.queryByText('Relevant cards')).not.toBeInTheDocument();
		expect(screen.queryByText('Avg relevant score')).not.toBeInTheDocument();
		expect(screen.queryByText('Avg relevant CMC')).not.toBeInTheDocument();
	});
});
