import { useSearchContext } from '../search/SearchProvider';
import { DEMO_SEARCHES } from '../search/demoCards';

interface ExampleSearchesProps {
	/** Runs after an example is put in the search box. */
	onChoose?: () => void;
}

export default function ExampleSearches({ onChoose }: ExampleSearchesProps) {
	const { setQuery } = useSearchContext();
	return (
		<section className="quick-list">
			<h2>Try one</h2>
			<ul>
				{DEMO_SEARCHES.slice(0, 4).map(({ text }) => (
					<li key={text}>
						<button
							type="button"
							onClick={() => {
								setQuery(text);
								onChoose?.();
							}}
						>
							{text}
						</button>
					</li>
				))}
			</ul>
		</section>
	);
}
