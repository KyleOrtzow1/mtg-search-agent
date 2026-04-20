import { useEffect, useState } from 'react';
import { apiClient } from '../api/client';
import { useAuth } from '../auth/AuthProvider';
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

	useEffect(() => {
		apiClient
			.get<UsageSummary>('/api/usage/summary')
			.then(setSummary)
			.catch(() => {});
	}, []);

	const rows: Array<{ label: string; window: UsageSummary[keyof UsageSummary] }> = [
		{ label: 'All time', window: summary.all_time },
		{ label: 'Last 30 days', window: summary.last_30_days },
		{ label: 'Last 7 days', window: summary.last_7_days },
		{ label: 'Last 24 hours', window: summary.last_24_hours },
	];

	return (
		<div>
			<h1>Settings</h1>

			<section>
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

			<section>
				<h2>Usage</h2>
				<table>
					<thead>
						<tr>
							<th>Period</th>
							<th>Tokens</th>
							<th>Cost</th>
						</tr>
					</thead>
					<tbody>
						{rows.map(({ label, window }) => (
							<tr key={label}>
								<td>{label}</td>
								<td>{formatTokens(window.total_tokens)}</td>
								<td>{formatCost(window.total_cost_usd)}</td>
							</tr>
						))}
					</tbody>
				</table>
			</section>
		</div>
	);
}
