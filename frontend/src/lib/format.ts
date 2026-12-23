const DAY_MS = 86_400_000;

function startOfDay(date: Date): number {
	return new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
}

/** "Today", "Yesterday", a weekday within the last week, or a date. */
export function formatDay(value: string, now = new Date()): string {
	const date = new Date(value);
	const daysAgo = Math.round((startOfDay(now) - startOfDay(date)) / DAY_MS);
	if (daysAgo === 0) return 'Today';
	if (daysAgo === 1) return 'Yesterday';
	if (daysAgo > 1 && daysAgo < 7) return date.toLocaleDateString(undefined, { weekday: 'long' });
	return date.toLocaleDateString(undefined, {
		month: 'long',
		day: 'numeric',
		year: date.getFullYear() === now.getFullYear() ? undefined : 'numeric',
	});
}

export function formatTime(value: string): string {
	return new Date(value).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
}

export function formatDayAndTime(value: string, now = new Date()): string {
	return `${formatDay(value, now)}, ${formatTime(value)}`;
}

export function countOf(count: number, one: string, many = `${one}s`): string {
	return `${count.toLocaleString()} ${count === 1 ? one : many}`;
}
