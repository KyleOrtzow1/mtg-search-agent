import { NavLink, Outlet } from 'react-router-dom';
import { useAuth } from '../auth/AuthProvider';
import Button from './ui/Button';

const NAV_ITEMS: ReadonlyArray<{ to: string; label: string; end?: boolean }> = [
	{ to: '/', label: 'Search', end: true },
	{ to: '/history', label: 'History' },
	{ to: '/settings', label: 'Settings' },
];

function navLinkClassName(isActive: boolean): string {
	return [
		'flex items-center justify-between rounded-2xl px-4 py-3 text-sm font-semibold transition',
		isActive
			? 'bg-surface-container-high text-on-surface shadow-ambient'
			: 'text-on-surface-variant hover:bg-surface-container-high hover:text-on-surface',
	].join(' ');
}

export default function AuthenticatedAppShell() {
	const { user, logout } = useAuth();
	const userInitial = user?.name.trim().charAt(0).toUpperCase() ?? 'A';

	return (
		<div className="mx-auto flex min-h-full max-w-7xl flex-col gap-6">
			<header className="grid gap-4 rounded-[1.75rem] bg-surface-container-low p-5 shadow-ambient sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center sm:p-6">
				<div className="grid gap-3">
					<p className="text-xs font-semibold uppercase tracking-[0.14em] text-on-surface-variant">
						Authenticated workspace
					</p>
					<div className="grid gap-2">
						<p className="font-display text-3xl font-semibold tracking-[-0.02em] text-on-surface sm:text-4xl">
							MTG Arcane AI Search
						</p>
						<p className="max-w-2xl text-sm text-on-surface-variant sm:text-base">
							Search, revisit previous runs, and manage your workspace from one shared app shell.
						</p>
					</div>
				</div>

				<div className="flex flex-wrap items-center gap-3 sm:justify-end">
					<div className="flex items-center gap-3 rounded-2xl bg-surface-container-high px-3 py-2.5">
						<div className="flex h-11 w-11 items-center justify-center rounded-full bg-primary text-sm font-bold text-on-primary">
							{userInitial}
						</div>
						<div className="min-w-0">
							<p className="truncate text-sm font-semibold text-on-surface">{user?.name}</p>
							<p className="truncate text-xs text-on-surface-variant">{user?.email}</p>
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

			<div className="grid gap-6 lg:grid-cols-[16rem_minmax(0,1fr)] lg:items-start">
				<nav
					aria-label="Primary"
					className="rounded-[1.75rem] bg-surface-container-low p-3 shadow-ambient lg:sticky lg:top-4"
				>
					<div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-1">
						{NAV_ITEMS.map((item) => (
							<NavLink
								key={item.to}
								to={item.to}
								end={item.end}
								className={({ isActive }) => navLinkClassName(isActive)}
							>
								<span>{item.label}</span>
								<span className="text-xs uppercase tracking-[0.12em] text-on-surface-variant">
									Route
								</span>
							</NavLink>
						))}
					</div>
				</nav>

				<main className="min-w-0 rounded-[1.75rem] bg-surface-container-low p-4 shadow-ambient sm:p-6">
					<Outlet />
				</main>
			</div>
		</div>
	);
}
