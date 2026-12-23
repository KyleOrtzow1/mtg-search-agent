import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { apiClient } from '../api/client';
import { formatDay } from '../lib/format';
import type { SearchSessionSummary } from '../types/generated';
import type { PaginatedResponse } from '../types/utils';

export default function RecentSearches() {
	const [recent, setRecent] = useState<SearchSessionSummary[]>([]);

	useEffect(() => {
		let isCancelled = false;
		apiClient
			.get<PaginatedResponse<SearchSessionSummary>>('/api/search/history?limit=5&offset=0')
			.then((page) => {
				if (!isCancelled) setRecent(page.items);
			})
			.catch(() => {
				// A shortcut to History, which shows its own error.
			});
		return () => {
			isCancelled = true;
		};
	}, []);

	if (recent.length === 0) return null;
	return (
		<section className="quick-list">
			<h2>Your recent searches</h2>
			<ul>
				{recent.map((session) => (
					<li key={session.id}>
						<Link to={`/history/${session.id}`}>
							{session.query_text}
							<span>{formatDay(session.created_at)}</span>
						</Link>
					</li>
				))}
			</ul>
		</section>
	);
}
