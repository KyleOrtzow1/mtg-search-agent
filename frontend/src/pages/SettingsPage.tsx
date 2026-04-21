import { useEffect, useState } from 'react';
import { apiClient } from '../api/client';
import { useAuth } from '../auth/AuthProvider';
import PageHeader from '../components/PageHeader';
import type { UsageSummary } from '../types/generated';

const ZERO_WINDOW = { total_tokens: 0, total_cost_usd: 0 };
const ZERO_SUMMARY: UsageSummary = {
	all_time: ZERO_WINDOW,
	last_30_days: ZERO_WINDOW,
	last_7_days: ZERO_WINDOW,
	last_24_hours: ZERO_WINDOW,
};

function formatCost(value: number): string {
	return `$${value.toFixed(4)}`;
}

function formatTokens(value: number): string {
	return value.toLocaleString();
}

export default function SettingsPage() {
	const { user, logout } = useAuth();
	const [summary, setSummary] = useState<UsageSummary>(ZERO_SUMMARY);
	const [loading, setLoading] = useState(true);
	const [error, setError] = useState<string | null>(null);

	useEffect(() => {
		apiClient
			.get<UsageSummary>('/api/usage/summary')
			.then(setSummary)
			.catch(() => setError('Failed to load usage data.'))
			.finally(() => setLoading(false));
	}, []);

	const rows: Array<{ label: string; win: UsageSummary[keyof UsageSummary] }> = [
		{ label: 'All time', win: summary.all_time },
		{ label: 'Last 30 days', win: summary.last_30_days },
		{ label: 'Last 7 days', win: summary.last_7_days },
		{ label: 'Last 24 hours', win: summary.last_24_hours },
	];

	return (
		<div className="grid gap-6">
			<PageHeader
				eyebrow="Settings"
				title="Settings"
				description="Review your account details, usage totals, and sign-out controls."
			/>

			<section className="grid gap-4 rounded-xl bg-surface-container-high p-6 shadow-ambient">
				<h2>Account</h2>
				<p>
					<strong>Name:</strong> {user?.name}
				</p>
				<p>
					<strong>Email:</strong> {user?.email}
				</p>
				<button type="button" onClick={logout}>
					Sign out
				</button>
			</section>

			<section className="grid gap-4 rounded-xl bg-surface-container-high p-6 shadow-ambient">
				<h2>Usage</h2>
				{loading && <p>Loading...</p>}
				{error && <p>{error}</p>}
				{!loading && !error && (
					<table>
						<thead>
							<tr>
								<th>Period</th>
								<th>Tokens</th>
								<th>Cost</th>
							</tr>
						</thead>
						<tbody>
							{rows.map(({ label, win }) => (
								<tr key={label}>
									<td>{label}</td>
									<td>{formatTokens(win.total_tokens)}</td>
									<td>{formatCost(win.total_cost_usd)}</td>
								</tr>
							))}
						</tbody>
					</table>
				)}
			</section>
		</div>
	);
}
