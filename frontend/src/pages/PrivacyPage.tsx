import { Link } from 'react-router-dom';
import { getContactEmail } from '../config/env';

const ISSUES_URL = 'https://github.com/KyleOrtzow1/mtg-search-agent/issues';

export default function PrivacyPage() {
	const email = getContactEmail();
	return (
		<main className="page page-narrow prose">
			<h1>Privacy</h1>
			<p>
				Spellseek finds Magic cards from a description. This page says what it knows about you, who
				else sees it, and how to get rid of it. Last changed December 26, 2026.
			</p>

			<section>
				<h2>What is kept</h2>
				<ul>
					<li>
						<b>From Google, when you sign in:</b> your name, email address, the address of your
						profile picture, and an ID number for your Google account. Spellseek never sees your
						password and can’t read your mail, files or contacts.
					</li>
					<li>
						<b>Your searches:</b> what you typed, the filters you chose, the cards that came back,
						and what the search cost to run.
					</li>
					<li>
						<b>Your default filters</b>, if you change them.
					</li>
					<li>
						<b>Server logs:</b> the internet address, browser type, page and time of each visit, and
						details of errors. Old entries are overwritten as new ones arrive.
					</li>
					<li>
						<b>Visit counts:</b> which pages are opened, how fast they load, the site that linked
						here, and the visitor’s country, browser and type of device. Cloudflare collects these
						without cookies and shows them as totals. They aren’t linked to your account or your
						searches.
					</li>
				</ul>
				<p>
					This is used to run your searches, show you your history, see how many people visit, and
					stop people running up costs or breaking the site. There are no ads, and nothing is sold.
				</p>
			</section>

			<section>
				<h2>Who else sees it</h2>
				<ul>
					<li>
						<b>OpenRouter</b> gets the text and filters of your search, and passes them to the
						companies whose AI models do the work, such as OpenAI, Google and DeepSeek. They aren’t
						told who you are, so leave personal details out of your searches.
					</li>
					<li>
						<b>Google</b> handles signing in, on its own page. It learns that you use Spellseek when
						you choose to sign in, not before.
					</li>
					<li>
						<b>Cloudflare</b> carries all traffic between your browser and the site, and counts
						visits.
					</li>
					<li>
						<b>Scryfall</b> supplies the card pictures, which your browser loads from it directly.
					</li>
				</ul>
				<p>
					The person who runs Spellseek can see accounts and searches. They would otherwise share
					them only if the law required it.
				</p>
			</section>

			<section>
				<h2>Cookies</h2>
				<p>
					One cookie keeps you signed in for up to 7 days after your last visit. Your browser also
					remembers whether you were signed in, so the right page opens first. Google and Cloudflare
					may set their own cookies for signing in and security.
				</p>
			</section>

			<section>
				<h2>Deleting your account</h2>
				<p>
					Your account and searches are kept until you delete them. You can do that yourself at the
					bottom of <Link to="/settings">Settings</Link>. It removes your details, searches and
					filters from the site’s database right away.
				</p>
				<p>
					One thing stays a little longer: the time and cost of your searches from the last 24
					hours, under a scrambled ID. Otherwise deleting an account would be a way around the daily
					search limit. It is removed the first time anyone searches after those 24 hours are up.
				</p>
			</section>

			<section>
				<h2>Questions</h2>
				<p>
					{email ? (
						<>
							Write to <a href={`mailto:${email}`}>{email}</a>
						</>
					) : (
						<>
							Ask on <a href={ISSUES_URL}>GitHub</a>, where anyone can read what you write,
						</>
					)}{' '}
					to ask about your data, or to have it deleted if you can’t sign in. If this page changes,
					the date at the top changes too.
				</p>
			</section>
		</main>
	);
}
