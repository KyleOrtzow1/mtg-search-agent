import { useEffect, useState } from 'react';
import { apiClient } from '../api/client';
import { useAuth } from '../auth/AuthProvider';
import PageHeader from '../components/PageHeader';
import Button from '../components/ui/Button';
import Panel from '../components/ui/Panel';
import SectionHeader from '../components/ui/SectionHeader';
import StatePanel from '../components/ui/StatePanel';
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

			<Panel as="section" className="grid gap-4" padding="lg">
				<SectionHeader title="Account" titleAs="h2" />
				<p>
					<strong>Name:</strong> {user?.name}
				</p>
				<p>
					<strong>Email:</strong> {user?.email}
				</p>
				<Button className="w-fit" type="button" onClick={logout}>
					Sign out
				</Button>
			</Panel>

			<Panel as="section" className="grid gap-4" padding="lg">
				<SectionHeader title="Usage" titleAs="h2" />
				{loading && (
					<StatePanel title="Loading usage" variant="loading">
						Fetching usage summary.
					</StatePanel>
				)}
				{error && (
					<StatePanel title="Unable to load usage" variant="error">
						{error}
					</StatePanel>
				)}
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
			</Panel>
		</div>
	);
}
