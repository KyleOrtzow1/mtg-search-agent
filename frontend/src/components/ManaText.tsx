import manaB from '../assets/mana/B.svg';
import manaC from '../assets/mana/C.svg';
import manaG from '../assets/mana/G.svg';
import manaR from '../assets/mana/R.svg';
import manaU from '../assets/mana/U.svg';
import manaW from '../assets/mana/W.svg';
import type { Color } from '../types/generated';

export const MANA_ICONS: Record<Color, string> = {
	W: manaW,
	U: manaU,
	B: manaB,
	R: manaR,
	G: manaG,
	C: manaC,
};

export const COLOR_NAMES: Record<Color, string> = {
	W: 'White',
	U: 'Blue',
	B: 'Black',
	R: 'Red',
	G: 'Green',
	C: 'Colorless',
};

function isColor(symbol: string): symbol is Color {
	return symbol in MANA_ICONS;
}

function ManaSymbol({ symbol }: { symbol: string }) {
	if (isColor(symbol))
		return <img alt={COLOR_NAMES[symbol]} className="pip" src={MANA_ICONS[symbol]} />;
	return <span className={symbol.length > 1 ? 'pip pip-wide' : 'pip pip-text'}>{symbol}</span>;
}

/** Card text or a mana cost, with symbols such as {B} drawn as icons. */
export default function ManaText({ text }: { text: string }) {
	const parts = text.split(/\{([^}]+)\}/);
	return parts.map((part, index) => {
		if (!part) return null;
		// The pattern has one group, so every odd part is a symbol.
		// The parts never reorder, so their position is a safe key.
		if (index % 2 === 1) {
			// biome-ignore lint/suspicious/noArrayIndexKey: see above
			return <ManaSymbol key={index} symbol={part} />;
		}
		// biome-ignore lint/suspicious/noArrayIndexKey: see above
		return <span key={index}>{part}</span>;
	});
}
