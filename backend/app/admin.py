"""Owner's commands: see who is using the site, and block or unblock people.

python -m app.admin usage
python -m app.admin ban someone@example.com
python -m app.admin unban someone@example.com
"""

import argparse
import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import dispose_engine, get_session_factory
from app.models import DeletedAccountSearch, SearchSession, User


async def set_banned(db: AsyncSession, email: str, banned: bool) -> int:
    """Block or unblock every account with this email address. Returns how many there were."""
    users = (await db.scalars(select(User).where(func.lower(User.email) == email.lower()))).all()
    for user in users:
        user.banned_at = datetime.now(UTC) if banned else None
    await db.commit()
    return len(users)


async def recent_usage(db: AsyncSession) -> Sequence[tuple[str, bool, int, float]]:
    """(email, blocked, searches, dollars) for the last 24 hours, most expensive first."""
    cost = func.coalesce(func.sum(SearchSession.total_cost_usd), 0)
    rows = await db.execute(
        select(User.email, User.banned_at, func.count(), cost)
        .join(SearchSession, SearchSession.user_id == User.id)
        .where(SearchSession.created_at >= datetime.now(UTC) - timedelta(hours=24))
        .group_by(User.id)
        .order_by(cost.desc(), func.count().desc())
    )
    return [(email, at is not None, count, float(spent)) for email, at, count, spent in rows]


async def recent_deleted_usage(db: AsyncSession) -> tuple[int, float]:
    """(searches, dollars) for the last 24 hours, by accounts that have since been deleted."""
    count, spent = (
        await db.execute(
            select(func.count(), func.coalesce(func.sum(DeletedAccountSearch.cost_usd), 0)).where(
                DeletedAccountSearch.created_at >= datetime.now(UTC) - timedelta(hours=24)
            )
        )
    ).one()
    return count, float(spent)


async def _run(command: str, email: str) -> str:
    try:
        async with get_session_factory()() as db:
            if command == "usage":
                rows = await recent_usage(db)
                lines = [
                    f"{email}{' (blocked)' if banned else ''}: {count} searches, ${spent:.2f}"
                    for email, banned, count, spent in rows
                ]
                deleted, deleted_spent = await recent_deleted_usage(db)
                if deleted:
                    lines.append(f"Deleted accounts: {deleted} searches, ${deleted_spent:.2f}")
                total = sum(spent for *_, spent in rows) + deleted_spent
                return "\n".join([*lines, f"Last 24 hours: ${total:.2f}"])

            count = await set_banned(db, email, banned=command == "ban")
            if not count:
                raise SystemExit(f"No account uses {email}")
            return f"{'Blocked' if command == 'ban' else 'Unblocked'} {email}"
    finally:
        await dispose_engine()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.admin")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("usage", help="who searched in the last 24 hours, and what it cost")
    for name in ("ban", "unban"):
        commands.add_parser(name).add_argument("email")
    args = parser.parse_args()
    print(asyncio.run(_run(args.command, getattr(args, "email", ""))))


if __name__ == "__main__":
    main()
