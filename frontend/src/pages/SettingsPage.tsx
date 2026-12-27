import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ApiError, apiClient } from '../api/client';
import { useAuth } from '../auth/AuthProvider';
import { useSearchContext } from '../search/SearchProvider';
import type { UsageSummary } from '../types/generated';

const USAGE_WINDOWS: Array<{ key: keyof UsageSummary; label: string }> = [
	{ key: 'last_24_hours', label: 'Last 24 hours' },
	{ key: 'last_7_days', label: 'Last 7 days' },
	{ key: 'last_30_days', label: 'Last 30 days' },
	{ key: 'all_time', label: 'All time' },
];

function DeleteAccount({ onDeleted }: { onDeleted: () => void }) {
	const [step, setStep] = useState<'idle' | 'confirming' | 'deleting'>('idle');
	const [error, setError] = useState<string | null>(null);

	async function deleteAccount() {
		setStep('deleting');
		setError(null);
		try {
			await apiClient.delete('/api/auth/me');
		} catch (err) {
			setError(
				err instanceof ApiError && err.status === 409
					? err.message
					: 'Your account was not deleted. Please try again.'
			);
			setStep('confirming');
			return;
		}
		onDeleted();
	}

	return (
		<section>
			<h2>Delete account</h2>
			<p className="muted">
				This removes your details, searches and filters for good.{' '}
				<Link className="link" to="/privacy">
					What Spellseek keeps about you
				</Link>
			</p>
			{error && <p role="alert">{error}</p>}
			<div className="delete-account">
				{step === 'idle' ? (
					<button className="button-outline" type="button" onClick={() => setStep('confirming')}>
						Delete account
					</button>
				) : (
					<>
						<button
							className="button button-danger"
							disabled={step === 'deleting'}
							type="button"
							onClick={deleteAccount}
						>
							{step === 'deleting' ? 'Deleting' : 'Yes, delete everything'}
						</button>
						<button
							// biome-ignore lint/a11y/noAutofocus: the button that had focus is gone, and this is the safe choice
							autoFocus
							className="button-outline"
							disabled={step === 'deleting'}
							type="button"
							onClick={() => {
								setStep('idle');
								setError(null);
							}}
						>
							Keep my account
						</button>
					</>
				)}
			</div>
		</section>
	);
}

export default function SettingsPage() {
	const { user, logout } = useAuth();
	const { setQuery } = useSearchContext();
	const navigate = useNavigate();
	const [usage, setUsage] = useState<UsageSummary | null>(null);
	const [hasFailed, setHasFailed] = useState(false);

	useEffect(() => {
		let isCancelled = false;
		apiClient
			.get<UsageSummary>('/api/usage/summary')
			.then((summary) => {
				if (!isCancelled) setUsage(summary);
			})
			.catch(() => {
				if (!isCancelled) setHasFailed(true);
			});
		return () => {
			isCancelled = true;
		};
	}, []);

	function signOut() {
		setQuery('');
		navigate('/');
		logout();
	}

	return (
		<main className="page page-narrow">
			<h1>Settings</h1>
			<section>
				<h2>Account</h2>
				<div className="account">
					<div>
						<b>{user?.name.trim() || user?.email}</b>
						<span className="muted">{user?.email}, signed in with Google</span>
					</div>
					<button className="button-outline" type="button" onClick={signOut}>
						Sign out
					</button>
				</div>
			</section>
			<section>
				<h2>Usage</h2>
				{hasFailed && (
					<p className="muted" role="alert">
						Your usage did not load. Refresh the page to try again.
					</p>
				)}
				{!hasFailed && !usage && <p className="muted">Loading</p>}
				{usage && (
					<>
						<p className="muted">What your searches have used so far.</p>
						<table className="usage">
							<thead>
								<tr>
									<th scope="col">Period</th>
									<th scope="col">Tokens</th>
									<th scope="col">Cost</th>
								</tr>
							</thead>
							<tbody>
								{USAGE_WINDOWS.map(({ key, label }) => (
									<tr key={key}>
										<th scope="row">{label}</th>
										<td>{usage[key].total_tokens.toLocaleString()}</td>
										<td>${usage[key].total_cost_usd.toFixed(4)}</td>
									</tr>
								))}
							</tbody>
						</table>
					</>
				)}
			</section>
			<DeleteAccount onDeleted={signOut} />
		</main>
	);
}
