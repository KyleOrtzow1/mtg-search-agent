import { BrowserRouter, Link, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './auth/AuthProvider';
import LoginPage from './auth/LoginPage';
import Button from './components/ui/Button';
import Panel from './components/ui/Panel';
import HistoryPage from './pages/HistoryPage';
import SearchPage from './pages/SearchPage';
import SettingsPage from './pages/SettingsPage';

function RequireAuth({ children }: { children: React.ReactNode }) {
	const { user } = useAuth();
	if (!user) return <Navigate to="/login" replace />;
	return <>{children}</>;
}

function Nav() {
	const { user, logout } = useAuth();
	if (!user) return null;
	return (
		<Panel as="nav" className="mb-6 flex flex-wrap items-center gap-2">
			<Link
				className="rounded-full px-3 py-2 text-sm font-semibold text-on-surface-variant transition hover:bg-surface-container-high hover:text-on-surface"
				to="/"
			>
				Search
			</Link>
			<Link
				className="rounded-full px-3 py-2 text-sm font-semibold text-on-surface-variant transition hover:bg-surface-container-high hover:text-on-surface"
				to="/history"
			>
				History
			</Link>
			<Link
				className="rounded-full px-3 py-2 text-sm font-semibold text-on-surface-variant transition hover:bg-surface-container-high hover:text-on-surface"
				to="/settings"
			>
				Settings
			</Link>
			<Button className="ml-auto whitespace-nowrap" type="button" onClick={logout}>
				Logout
			</Button>
		</Panel>
	);
}

export default function App() {
	return (
		<AuthProvider>
			<BrowserRouter>
				<Nav />
				<Routes>
					<Route path="/login" element={<LoginPage />} />
					<Route
						path="/"
						element={
							<RequireAuth>
								<SearchPage />
							</RequireAuth>
						}
					/>
					<Route
						path="/history"
						element={
							<RequireAuth>
								<HistoryPage />
							</RequireAuth>
						}
					/>
					<Route
						path="/settings"
						element={
							<RequireAuth>
								<SettingsPage />
							</RequireAuth>
						}
					/>
				</Routes>
			</BrowserRouter>
		</AuthProvider>
	);
}
