import { useId, useState } from 'react';
import { cx } from '../lib/cx';
import {
	CARD_TYPES,
	COLORS,
	COLOR_NAMES,
	FORMAT_NAMES,
	NO_FILTERS,
	describeFilters,
	hasFilters,
	normalizeFilters,
	parseManaCost,
	toggle,
} from '../lib/filters';
import { useSearchContext } from '../search/SearchProvider';
import { focusSearchBox } from '../search/focusSearchBox';
import type { Format } from '../types/generated';
import { MANA_ICONS } from './ManaText';

/** The search filters down the left side, folded up above the page in narrow windows. */
export default function FilterRail() {
	const { filters, updateFilters: onChange, query, runSearch, isSearching } = useSearchContext();
	const [isOpen, setIsOpen] = useState(false);
	const id = useId();
	const { colors, cardTypes, colorFilterMode, format, maxCmc } = normalizeFilters(filters);

	function search() {
		if (query.trim()) runSearch(query);
		else focusSearchBox();
	}

	return (
		<aside aria-label="Filters" className={cx('rail', isOpen && 'is-open')}>
			<button
				aria-controls={`${id}-fields`}
				aria-expanded={isOpen}
				className="rail-toggle"
				type="button"
				onClick={() => setIsOpen((open) => !open)}
			>
				<b>Filters for next search</b>
				<span>{describeFilters(filters) || 'None'}</span>
			</button>
			<div className="rail-fields" id={`${id}-fields`}>
				<h2>Filters for your next search</h2>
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
					{Object.entries(FORMAT_NAMES).map(([value, name]) => (
						<option key={value} value={value}>
							{name}
						</option>
					))}
				</select>
				<button className="button" disabled={isSearching} type="button" onClick={search}>
					Search with these
				</button>
				{hasFilters(filters) && (
					<button className="link" type="button" onClick={() => onChange(NO_FILTERS)}>
						Clear filters
					</button>
				)}
			</div>
		</aside>
	);
}
