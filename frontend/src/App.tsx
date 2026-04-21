import { BrowserRouter, Link, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './auth/AuthProvider';
import LoginPage from './auth/LoginPage';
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
		<nav>
			<Link to="/">Search</Link> | <Link to="/history">History</Link> |{' '}
			<Link to="/settings">Settings</Link> |{' '}
			<button type="button" onClick={logout}>
				Logout
			</button>
		</nav>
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
