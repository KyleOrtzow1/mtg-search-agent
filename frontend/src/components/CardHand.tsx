import { cx } from '../lib/cx';
import type { CardResult } from '../types/generated';
import CardPicture from './CardPicture';

interface CardHandProps {
	cards: CardResult[];
	isSmall?: boolean;
}

/** The top cards of a search, held like a hand. Decoration, so screen readers skip it. */
export default function CardHand({ cards, isSmall = false }: CardHandProps) {
	const middle = (cards.length - 1) / 2;
	return (
		<span aria-hidden="true" className={cx('hand', isSmall && 'hand-small')}>
			{cards.map((card, index) => {
				const fromMiddle = index - middle;
				const drop = fromMiddle ** 2 * 2.5;
				return (
					<span
						key={card.id}
						style={{ transform: `rotate(${fromMiddle * 5.5}deg) translateY(${drop}%)` }}
					>
						<CardPicture card={card} isSmall={isSmall} />
					</span>
				);
			})}
		</span>
	);
}
