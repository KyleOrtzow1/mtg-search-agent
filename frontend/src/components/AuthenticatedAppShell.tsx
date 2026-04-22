import { NavLink, Outlet } from 'react-router-dom';
import { useAuth } from '../auth/AuthProvider';
import UserAvatar from './UserAvatar';
import Button from './ui/Button';

const NAV_ITEMS: ReadonlyArray<{ to: string; label: string; end?: boolean }> = [
	{ to: '/', label: 'Search', end: true },
	{ to: '/history', label: 'History' },
	{ to: '/settings', label: 'Settings' },
];

function navLinkClassName(isActive: boolean): string {
	return [
		'inline-flex items-center justify-center rounded-full px-4 py-2 text-sm font-semibold transition',
		isActive
			? 'bg-surface-container-high text-on-surface shadow-ambient'
			: 'text-on-surface-variant hover:bg-surface-container-high hover:text-on-surface',
	].join(' ');
}

export default function AuthenticatedAppShell() {
	const { user, logout } = useAuth();
	const userName = user?.name.trim() || 'Arcane user';
	const userEmail = user?.email ?? 'Signed in';

	return (
		<div className="mx-auto flex min-h-full max-w-7xl flex-col gap-6">
			<header className="grid gap-4 rounded-[1.75rem] bg-surface-container-low p-4 shadow-ambient lg:grid-cols-[auto_minmax(0,1fr)_auto] lg:items-center lg:gap-5 sm:p-5">
				<div className="min-w-0 grid gap-1">
					<p className="text-xs font-semibold uppercase tracking-[0.14em] text-on-surface-variant">
						Authenticated workspace
					</p>
					<div className="min-w-0">
						<p className="truncate font-display text-xl font-semibold tracking-[-0.02em] text-on-surface sm:text-2xl">
							MTG Arcane AI Search
						</p>
						<p className="hidden text-sm text-on-surface-variant xl:block">
							Search, revisit previous runs, and manage your workspace from one shared app shell.
						</p>
					</div>
				</div>

				<nav aria-label="Primary" className="min-w-0">
					<div className="flex flex-wrap items-center gap-2 lg:justify-center">
						{NAV_ITEMS.map((item) => (
							<NavLink
								key={item.to}
								to={item.to}
								end={item.end}
								className={({ isActive }) => navLinkClassName(isActive)}
							>
								{item.label}
							</NavLink>
						))}
					</div>
				</nav>

				<div className="flex flex-wrap items-center gap-3 lg:justify-end">
					<div className="flex min-w-0 items-center gap-3 rounded-full bg-surface-container-high px-3 py-2">
						<UserAvatar name={userName} className="h-10 w-10 text-xs" />
						<div className="min-w-0">
							<p className="truncate text-sm font-semibold text-on-surface">{userName}</p>
							<p className="hidden truncate text-xs text-on-surface-variant sm:block">
								{userEmail}
							</p>
						</div>
					</div>

					<Button
						aria-label="Sign out of workspace"
						className="whitespace-nowrap"
						type="button"
						onClick={logout}
					>
						Sign out
					</Button>
				</div>
			</header>

			<main className="min-w-0 rounded-[1.75rem] bg-surface-container-low p-4 shadow-ambient sm:p-6">
				<Outlet />
			</main>
		</div>
	);
}
