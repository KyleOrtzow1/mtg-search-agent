/**
 * The Spellseek mark: a tilted card whose two lines of text leave an S. It is decorative, so put
 * the site's name beside it. public/favicon.svg is the same drawing with thicker lines, for tabs.
 */
export default function Logo() {
	return (
		<svg aria-hidden="true" height="30" viewBox="10 2 44 60" width="22">
			<g transform="translate(32 32) rotate(9) scale(0.95) translate(-32 -32)">
				<path d="M24 17.25H52V27.75H24ZM40 36.25H12V46.75H40Z" fill="#34527c" />
				<path
					d="M18 4H46A6 6 0 0 1 52 10V18.25H30.75A4.25 4.25 0 0 0 30.75 26.75H52V54A6 6 0 0 1 46 60H18A6 6 0 0 1 12 54V45.75H33.25A4.25 4.25 0 0 0 33.25 37.25H12V10A6 6 0 0 1 18 4Z"
					fill="var(--accent)"
				/>
			</g>
		</svg>
	);
}
