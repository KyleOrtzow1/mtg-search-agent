import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import CardPreview from '../src/components/CardPreview';
import FilterRail from '../src/components/FilterRail';
import ManaText from '../src/components/ManaText';
import { hasFilters, sameFilters } from '../src/lib/filters';
import { formatDay } from '../src/lib/format';
import { toEvaluatedResultCard } from '../src/types/results';
import { NO_FILTERS, makeCard } from './helpers';

describe('ManaText', () => {
	it('draws color symbols as icons and spells out the rest', () => {
		const { container } = render(<ManaText text="{2}{W/U}{B}: Draw a card." />);
		expect(screen.getByRole('img', { name: 'Black' })).toBeInTheDocument();
		expect(container).toHaveTextContent('2W/U: Draw a card.');
	});
});

describe('CardPreview', () => {
	it('turns a two-sided card over', async () => {
		const card = makeCard('dfc', {
			name: 'Front // Back',
			image_uris: null,
			card_faces: [
				{ name: 'Front', image_uris: { normal: 'https://img.example/front.jpg' } },
				{ name: 'Back', image_uris: { normal: 'https://img.example/back.jpg' } },
			],
		});
		render(<CardPreview card={toEvaluatedResultCard(card, 0)} />);
		expect(screen.getByRole('img', { name: 'Front' })).toBeInTheDocument();
		await userEvent.setup().click(screen.getByRole('button', { name: 'Turn card over' }));
		expect(screen.getByRole('img', { name: 'Back' })).toHaveAttribute(
			'src',
			'https://img.example/back.jpg'
		);
		expect(screen.getByRole('link', { name: 'Open on Scryfall' })).toHaveAttribute(
			'href',
			`https://scryfall.com/search?q=${encodeURIComponent('!"Front // Back"')}`
		);
	});

	it('draws the card itself when there is no picture', () => {
		const card = makeCard('plain', { image_uris: null });
		render(<CardPreview card={toEvaluatedResultCard(card, 0)} />);
		expect(screen.getByText('Card plain')).toBeInTheDocument();
		expect(screen.getByText('1/1')).toBeInTheDocument();
		expect(screen.queryByRole('button', { name: 'Turn card over' })).not.toBeInTheDocument();
	});
});

describe('FilterRail', () => {
	it('reports each edit', async () => {
		const onChange = vi.fn();
		const user = userEvent.setup();
		const filters = { ...NO_FILTERS, colors: ['B' as const], cardTypes: ['Creature' as const] };
		const { rerender } = render(<FilterRail filters={filters} onChange={onChange} />);

		await user.click(screen.getByRole('button', { name: 'Black' }));
		expect(onChange).toHaveBeenLastCalledWith({ ...filters, colors: [] });
		await user.click(screen.getByRole('button', { name: 'Artifact' }));
		expect(onChange).toHaveBeenLastCalledWith({ ...filters, cardTypes: ['Creature', 'Artifact'] });
		await user.click(screen.getByLabelText('Go by card color, not color identity'));
		expect(onChange).toHaveBeenLastCalledWith({ ...filters, colorFilterMode: 'color' });
		await user.type(screen.getByLabelText('Highest mana cost'), '3');
		expect(onChange).toHaveBeenLastCalledWith({ ...filters, maxCmc: 3 });
		await user.selectOptions(screen.getByLabelText('Format'), 'Pauper');
		expect(onChange).toHaveBeenLastCalledWith({ ...filters, format: 'pauper' });
		await user.click(screen.getByRole('button', { name: 'Clear filters' }));
		expect(onChange).toHaveBeenLastCalledWith(NO_FILTERS);

		rerender(<FilterRail filters={NO_FILTERS} onChange={onChange} />);
		expect(screen.queryByRole('button', { name: 'Clear filters' })).not.toBeInTheDocument();
	});
});

describe('helpers', () => {
	it('compares filters by what they do', () => {
		expect(
			sameFilters({ ...NO_FILTERS, colors: ['B', 'U'] }, { ...NO_FILTERS, colors: ['U', 'B'] })
		).toBe(true);
		expect(hasFilters({ colorFilterMode: 'color' })).toBe(false);
		expect(hasFilters({ colorFilterMode: 'color', colors: ['B'] })).toBe(true);
	});

	it('names days by how close they are', () => {
		const now = new Date(2026, 11, 23, 1);
		const day = (...date: [number, number, number, number]) =>
			formatDay(new Date(...date).toISOString(), now);
		expect(day(2026, 11, 23, 0)).toBe('Today');
		expect(day(2026, 11, 22, 23)).toBe('Yesterday');
		expect(day(2026, 11, 20, 12)).toBe('Sunday');
		expect(day(2026, 10, 2, 12)).toBe('November 2');
		expect(day(2025, 10, 2, 12)).toBe('November 2, 2025');
	});
});
