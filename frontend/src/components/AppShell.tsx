import { type FormEvent, type MouseEvent, useMemo } from 'react';
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../auth/AuthProvider';
import { type SignInReason, useSignInPrompt } from '../auth/SignInPrompt';
import { useSearchContext } from '../search/SearchProvider';
import { SEARCH_BOX_ID, SEARCH_MAX_LENGTH } from '../search/constants';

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

export default function AppShell() {
	const { user, isRestoringSession } = useAuth();
	const { askToSignIn } = useSignInPrompt();
	const { pathname } = useLocation();
	const showSearch = pathname === '/search' || pathname.startsWith('/history/');
	const isSignedOut = !user && !isRestoringSession;

	const guard = useMemo(
		() => (reason: SignInReason) => (event: MouseEvent) => {
			if (!isSignedOut) return;
			event.preventDefault();
			askToSignIn(reason);
		},
		[isSignedOut, askToSignIn]
	);

	return (
		<div className="app">
			<header className="site-header">
				<Link className="site-name" to="/">
					Oracle Search
				</Link>
				{showSearch ? <HeaderSearch /> : <div className="header-gap" />}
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
