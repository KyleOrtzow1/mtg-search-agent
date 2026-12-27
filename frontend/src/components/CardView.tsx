import { useEffect, useRef, useState } from 'react';
import { artUrl, cardWords, hasTwoSides, manaCost, scryfallCardUrl } from '../lib/cards';
import { cx } from '../lib/cx';
import type { ResultCardItem } from '../types/results';
import CardPicture from './CardPicture';
import ManaText from './ManaText';

interface CardDetailsProps {
	card: ResultCardItem;
	isPicked: boolean;
	onTogglePick: () => void;
}

function CardDetails({ card, isPicked, onTogglePick }: CardDetailsProps) {
	const [face, setFace] = useState(0);
	const { type, text } = cardWords(card, face);

	return (
		<div className="card-view-body">
			<div className="card-view-picture">
				<CardPicture card={card} face={face} />
			</div>
			<div className="card-view-words">
				<h2>{card.name}</h2>
				<p className="card-view-type">
					{type}
					<span className="mana-cost">
						<ManaText text={manaCost(card)} />
					</span>
				</p>
				<p className="card-view-why">
					<b className="score">{card.power_score ?? 0}</b>
					{card.reasoning}
				</p>
				{text && (
					<section className="card-view-rules">
						<h3>What the card says</h3>
						{text.split('\n').map((line) => (
							<p key={line}>
								<ManaText text={line} />
							</p>
						))}
					</section>
				)}
				<div className="card-view-actions">
					<button
						aria-pressed={isPicked}
						className="button-outline"
						type="button"
						onClick={onTogglePick}
					>
						{isPicked ? 'Picked' : 'Pick this card'}
					</button>
					{hasTwoSides(card) && (
						<button
							className="button-outline"
							type="button"
							onClick={() => setFace((current) => (current === 0 ? 1 : 0))}
						>
							Turn card over
						</button>
					)}
					<a
						className="button-outline"
						href={scryfallCardUrl(card.name)}
						rel="noopener noreferrer"
						target="_blank"
					>
						See on Scryfall
					</a>
				</div>
			</div>
		</div>
	);
}

interface CardViewProps {
	/** All the cards that fit, in the order of the list. */
	cards: ResultCardItem[];
	card: ResultCardItem;
	pickedIds: ReadonlySet<string>;
	onShow: (id: string) => void;
	onClose: () => void;
	onTogglePick: (id: string) => void;
}

/** One card, large, with the rest of the list a step away. */
export default function CardView({
	cards,
	card,
	pickedIds,
	onShow,
	onClose,
	onTogglePick,
}: CardViewProps) {
	const closeRef = useRef<HTMLButtonElement>(null);
	const stripRef = useRef<HTMLUListElement>(null);
	const position = cards.findIndex((other) => other.id === card.id);
	const previousId = cards.at(position - 1)?.id ?? card.id;
	const nextId = cards.at((position + 1) % cards.length)?.id ?? card.id;

	useEffect(() => {
		closeRef.current?.focus({ preventScroll: true });
	}, []);

	// Keeps the open card's thumbnail in sight, without moving the page.
	// biome-ignore lint/correctness/useExhaustiveDependencies: runs for each card shown
	useEffect(() => {
		const strip = stripRef.current;
		const thumbnail = strip?.querySelector<HTMLElement>('[aria-current="true"]');
		if (!strip || !thumbnail) return;
		strip.scrollLeft = thumbnail.offsetLeft - (strip.clientWidth - thumbnail.offsetWidth) / 2;
	}, [card.id]);

	useEffect(() => {
		function handleKey(event: KeyboardEvent) {
			const isTyping = event.target instanceof Element && event.target.closest('input, select');
			if (isTyping || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
			if (event.key === 'Escape') onClose();
			else if (event.key === 'ArrowLeft') onShow(previousId);
			else if (event.key === 'ArrowRight') onShow(nextId);
		}
		document.addEventListener('keydown', handleKey);
		return () => document.removeEventListener('keydown', handleKey);
	}, [previousId, nextId, onShow, onClose]);

	return (
		<main aria-label={card.name} className="card-view">
			<div className="card-view-bar">
				<button className="button-outline" ref={closeRef} type="button" onClick={onClose}>
					All cards
				</button>
				<button className="button-outline" type="button" onClick={() => onShow(previousId)}>
					Previous
				</button>
				<b aria-live="polite">
					{position + 1} of {cards.length}
				</b>
				<button className="button-outline" type="button" onClick={() => onShow(nextId)}>
					Next
				</button>
			</div>
			<CardDetails
				card={card}
				isPicked={pickedIds.has(card.id)}
				key={card.id}
				onTogglePick={() => onTogglePick(card.id)}
			/>
			<ul className="card-strip" ref={stripRef}>
				{cards.map((other) => {
					const art = artUrl(other);
					return (
						<li key={other.id}>
							<button
								aria-current={other.id === card.id || undefined}
								aria-label={other.name}
								className={cx(!art && 'no-art')}
								type="button"
								onClick={() => onShow(other.id)}
							>
								{art && <img alt="" loading="lazy" src={art} />}
							</button>
						</li>
					);
				})}
			</ul>
		</main>
	);
}
