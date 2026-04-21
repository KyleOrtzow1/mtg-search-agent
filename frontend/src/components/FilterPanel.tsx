import type { CardType, Color, FilterState, Format } from '../types/generated';
import type { ColorFilterMode } from '../types/utils';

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
		<div className="grid gap-4 rounded-xl bg-surface-container-low p-4 shadow-ambient">
			<fieldset className="grid gap-4">
				<legend>Colors</legend>
				<div className="flex flex-wrap gap-3">
					{COLORS.map((color) => (
						<label
							key={color}
							className="rounded-full bg-surface-container-high px-3 py-2 text-sm text-on-surface-variant"
						>
							<input
								type="checkbox"
								checked={(filters.colors ?? []).includes(color)}
								onChange={() => toggleColor(color)}
							/>
							{color}
						</label>
					))}
				</div>
				<label className="max-w-xs text-sm text-on-surface-variant">
					Mode:{' '}
					<select
						value={filters.colorFilterMode ?? 'identity'}
						onChange={(e) =>
							onChange({ ...filters, colorFilterMode: e.target.value as ColorFilterMode })
						}
					>
						<option value="identity">Color Identity</option>
						<option value="color">Color</option>
					</select>
				</label>
			</fieldset>

			<label className="max-w-xs text-sm text-on-surface-variant">
				Format:{' '}
				<select
					value={filters.format ?? ''}
					onChange={(e) => onChange({ ...filters, format: (e.target.value as Format) || null })}
				>
					<option value="">Any</option>
					{FORMATS.map((f) => (
						<option key={f} value={f}>
							{f}
						</option>
					))}
				</select>
			</label>

			<label className="max-w-xs text-sm text-on-surface-variant">
				Max CMC:{' '}
				<input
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
			</label>

			<fieldset className="grid gap-4">
				<legend>Card Types</legend>
				<div className="flex flex-wrap gap-3">
					{CARD_TYPES.map((cardType) => (
						<label
							key={cardType}
							className="rounded-full bg-surface-container-high px-3 py-2 text-sm text-on-surface-variant"
						>
							<input
								type="checkbox"
								checked={(filters.cardTypes ?? []).includes(cardType)}
								onChange={() => toggleCardType(cardType)}
							/>
							{cardType}
						</label>
					))}
				</div>
			</fieldset>
		</div>
	);
}
