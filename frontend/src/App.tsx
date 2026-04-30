import { BrowserRouter, Navigate, Outlet, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './auth/AuthProvider';
import LoginPage from './auth/LoginPage';
import AuthenticatedAppShell from './components/AuthenticatedAppShell';
import HistoryPage from './pages/HistoryPage';
import SearchPage from './pages/SearchPage';
import SettingsPage from './pages/SettingsPage';

function RequireAuth() {
	const { user, isRestoringSession } = useAuth();

	if (isRestoringSession) {
		return (
			<div className="mx-auto grid min-h-full max-w-xl place-items-center">
				<div className="grid w-full gap-3 rounded-[1.75rem] bg-surface-container-low p-6 shadow-ambient">
					<p className="text-xs font-semibold uppercase tracking-[0.14em] text-on-surface-variant">
						Restoring session
					</p>
					<h1>Loading your workspace</h1>
					<p className="text-sm text-on-surface-variant">
						Checking your saved sign-in so protected routes stay inside the authenticated shell.
					</p>
				</div>
			</div>
		);
	}

	if (!user) return <Navigate to="/login" replace />;
	return <Outlet />;
}

export default function App() {
	return (
		<AuthProvider>
			<BrowserRouter>
				<Routes>
					<Route path="/login" element={<LoginPage />} />
					<Route element={<RequireAuth />}>
						<Route path="/" element={<AuthenticatedAppShell />}>
							<Route index element={<SearchPage />} />
							<Route path="history" element={<HistoryPage />} />
							<Route path="settings" element={<SettingsPage />} />
						</Route>
					</Route>
					<Route path="*" element={<Navigate to="/" replace />} />
				</Routes>
			</BrowserRouter>
		</AuthProvider>
	);
}
