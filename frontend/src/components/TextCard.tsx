import { cx } from '../lib/cx';
import ManaText from './ManaText';

export interface TextCardProps {
	name: string;
	cost: string;
	type: string;
	text: string;
	art?: string | null;
	stats?: string | null;
	frame?: 'plain' | 'black' | 'land';
}

/** A card drawn in the page, used where there is no picture of the real one. */
export default function TextCard({
	name,
	cost,
	type,
	text,
	art,
	stats,
	frame = 'plain',
}: TextCardProps) {
	return (
		<div className={cx('text-card', `text-card-${frame}`)}>
			<div className="text-card-face">
				<div className="text-card-title">
					<span className="text-card-name">{name}</span>
					<span className="mana-cost">
						<ManaText text={cost} />
					</span>
				</div>
				{art ? <img alt="" className="text-card-art" src={art} /> : null}
				<div className="text-card-type">{type}</div>
				<div className="text-card-text">
					{text.split('\n').map((line) => (
						<p key={line}>
							<ManaText text={line} />
						</p>
					))}
				</div>
				{stats && <div className="text-card-stats">{stats}</div>}
			</div>
		</div>
	);
}
