import type { Card, SearchResultItem } from '../types/generated';
import type { ResultCardItem } from '../types/results';

type CardImages = Pick<Card, 'image_uris' | 'card_faces'>;
type ImageSize = 'art_crop' | 'normal' | 'large' | 'small' | 'png' | 'border_crop';

function pickImage(card: CardImages, order: ImageSize[], face = 0): string | null {
	// Two-sided cards keep their pictures on the faces, single-sided cards on the card.
	const sources = [card.card_faces?.[face]?.image_uris, card.image_uris];
	for (const images of sources) {
		for (const size of order) {
			const url = images?.[size];
			if (url) return url;
		}
	}
	return null;
}

export function artUrl(card: CardImages): string | null {
	return pickImage(card, ['art_crop', 'normal', 'small']);
}

export function cardImageUrl(card: CardImages, face = 0): string | null {
	return pickImage(card, ['normal', 'large', 'png', 'border_crop', 'small'], face);
}

/** A picture of the whole card for places where it is about the size of a stamp. */
export function smallCardImageUrl(card: CardImages): string | null {
	return pickImage(card, ['small', 'normal', 'large', 'png', 'border_crop']);
}

/** True when the card has a separate picture for its other side. */
export function hasTwoSides(card: CardImages): boolean {
	return (card.card_faces ?? []).filter((face) => face.image_uris).length > 1;
}

type CardWords = Pick<Card, 'type_line' | 'oracle_text' | 'card_faces'>;

/** The type and rules text of the side that is showing, or of the whole card. */
export function cardWords(card: CardWords & CardImages, face = 0): { type: string; text: string } {
	const side = hasTwoSides(card) ? card.card_faces?.[face] : undefined;
	const allFaces = (card.card_faces ?? []).map((part) => part.oracle_text).filter(Boolean);
	return {
		type: side?.type_line || card.type_line,
		text: side?.oracle_text || card.oracle_text || allFaces.join('\n'),
	};
}

export function manaCost(card: Pick<Card, 'mana_cost' | 'card_faces'>): string {
	return card.mana_cost || card.card_faces?.[0]?.mana_cost || '';
}

export function scryfallCardUrl(name: string): string {
	return scryfallSearchUrl(`!"${name}"`);
}

export function scryfallSearchUrl(query: string): string {
	return `https://scryfall.com/search?q=${encodeURIComponent(query)}`;
}

export function fromSavedResult(item: SearchResultItem, insertionIndex: number): ResultCardItem {
	const { card_id, mana_cost, oracle_text, card_faces, ...rest } = item;
	return {
		...rest,
		id: card_id,
		mana_cost: mana_cost || undefined,
		oracle_text: oracle_text || undefined,
		card_faces: card_faces ?? undefined,
		evaluationState: 'evaluated',
		insertionIndex,
	};
}
