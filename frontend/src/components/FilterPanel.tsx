import type { CardType, Color, FilterState, Format } from '../types/generated';
import type { ColorFilterMode } from '../types/utils';
import Input from './ui/Input';
import Panel from './ui/Panel';
import Select from './ui/Select';
import ToggleChip from './ui/ToggleChip';

const COLORS: Color[] = ['W', 'U', 'B', 'R', 'G', 'C'];
const FORMATS: Format[] = [
	'commander',
	'standard',
	'modern',
	'pioneer',
	'legacy',
	'vintage',
	'pauper',
];
const CARD_TYPES: CardType[] = [
	'Creature',
	'Instant',
	'Sorcery',
	'Enchantment',
	'Artifact',
	'Planeswalker',
	'Land',
];

const COLOR_MODE_SELECT_ID = 'color-filter-mode';
const FORMAT_SELECT_ID = 'format-filter';
const MAX_CMC_INPUT_ID = 'max-cmc-filter';

interface FilterPanelProps {
	filters: FilterState;
	onChange: (filters: FilterState) => void;
}

export default function FilterPanel({ filters, onChange }: FilterPanelProps) {
	function toggleColor(color: Color) {
		const current = filters.colors ?? [];
		const colors = current.includes(color)
			? current.filter((c) => c !== color)
			: [...current, color];
		onChange({ ...filters, colors });
	}

	function toggleCardType(cardType: CardType) {
		const current = filters.cardTypes ?? [];
		const cardTypes = current.includes(cardType)
			? current.filter((t) => t !== cardType)
			: [...current, cardType];
		onChange({ ...filters, cardTypes });
	}

	return (
		<Panel className="grid gap-4">
			<fieldset className="grid gap-4">
				<legend>Colors</legend>
				<div className="flex flex-wrap gap-3">
					{COLORS.map((color) => (
						<ToggleChip
							key={color}
							selected={(filters.colors ?? []).includes(color)}
							onClick={() => toggleColor(color)}
						>
							{color}
						</ToggleChip>
					))}
				</div>
				<div className="grid max-w-xs gap-2 text-sm text-on-surface-variant">
					<label htmlFor={COLOR_MODE_SELECT_ID}>Mode</label>
					<Select
						id={COLOR_MODE_SELECT_ID}
						value={filters.colorFilterMode ?? 'identity'}
						onChange={(e) =>
							onChange({ ...filters, colorFilterMode: e.target.value as ColorFilterMode })
						}
					>
						<option value="identity">Color Identity</option>
						<option value="color">Color</option>
					</Select>
				</div>
			</fieldset>

			<div className="grid max-w-xs gap-2 text-sm text-on-surface-variant">
				<label htmlFor={FORMAT_SELECT_ID}>Format</label>
				<Select
					id={FORMAT_SELECT_ID}
					value={filters.format ?? ''}
					onChange={(e) => onChange({ ...filters, format: (e.target.value as Format) || null })}
				>
					<option value="">Any</option>
					{FORMATS.map((f) => (
						<option key={f} value={f}>
							{f}
						</option>
					))}
				</Select>
			</div>

			<div className="grid max-w-xs gap-2 text-sm text-on-surface-variant">
				<label htmlFor={MAX_CMC_INPUT_ID}>Max CMC</label>
				<Input
					id={MAX_CMC_INPUT_ID}
					type="number"
					min={0}
					value={filters.maxCmc ?? ''}
					onChange={(e) =>
						onChange({
							...filters,
							maxCmc: e.target.value ? Number(e.target.value) : null,
						})
					}
				/>
			</div>

			<fieldset className="grid gap-4">
				<legend>Card Types</legend>
				<div className="flex flex-wrap gap-3">
					{CARD_TYPES.map((cardType) => (
						<ToggleChip
							key={cardType}
							selected={(filters.cardTypes ?? []).includes(cardType)}
							onClick={() => toggleCardType(cardType)}
						>
							{cardType}
						</ToggleChip>
					))}
				</div>
			</fieldset>
		</Panel>
	);
}
