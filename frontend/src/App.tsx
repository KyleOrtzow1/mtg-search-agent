import { BrowserRouter, Navigate, Outlet, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './auth/AuthProvider';
import { SignInPromptProvider, useSignInPrompt } from './auth/SignInPrompt';
import AppShell from './components/AppShell';
import HistoryPage from './pages/HistoryPage';
import LandingPage from './pages/LandingPage';
import PastSearchPage from './pages/PastSearchPage';
import SearchPage from './pages/SearchPage';
import SettingsPage from './pages/SettingsPage';
import { SearchProvider } from './search/SearchProvider';

function RequireAuth({ title }: { title: string }) {
	const { user, isRestoringSession } = useAuth();
	const { askToSignIn } = useSignInPrompt();

	if (user) return <Outlet />;
	return (
		<main className="page">
			<h1>{title}</h1>
			{isRestoringSession ? (
				<p className="muted">Loading</p>
			) : (
				<>
					<p className="muted">This page belongs to your account. Sign in to open it.</p>
					<button className="button" type="button" onClick={() => askToSignIn('account')}>
						Sign in
					</button>
				</>
			)}
		</main>
	);
}

export default function App() {
	return (
		<BrowserRouter>
			<AuthProvider>
				<SignInPromptProvider>
					<SearchProvider>
						<Routes>
							<Route element={<AppShell />}>
								<Route index element={<LandingPage />} />
								<Route path="search" element={<SearchPage />} />
								<Route element={<RequireAuth title="Your searches" />}>
									<Route path="history" element={<HistoryPage />} />
									<Route path="history/:sessionId" element={<PastSearchPage />} />
								</Route>
								<Route element={<RequireAuth title="Settings" />}>
									<Route path="settings" element={<SettingsPage />} />
								</Route>
							</Route>
							<Route path="*" element={<Navigate to="/" replace />} />
						</Routes>
					</SearchProvider>
				</SignInPromptProvider>
			</AuthProvider>
		</BrowserRouter>
	);
}
