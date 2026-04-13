import { useEffect, useState } from 'react';
import { apiClient } from '../api/client';
import CardGrid from '../components/CardGrid';
import type { SearchSession } from '../types/search';

interface SessionSummary {
	id: string;
	query_text: string;
	status: string;
	created_at: string;
	loops_completed: number;
}

export default function HistoryPage() {
	const [sessions, setSessions] = useState<SessionSummary[]>([]);
	const [selected, setSelected] = useState<SearchSession | null>(null);
	const [loading, setLoading] = useState(true);

	useEffect(() => {
		apiClient
			.get<SessionSummary[]>('/api/search/history')
			.then((data) => setSessions(data))
			.catch(() => setSessions([]))
			.finally(() => setLoading(false));
	}, []);

	function handleSelect(id: string) {
		apiClient
			.get<SearchSession>(`/api/search/${id}`)
			.then((session) => setSelected(session))
			.catch(() => setSelected(null));
	}

	if (loading) return <p>Loading history...</p>;

	return (
		<div>
			<h2>Search History</h2>
			{sessions.length === 0 && <p>No searches yet.</p>}
			<ul>
				{sessions.map((s) => (
					<li key={s.id}>
						<button type="button" onClick={() => handleSelect(s.id)}>
							{s.query_text} — {s.status} — {new Date(s.created_at).toLocaleString()} (
							{s.loops_completed} loops)
						</button>
					</li>
				))}
			</ul>
			{selected && (
				<div>
					<h3>{selected.query_text}</h3>
					<CardGrid cards={selected.top_cards} />
				</div>
			)}
		</div>
	);
}
