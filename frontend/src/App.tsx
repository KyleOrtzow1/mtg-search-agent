import { BrowserRouter, Navigate, Outlet, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth, wasSignedIn } from './auth/AuthProvider';
import { SignInPromptProvider, useSignInPrompt } from './auth/SignInPrompt';
import type { GoogleReturn } from './auth/googleRedirect';
import AppShell, { SearchLayout } from './components/AppShell';
import HistoryPage from './pages/HistoryPage';
import LandingPage from './pages/LandingPage';
import PastSearchPage from './pages/PastSearchPage';
import PrivacyPage from './pages/PrivacyPage';
import SearchPage from './pages/SearchPage';
import SettingsPage from './pages/SettingsPage';
import { SearchProvider, useSearchContext } from './search/SearchProvider';

/** The landing page greets visitors. Signed-in users go straight to the search page. */
function Entry() {
	const { user, isRestoringSession } = useAuth();
	const { isAsking } = useSignInPrompt();
	const { isStartingSearch } = useSearchContext();

	// After a search or a sign-in started here, those open the next page themselves.
	if (user && !isStartingSearch && !isAsking) return <Navigate to="/search" replace />;
	// Someone who was signed in last time most likely still is, so don't flash the landing page.
	if (isRestoringSession && wasSignedIn()) return null;
	return <LandingPage />;
}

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

export default function App({ googleReturn }: { googleReturn: GoogleReturn | null }) {
	return (
		<BrowserRouter>
			<AuthProvider googleReturn={googleReturn}>
				<SignInPromptProvider googleReturn={googleReturn}>
					<SearchProvider draft={googleReturn?.search ?? null}>
						<Routes>
							<Route element={<AppShell />}>
								<Route index element={<Entry />} />
								<Route path="privacy" element={<PrivacyPage />} />
								<Route element={<SearchLayout />}>
									<Route path="search" element={<SearchPage />} />
								</Route>
								<Route element={<RequireAuth title="Your searches" />}>
									<Route element={<SearchLayout />}>
										<Route path="history" element={<HistoryPage />} />
										<Route path="history/:sessionId" element={<PastSearchPage />} />
									</Route>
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
