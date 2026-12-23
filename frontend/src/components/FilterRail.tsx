import { useId, useState } from 'react';
import { cx } from '../lib/cx';
import { NO_FILTERS, hasFilters, normalizeFilters } from '../lib/filters';
import type { CardType, Color, FilterState, Format } from '../types/generated';
import { COLOR_NAMES, MANA_ICONS } from './ManaText';

const COLORS: Color[] = ['W', 'U', 'B', 'R', 'G', 'C'];
const CARD_TYPES: CardType[] = [
	'Creature',
	'Instant',
	'Sorcery',
	'Enchantment',
	'Artifact',
	'Planeswalker',
	'Land',
];
const FORMATS: Array<{ value: Format; label: string }> = [
	{ value: 'commander', label: 'Commander' },
	{ value: 'standard', label: 'Standard' },
	{ value: 'modern', label: 'Modern' },
	{ value: 'pioneer', label: 'Pioneer' },
	{ value: 'legacy', label: 'Legacy' },
	{ value: 'vintage', label: 'Vintage' },
	{ value: 'pauper', label: 'Pauper' },
];

function toggle<T>(list: T[], item: T): T[] {
	return list.includes(item) ? list.filter((entry) => entry !== item) : [...list, item];
}

function parseManaCost(value: string): number | null {
	const parsed = Number.parseInt(value, 10);
	return Number.isNaN(parsed) || parsed < 0 ? null : parsed;
}

interface FilterRailProps {
	filters: FilterState;
	onChange: (filters: FilterState) => void;
}

export default function FilterRail({ filters, onChange }: FilterRailProps) {
	const [isOpen, setIsOpen] = useState(false);
	const id = useId();
	const { colors, cardTypes, colorFilterMode, format, maxCmc } = normalizeFilters(filters);

	return (
		<aside aria-label="Filters" className={cx('rail', isOpen && 'is-open')}>
			<button
				aria-controls={`${id}-fields`}
				aria-expanded={isOpen}
				className="rail-toggle"
				type="button"
				onClick={() => setIsOpen((open) => !open)}
			>
				Filters <span>{isOpen ? 'Hide' : 'Show'}</span>
			</button>
			<div className="rail-fields" id={`${id}-fields`}>
				<fieldset>
					<legend>Colors</legend>
					{COLORS.map((color) => (
						<button
							aria-pressed={colors.includes(color)}
							className="rail-option"
							key={color}
							type="button"
							onClick={() => onChange({ ...filters, colors: toggle(colors, color) })}
						>
							<img alt="" src={MANA_ICONS[color]} />
							{COLOR_NAMES[color]}
						</button>
					))}
					<label className="rail-check">
						<input
							checked={colorFilterMode === 'color'}
							type="checkbox"
							onChange={(event) =>
								onChange({
									...filters,
									colorFilterMode: event.target.checked ? 'color' : 'identity',
								})
							}
						/>
						Go by card color, not color identity
					</label>
				</fieldset>
				<fieldset>
					<legend>Card types</legend>
					<div className="rail-types">
						{CARD_TYPES.map((type) => (
							<button
								aria-pressed={cardTypes.includes(type)}
								className="rail-option"
								key={type}
								type="button"
								onClick={() => onChange({ ...filters, cardTypes: toggle(cardTypes, type) })}
							>
								{type}
							</button>
						))}
					</div>
					{cardTypes.length > 1 && (
						<p className="rail-note">Finds only cards that are all of these at once.</p>
					)}
				</fieldset>
				<label htmlFor={`${id}-cost`}>Highest mana cost</label>
				<input
					id={`${id}-cost`}
					inputMode="numeric"
					min="0"
					placeholder="Any"
					type="number"
					value={maxCmc ?? ''}
					onChange={(event) => onChange({ ...filters, maxCmc: parseManaCost(event.target.value) })}
				/>
				<label htmlFor={`${id}-format`}>Format</label>
				<select
					id={`${id}-format`}
					value={format ?? ''}
					onChange={(event) =>
						onChange({ ...filters, format: (event.target.value || null) as Format | null })
					}
				>
					<option value="">Any format</option>
					{FORMATS.map(({ value, label }) => (
						<option key={value} value={value}>
							{label}
						</option>
					))}
				</select>
				{hasFilters(filters) && (
					<button className="link" type="button" onClick={() => onChange(NO_FILTERS)}>
						Clear filters
					</button>
				)}
			</div>
		</aside>
	);
}
