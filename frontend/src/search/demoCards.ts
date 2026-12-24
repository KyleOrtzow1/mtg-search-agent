import ashnod from '../assets/cards/ashnod.svg';
import blasting from '../assets/cards/blasting.svg';
import dementia from '../assets/cards/dementia.svg';
import feeder from '../assets/cards/feeder.svg';
import market from '../assets/cards/market.svg';
import phyrexian from '../assets/cards/phyrexian.svg';
import rites from '../assets/cards/rites.svg';
import seer from '../assets/cards/seer.svg';
import spawning from '../assets/cards/spawning.svg';
import village from '../assets/cards/village.svg';
import woe from '../assets/cards/woe.svg';
import yahenni from '../assets/cards/yahenni.svg';
import type { TextCardProps } from '../components/TextCard';
import { normalizeFilters } from '../lib/filters';
import type { FilterState } from '../types/generated';

/** Twelve real cards, with drawn stand-in art, that the landing page searches as you type. */
export const DEMO_CARDS = {
	phyrexian: {
		name: 'Phyrexian Altar',
		cost: '{3}',
		type: 'Artifact',
		text: 'Sacrifice a creature: Add one mana of any color.',
		art: phyrexian,
	},
	seer: {
		name: 'Viscera Seer',
		cost: '{B}',
		type: 'Creature — Vampire Wizard',
		text: 'Sacrifice a creature: Scry 1.',
		stats: '1/1',
		frame: 'black',
		art: seer,
	},
	ashnod: {
		name: 'Ashnod’s Altar',
		cost: '{3}',
		type: 'Artifact',
		text: 'Sacrifice a creature: Add {C}{C}.',
		art: ashnod,
	},
	dementia: {
		name: 'Altar of Dementia',
		cost: '{2}',
		type: 'Artifact',
		text: 'Sacrifice a creature: Target player mills cards equal to the sacrificed creature’s power.',
		art: dementia,
	},
	feeder: {
		name: 'Carrion Feeder',
		cost: '{B}',
		type: 'Creature — Zombie',
		text: 'This creature can’t block.\nSacrifice a creature: Put a +1/+1 counter on this creature.',
		stats: '1/1',
		frame: 'black',
		art: feeder,
	},
	yahenni: {
		name: 'Yahenni, Undying Partisan',
		cost: '{2}{B}',
		type: 'Legendary Creature — Aetherborn Vampire',
		text: 'Haste\nWhenever a creature an opponent controls dies, put a +1/+1 counter on Yahenni.\nSacrifice another creature: Yahenni gains indestructible until end of turn.',
		stats: '2/2',
		frame: 'black',
		art: yahenni,
	},
	woe: {
		name: 'Woe Strider',
		cost: '{2}{B}',
		type: 'Creature — Horror',
		text: 'When this creature enters, create a 0/1 white Goat creature token.\nSacrifice another creature: Scry 1.\nEscape—{3}{B}{B}, Exile four other cards from your graveyard.\nThis creature escapes with two +1/+1 counters on it.',
		stats: '3/2',
		frame: 'black',
		art: woe,
	},
	blasting: {
		name: 'Blasting Station',
		cost: '{3}',
		type: 'Artifact',
		text: '{T}, Sacrifice a creature: This artifact deals 1 damage to any target.\nWhenever a creature enters, you may untap this artifact.',
		art: blasting,
	},
	market: {
		name: 'High Market',
		cost: '',
		type: 'Land',
		text: '{T}: Add {C}.\n{T}, Sacrifice a creature: You gain 1 life.',
		frame: 'land',
		art: market,
	},
	spawning: {
		name: 'Spawning Pit',
		cost: '{2}',
		type: 'Artifact',
		text: 'Sacrifice a creature: Put a charge counter on this artifact.\n{1}, Remove two charge counters from this artifact: Create a 2/2 colorless Spawn artifact creature token.',
		art: spawning,
	},
	rites: {
		name: 'Vampiric Rites',
		cost: '{B}',
		type: 'Enchantment',
		text: '{1}{B}, Sacrifice a creature: You gain 1 life and draw a card.',
		frame: 'black',
		art: rites,
	},
	village: {
		name: 'Village Rites',
		cost: '{B}',
		type: 'Instant',
		text: 'As an additional cost to cast this spell, sacrifice a creature.\nDraw two cards.',
		frame: 'black',
		art: village,
	},
} satisfies Record<string, TextCardProps>;

export type DemoCardId = keyof typeof DEMO_CARDS;

export const DEMO_COLUMNS: DemoCardId[][] = [
	['yahenni', 'ashnod', 'village'],
	['market', 'seer', 'spawning'],
	['phyrexian', 'feeder', 'dementia'],
	['blasting', 'rites', 'woe'],
];

export interface DemoSearch {
	text: string;
	fits: DemoCardId[];
}

export const DEMO_SEARCHES: [DemoSearch, ...DemoSearch[]] = [
	{ text: 'Sacrifice a creature for mana', fits: ['phyrexian', 'ashnod'] },
	{ text: 'Black creatures that cost one mana', fits: ['seer', 'feeder'] },
	{ text: 'Mill a player’s whole library', fits: ['dementia'] },
	{ text: 'Draw cards when I sacrifice something', fits: ['rites', 'village'] },
	{ text: 'Creatures that get bigger', fits: ['feeder', 'yahenni'] },
];

const SKIPPED_WORDS = new Set([
	'that',
	'with',
	'when',
	'from',
	'this',
	'card',
	'cards',
	'something',
	'your',
	'mine',
	'have',
	'what',
]);

/** A rough word match, only good enough to light up the demo cards while someone types. */
export function matchDemoCards(typed: string): DemoCardId[] {
	const text = typed.trim().toLowerCase();
	const known = DEMO_SEARCHES.find((search) => search.text.toLowerCase() === text);
	if (known) return known.fits;

	const words = text
		.split(/[^a-z]+/)
		.filter((word) => word.length > 2 && !SKIPPED_WORDS.has(word))
		.map((word) => word.replace(/(es|s|ing)$/, ''));
	const scores = (Object.keys(DEMO_CARDS) as DemoCardId[]).map((id) => {
		const card: TextCardProps = DEMO_CARDS[id];
		const color = card.frame === 'black' ? 'black' : '';
		const haystack = `${card.name} ${card.type} ${card.text} ${color}`.toLowerCase();
		return { id, hits: words.filter((word) => haystack.includes(word)).length };
	});
	const best = Math.max(...scores.map((score) => score.hits));
	return best === 0 ? [] : scores.filter((score) => score.hits === best).map((score) => score.id);
}

function manaValue(cost: string): number {
	return [...cost.matchAll(/\{(\w)\}/g)].reduce(
		(sum, [, symbol]) => sum + (Number(symbol) || 1),
		0
	);
}

/** Keeps the demo cards that pass the filters. Format is ignored. */
export function filterDemoCards(ids: DemoCardId[], filters: FilterState): DemoCardId[] {
	const { colors, cardTypes, maxCmc } = normalizeFilters(filters);
	return ids.filter((id) => {
		const card: TextCardProps = DEMO_CARDS[id];
		// As in a real search, colorless cards fit any choice of colors.
		if (colors.length > 0 && card.frame === 'black' && !colors.includes('B')) return false;
		if (maxCmc !== null && manaValue(card.cost ?? '') > maxCmc) return false;
		return cardTypes.every((type) => card.type.includes(type));
	});
}
