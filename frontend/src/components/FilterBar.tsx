import { useEffect, useId, useRef, useState } from 'react';
import { cx } from '../lib/cx';
import { NO_FILTERS, hasFilters, normalizeFilters } from '../lib/filters';
import { useSearchContext } from '../search/SearchProvider';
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
const FORMAT_NAMES: Record<Format, string> = {
	commander: 'Commander',
	standard: 'Standard',
	modern: 'Modern',
	pioneer: 'Pioneer',
	legacy: 'Legacy',
	vintage: 'Vintage',
	pauper: 'Pauper',
};

function toggle<T>(list: T[], item: T): T[] {
	return list.includes(item) ? list.filter((entry) => entry !== item) : [...list, item];
}

function parseManaCost(value: string): number | null {
	const parsed = Number.parseInt(value, 10);
	return Number.isNaN(parsed) || parsed < 0 ? null : parsed;
}

/** The chosen filters in a few words, for when the controls are folded away. */
function describeFilters(filters: FilterState): string {
	const { colors, cardTypes, format, maxCmc } = normalizeFilters(filters);
	return [
		...colors.map((color) => COLOR_NAMES[color]),
		...cardTypes,
		maxCmc !== null && `Cost up to ${maxCmc}`,
		format && FORMAT_NAMES[format],
	]
		.filter(Boolean)
		.join(', ');
}

interface CardTypeMenuProps {
	cardTypes: CardType[];
	onChange: (cardTypes: CardType[]) => void;
}

function CardTypeMenu({ cardTypes, onChange }: CardTypeMenuProps) {
	const [isOpen, setIsOpen] = useState(false);
	const menuRef = useRef<HTMLFieldSetElement>(null);
	const buttonRef = useRef<HTMLButtonElement>(null);
	const id = useId();

	useEffect(() => {
		if (!isOpen) return;
		function closeFromOutside(event: Event) {
			if (!menuRef.current?.contains(event.target as Node)) setIsOpen(false);
		}
		function closeOnEscape(event: KeyboardEvent) {
			if (event.key !== 'Escape') return;
			setIsOpen(false);
			buttonRef.current?.focus();
		}
		document.addEventListener('pointerdown', closeFromOutside);
		document.addEventListener('focusin', closeFromOutside);
		document.addEventListener('keydown', closeOnEscape);
		return () => {
			document.removeEventListener('pointerdown', closeFromOutside);
			document.removeEventListener('focusin', closeFromOutside);
			document.removeEventListener('keydown', closeOnEscape);
		};
	}, [isOpen]);

	return (
		<fieldset className="type-menu" ref={menuRef}>
			<legend className="sr-only">Card types</legend>
			<button
				aria-controls={id}
				aria-expanded={isOpen}
				className={cx('filter-control', cardTypes.length > 0 && 'is-set')}
				ref={buttonRef}
				type="button"
				onClick={() => setIsOpen((open) => !open)}
			>
				{cardTypes.length > 0 ? cardTypes.join(' + ') : 'Any card type'}
			</button>
			{isOpen && (
				<div className="type-menu-list" id={id}>
					{CARD_TYPES.map((type) => (
						<label key={type}>
							<input
								checked={cardTypes.includes(type)}
								type="checkbox"
								onChange={() => onChange(toggle(cardTypes, type))}
							/>
							{type}
						</label>
					))}
					{cardTypes.length > 1 && <p>Finds only cards that are all of these at once.</p>}
				</div>
			)}
		</fieldset>
	);
}

/** The search filters in a row, shown wherever there is a search box. */
export default function FilterBar() {
	const { filters, updateFilters } = useSearchContext();
	const [isOpen, setIsOpen] = useState(false);
	const id = useId();
	const { colors, cardTypes, colorFilterMode, format, maxCmc } = normalizeFilters(filters);

	return (
		<section aria-label="Filters" className={cx('filter-bar', isOpen && 'is-open')}>
			<button
				aria-controls={id}
				aria-expanded={isOpen}
				className="filter-toggle"
				type="button"
				onClick={() => setIsOpen((open) => !open)}
			>
				<b>Filters</b>
				<span>{describeFilters(filters) || 'None'}</span>
			</button>
			<div className="filter-controls" id={id}>
				<fieldset className="filter-colors">
					<legend className="sr-only">Colors</legend>
					{COLORS.map((color) => (
						<button
							aria-label={COLOR_NAMES[color]}
							aria-pressed={colors.includes(color)}
							key={color}
							title={COLOR_NAMES[color]}
							type="button"
							onClick={() => updateFilters({ ...filters, colors: toggle(colors, color) })}
						>
							<img alt="" src={MANA_ICONS[color]} />
						</button>
					))}
				</fieldset>
				{colors.length > 0 && (
					<select
						aria-label="Match colors by"
						className="filter-control"
						value={colorFilterMode}
						onChange={(event) =>
							updateFilters({
								...filters,
								colorFilterMode: event.target.value === 'color' ? 'color' : 'identity',
							})
						}
					>
						<option value="identity">By color identity</option>
						<option value="color">By card color</option>
					</select>
				)}
				<CardTypeMenu
					cardTypes={cardTypes}
					onChange={(types) => updateFilters({ ...filters, cardTypes: types })}
				/>
				<label className={cx('filter-control', maxCmc !== null && 'is-set')}>
					Highest mana cost
					<input
						inputMode="numeric"
						min="0"
						placeholder="Any"
						type="number"
						value={maxCmc ?? ''}
						onChange={(event) =>
							updateFilters({ ...filters, maxCmc: parseManaCost(event.target.value) })
						}
					/>
				</label>
				<select
					aria-label="Format"
					className={cx('filter-control', format && 'is-set')}
					value={format ?? ''}
					onChange={(event) =>
						updateFilters({ ...filters, format: (event.target.value || null) as Format | null })
					}
				>
					<option value="">Any format</option>
					{Object.entries(FORMAT_NAMES).map(([value, name]) => (
						<option key={value} value={value}>
							{name}
						</option>
					))}
				</select>
				{hasFilters(filters) && (
					<button className="link" type="button" onClick={() => updateFilters(NO_FILTERS)}>
						Clear filters
					</button>
				)}
			</div>
		</section>
	);
}
