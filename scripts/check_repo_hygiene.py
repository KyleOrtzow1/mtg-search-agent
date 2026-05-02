"""Check that generated and cache artifacts are not tracked by git."""

from __future__ import annotations

import subprocess
import sys


GENERATED_CACHE_PATHS = (
    "__pycache__/",
    ".pytest_cache/",
    ".ruff_cache/",
    ".venv/",
    ":(glob)**/__pycache__/**",
    ":(glob)**/.pytest_cache/**",
    ":(glob)**/.ruff_cache/**",
    ":(glob)**/.venv/**",
    "*.tsbuildinfo",
    ":(glob)**/*.tsbuildinfo",
)


def main() -> int:
    result = subprocess.run(
        ["git", "ls-files", "-z", "--", *GENERATED_CACHE_PATHS],
        check=True,
        capture_output=True,
    )
    tracked_paths = sorted(
        {
            path.decode("utf-8", errors="replace")
            for path in result.stdout.split(b"\0")
            if path
        }
    )

    if not tracked_paths:
        print("No tracked generated/cache files found.")
        return 0

    print("Tracked generated/cache files found:", file=sys.stderr)
    for path in tracked_paths:
        print(f"- {path}", file=sys.stderr)
    print(
        "Remove these files from git tracking and keep them covered by .gitignore.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
