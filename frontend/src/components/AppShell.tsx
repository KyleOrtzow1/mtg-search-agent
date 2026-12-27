import { type FormEvent, type MouseEvent, useMemo } from 'react';
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../auth/AuthProvider';
import { type SignInReason, useSignInPrompt } from '../auth/SignInPrompt';
import { cx } from '../lib/cx';
import { useSearchContext } from '../search/SearchProvider';
import { SEARCH_BOX_ID, SEARCH_MAX_LENGTH } from '../search/constants';
import { focusSearchBox } from '../search/focusSearchBox';
import FilterRail from './FilterRail';
import Logo from './Logo';

function HeaderSearch() {
	const { query, setQuery, runSearch, isSearching } = useSearchContext();

	function handleSubmit(event: FormEvent) {
		event.preventDefault();
		runSearch(query);
	}

	return (
		<form className="header-search" onSubmit={handleSubmit}>
			<svg
				aria-hidden="true"
				fill="none"
				height="22"
				stroke="currentColor"
				strokeLinecap="round"
				strokeWidth="2.4"
				viewBox="0 0 24 24"
				width="22"
			>
				<circle cx="10.5" cy="10.5" r="6.5" />
				<path d="m15.5 15.5 5 5" />
			</svg>
			<label className="sr-only" htmlFor={SEARCH_BOX_ID}>
				Describe the card
			</label>
			<input
				autoComplete="off"
				id={SEARCH_BOX_ID}
				maxLength={SEARCH_MAX_LENGTH}
				placeholder="Describe the card"
				type="text"
				value={query}
				onChange={(event) => setQuery(event.target.value)}
			/>
			<button disabled={isSearching} type="submit">
				Search
			</button>
		</form>
	);
}

/** The filters on the left, for the search box above. */
export function SearchLayout() {
	return (
		<div className="with-rail">
			<FilterRail />
			<Outlet />
		</div>
	);
}

export default function AppShell() {
	const { user, isRestoringSession } = useAuth();
	const { askToSignIn } = useSignInPrompt();
	const { pathname } = useLocation();
	const { isSearching, startOver } = useSearchContext();
	const isLanding = pathname === '/';
	const isSignedOut = !user && !isRestoringSession;

	const guard = useMemo(
		() => (reason: SignInReason) => (event: MouseEvent) => {
			if (!isSignedOut) return;
			event.preventDefault();
			askToSignIn(reason);
		},
		[isSignedOut, askToSignIn]
	);

	/** The site's name opens an empty search page, or the search that is still running. */
	function openSearch() {
		if (isSearching) return;
		startOver();
		focusSearchBox();
	}

	return (
		<div className="app">
			<header className={cx('site-header', isLanding && 'is-landing')}>
				<Link className="site-name" to="/search" onClick={openSearch}>
					<Logo />
					Spellseek
				</Link>
				{!isLanding && <HeaderSearch />}
				<nav aria-label="Main">
					<NavLink to="/history" onClick={guard('history')}>
						History
					</NavLink>
					<NavLink to="/settings" onClick={guard('settings')}>
						Settings
					</NavLink>
					{isSignedOut && (
						<button className="button" type="button" onClick={() => askToSignIn('account')}>
							Sign in
						</button>
					)}
				</nav>
			</header>
			<Outlet />
		</div>
	);
}
