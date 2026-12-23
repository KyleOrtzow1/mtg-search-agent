import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import CardPreview from '../src/components/CardPreview';
import ManaText from '../src/components/ManaText';
import { hasFilters, sameFilters } from '../src/lib/filters';
import { formatDay } from '../src/lib/format';
import { filterDemoCards } from '../src/search/demoCards';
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

	it('keeps the sample cards that pass the filters', () => {
		const all = ['phyrexian', 'seer', 'yahenni'] as const;
		const kept = (filters: object) => filterDemoCards([...all], { ...NO_FILTERS, ...filters });
		expect(kept({})).toEqual([...all]);
		expect(kept({ colors: ['R'] })).toEqual(['phyrexian']);
		expect(kept({ colors: ['B'], cardTypes: ['Creature'] })).toEqual(['seer', 'yahenni']);
		expect(kept({ maxCmc: 1 })).toEqual(['seer']);
	});
});
