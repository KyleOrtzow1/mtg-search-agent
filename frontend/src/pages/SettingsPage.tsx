import { useEffect, useState } from 'react';
import { apiClient } from '../api/client';
import { useAuth } from '../auth/AuthProvider';
import PageHeader from '../components/PageHeader';
import UserAvatar from '../components/UserAvatar';
import Button from '../components/ui/Button';
import Panel from '../components/ui/Panel';
import SectionHeader from '../components/ui/SectionHeader';
import StatePanel from '../components/ui/StatePanel';
import StatusChip from '../components/ui/StatusChip';
import type { UsageSummary } from '../types/generated';

const ZERO_WINDOW = { total_tokens: 0, total_cost_usd: 0 };
const ZERO_SUMMARY: UsageSummary = {
	all_time: ZERO_WINDOW,
	last_30_days: ZERO_WINDOW,
	last_7_days: ZERO_WINDOW,
	last_24_hours: ZERO_WINDOW,
};

const USAGE_WINDOWS: Array<{
	key: keyof UsageSummary;
	label: string;
	description: string;
}> = [
	{
		key: 'all_time',
		label: 'All time',
		description: 'Lifetime token and cost totals across every search session.',
	},
	{
		key: 'last_30_days',
		label: 'Last 30 days',
		description: 'Your rolling monthly usage footprint.',
	},
	{
		key: 'last_7_days',
		label: 'Last 7 days',
		description: 'Recent weekly activity for quick trend checks.',
	},
	{
		key: 'last_24_hours',
		label: 'Last 24 hours',
		description: 'The freshest snapshot of your search usage.',
	},
];

function formatCost(value: number): string {
	return `$${value.toFixed(4)}`;
}

function formatTokens(value: number): string {
	return value.toLocaleString();
}

interface UsageWindowCardProps {
	description: string;
	label: string;
	usage: UsageSummary[keyof UsageSummary];
}

function UsageWindowCard({ description, label, usage }: UsageWindowCardProps) {
	return (
		<article className="grid gap-4 rounded-xl bg-surface-container-high p-4">
			<div className="grid gap-1">
				<p className="text-xs font-semibold uppercase tracking-[0.12em] text-on-surface-variant">
					{label}
				</p>
				<p className="text-sm text-on-surface-variant">{description}</p>
			</div>
			<dl className="grid gap-3 sm:grid-cols-2">
				<div className="grid gap-1 rounded-lg bg-surface-container-low p-3">
					<dt className="text-xs font-semibold uppercase tracking-[0.12em] text-on-surface-variant">
						Tokens
					</dt>
					<dd className="font-display text-2xl font-semibold tracking-[-0.02em] text-on-surface">
						{formatTokens(usage.total_tokens)}
					</dd>
				</div>
				<div className="grid gap-1 rounded-lg bg-surface-container-low p-3">
					<dt className="text-xs font-semibold uppercase tracking-[0.12em] text-on-surface-variant">
						Cost
					</dt>
					<dd className="font-display text-2xl font-semibold tracking-[-0.02em] text-on-surface">
						{formatCost(usage.total_cost_usd)}
					</dd>
				</div>
			</dl>
		</article>
	);
}

export default function SettingsPage() {
	const { user, logout } = useAuth();
	const [summary, setSummary] = useState<UsageSummary>(ZERO_SUMMARY);
	const [loading, setLoading] = useState(true);
	const [error, setError] = useState<string | null>(null);
	const displayName = user?.name.trim() || 'Arcane user';
	const displayEmail = user?.email ?? 'No email available';

	useEffect(() => {
		apiClient
			.get<UsageSummary>('/api/usage/summary')
			.then(setSummary)
			.catch(() => setError('Failed to load usage data.'))
			.finally(() => setLoading(false));
	}, []);

	const hasUsage = USAGE_WINDOWS.some(({ key }) => {
		const usage = summary[key];
		return usage.total_tokens > 0 || usage.total_cost_usd > 0;
	});

	return (
		<div className="grid gap-6">
			<PageHeader
				eyebrow="Settings"
				title="Settings"
				description="Review your account details, usage totals, and sign-out controls."
			/>

			<Panel as="section" className="grid gap-4" padding="lg">
				<SectionHeader
					description="Review the Google identity currently signed into your workspace and manage access from one place."
					eyebrow="Profile"
					title="Account"
					titleAs="h2"
				/>
				<div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-center">
					<div className="flex items-center gap-4 rounded-xl bg-surface-container-high p-4">
						<UserAvatar name={displayName} size="lg" />
						<div className="min-w-0 grid gap-3">
							<div className="flex flex-wrap gap-2">
								<StatusChip tone="accent">Google account</StatusChip>
								<StatusChip tone="muted">Closed beta access</StatusChip>
							</div>
							<div className="grid gap-1">
								<p className="font-display text-2xl font-semibold tracking-[-0.02em] text-on-surface">
									{displayName}
								</p>
								<p className="truncate text-sm text-on-surface-variant">{displayEmail}</p>
							</div>
						</div>
					</div>
					<Button className="w-full sm:w-fit" type="button" onClick={logout}>
						Sign out
					</Button>
				</div>
			</Panel>

			<Panel as="section" className="grid gap-4" padding="lg">
				<SectionHeader
					description="Track token consumption and cost across the rolling windows already stored for your account."
					eyebrow="Usage"
					title="Usage"
					titleAs="h2"
				/>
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
				{!loading && !error && !hasUsage && (
					<StatePanel title="No usage yet" variant="empty">
						Run a search to start tracking token and cost totals across these windows.
					</StatePanel>
				)}
				{!loading && !error && hasUsage && (
					<div className="grid gap-3 xl:grid-cols-2">
						{USAGE_WINDOWS.map(({ description, key, label }) => (
							<UsageWindowCard
								key={key}
								description={description}
								label={label}
								usage={summary[key]}
							/>
						))}
					</div>
				)}
			</Panel>
		</div>
	);
}
