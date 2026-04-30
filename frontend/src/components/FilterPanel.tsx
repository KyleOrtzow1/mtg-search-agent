import manaB from '../assets/mana/B.svg';
import manaC from '../assets/mana/C.svg';
import manaG from '../assets/mana/G.svg';
import manaR from '../assets/mana/R.svg';
import manaU from '../assets/mana/U.svg';
import manaW from '../assets/mana/W.svg';
import type { CardType, Color, FilterState, Format } from '../types/generated';
import type { ColorFilterMode } from '../types/utils';
import Input from './ui/Input';
import Select from './ui/Select';
import { cx } from './ui/cx';

const COLORS: Color[] = ['W', 'U', 'B', 'R', 'G', 'C'];
const COLOR_ICONS: Record<Color, string> = {
	W: manaW,
	U: manaU,
	B: manaB,
	R: manaR,
	G: manaG,
	C: manaC,
};
const COLOR_LABELS: Record<Color, string> = {
	W: 'White',
	U: 'Blue',
	B: 'Black',
	R: 'Red',
	G: 'Green',
	C: 'Colorless',
};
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

const COLORS_LABEL_ID = 'colors-filter-label';
const COLOR_MODE_LABEL_ID = 'color-filter-mode-label';
const FORMAT_SELECT_ID = 'format-filter';
const MAX_CMC_INPUT_ID = 'max-cmc-filter';

interface FilterPanelProps {
	filters: FilterState;
	onChange: (filters: FilterState) => void;
	isSearching?: boolean;
}

function formatLabel(format: Format): string {
	return format.charAt(0).toUpperCase() + format.slice(1);
}

export default function FilterPanel({ filters, onChange, isSearching = false }: FilterPanelProps) {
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
		<div className="grid gap-6">
			{isSearching && (
				<div className="flex flex-wrap items-center justify-between gap-3 rounded-[1.25rem] border border-primary/20 bg-surface-container-high px-4 py-3 text-sm text-on-surface-variant">
					<p>Search is live. Any filter changes are being saved now.</p>
					<p className="font-semibold text-secondary">These filters apply to the next search.</p>
				</div>
			)}

			<div className="grid gap-4 xl:grid-cols-[minmax(0,1.45fr)_minmax(14rem,0.9fr)_minmax(12rem,0.7fr)]">
				<fieldset className="grid gap-3 rounded-[1.25rem] border border-outline-variant/16 bg-surface-container px-4 py-4">
					<legend
						className="text-xs font-semibold uppercase tracking-[0.14em] text-on-surface"
						id={COLORS_LABEL_ID}
					>
						Colors
					</legend>
					<div className="flex flex-wrap items-center gap-2.5">
						{COLORS.map((color) => {
							const selected = (filters.colors ?? []).includes(color);

							return (
								<button
									key={color}
									aria-label={COLOR_LABELS[color]}
									aria-pressed={selected}
									className={cx(
										'flex h-8 w-8 items-center justify-center rounded-full bg-transparent p-0 transition',
										selected
											? 'scale-110 opacity-100 shadow-[0_0_0_2px_rgb(208_149_255_/_0.38),0_0_24px_rgb(208_149_255_/_0.24)]'
											: 'opacity-70 hover:opacity-100'
									)}
									title={COLOR_LABELS[color]}
									type="button"
									onClick={() => toggleColor(color)}
								>
									<img
										alt=""
										aria-hidden="true"
										className={cx(
											'h-6 w-6 drop-shadow-[0_1px_2px_rgb(0_0_0_/_0.2)] transition',
											selected && 'drop-shadow-[0_0_10px_rgb(246_243_245_/_0.22)]'
										)}
										src={COLOR_ICONS[color]}
									/>
								</button>
							);
						})}
					</div>
				</fieldset>

				<div className="grid gap-2 rounded-[1.25rem] border border-outline-variant/16 bg-surface-container px-4 py-4">
					<label className="text-sm text-on-surface-variant" htmlFor={FORMAT_SELECT_ID}>
						Format
					</label>
					<Select
						id={FORMAT_SELECT_ID}
						value={filters.format ?? ''}
						onChange={(e) => onChange({ ...filters, format: (e.target.value as Format) || null })}
					>
						<option value="">Any format</option>
						{FORMATS.map((format) => (
							<option key={format} value={format}>
								{formatLabel(format)}
							</option>
						))}
					</Select>
				</div>

				<div className="grid gap-2 rounded-[1.25rem] border border-outline-variant/16 bg-surface-container px-4 py-4">
					<label className="text-sm text-on-surface-variant" htmlFor={MAX_CMC_INPUT_ID}>
						Max CMC
					</label>
					<Input
						id={MAX_CMC_INPUT_ID}
						type="number"
						min={0}
						inputMode="numeric"
						placeholder="Any"
						value={filters.maxCmc ?? ''}
						onChange={(e) =>
							onChange({
								...filters,
								maxCmc: e.target.value ? Number(e.target.value) : null,
							})
						}
					/>
				</div>
			</div>

			<div className="grid gap-4 lg:grid-cols-[auto_minmax(0,1fr)] lg:items-start">
				<fieldset className="grid gap-3 rounded-[1.25rem] border border-outline-variant/16 bg-surface-container px-4 py-4">
					<legend
						className="normal-case tracking-normal text-sm font-medium text-on-surface-variant"
						id={COLOR_MODE_LABEL_ID}
					>
						Mode
					</legend>
					<div className="inline-flex flex-wrap gap-2">
						{(
							[
								['identity', 'Identity'],
								['color', 'Color'],
							] as const
						).map(([value, label]) => {
							const selected = (filters.colorFilterMode ?? 'identity') === value;

							return (
								<button
									key={value}
									aria-pressed={selected}
									className={cx(
										'rounded-full border px-4 py-2 text-sm font-semibold transition',
										selected
											? 'border-primary/40 bg-[linear-gradient(135deg,_rgb(208_149_255_/_0.32),_rgb(199_130_255_/_0.14))] text-on-surface shadow-[0_10px_24px_rgb(208_149_255_/_0.14)]'
											: 'border-outline-variant/20 bg-surface-container-high text-on-surface-variant hover:border-primary/20 hover:text-on-surface'
									)}
									type="button"
									onClick={() =>
										onChange({ ...filters, colorFilterMode: value as ColorFilterMode })
									}
								>
									{label}
								</button>
							);
						})}
					</div>
				</fieldset>

				<div className="grid gap-3 rounded-[1.25rem] border border-outline-variant/16 bg-surface-container px-4 py-4">
					<p className="text-xs font-semibold uppercase tracking-[0.14em] text-on-surface">
						Card Types
					</p>
					<div className="flex flex-wrap gap-2.5">
						{CARD_TYPES.map((cardType) => {
							const selected = (filters.cardTypes ?? []).includes(cardType);

							return (
								<button
									key={cardType}
									aria-pressed={selected}
									className={cx(
										'rounded-full border px-3.5 py-2 text-sm font-medium transition',
										selected
											? 'border-primary/35 bg-[linear-gradient(135deg,_rgb(208_149_255_/_0.3),_rgb(199_130_255_/_0.12))] text-on-surface shadow-[0_10px_24px_rgb(208_149_255_/_0.14)]'
											: 'border-outline-variant/18 bg-surface-container-high text-on-surface-variant hover:border-primary/20 hover:text-on-surface'
									)}
									type="button"
									onClick={() => toggleCardType(cardType)}
								>
									{cardType}
								</button>
							);
						})}
					</div>
				</div>
			</div>
		</div>
	);
}
