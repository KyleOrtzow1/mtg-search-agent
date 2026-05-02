#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
repo_root="$(cd -- "$script_dir/.." && pwd -P)"

repo_key() {
    local gitdir gitfile remote_url remote_name

    if remote_url="$(git -C "$repo_root" remote get-url origin 2>/dev/null)" && [[ -n "$remote_url" ]]; then
        remote_name="${remote_url%.git}"
        remote_name="${remote_name##*/}"
        remote_name="${remote_name##*:}"

        if [[ -n "$remote_name" ]]; then
            printf '%s\n' "$remote_name"
            return
        fi
    fi

    if [[ -f "$repo_root/.git" ]]; then
        IFS= read -r gitfile < "$repo_root/.git"
        gitdir="${gitfile#gitdir: }"

        case "$gitdir" in
            */.git/worktrees/*)
                basename "${gitdir%%/.git/worktrees/*}"
                return
                ;;
        esac
    fi

    basename "$repo_root"
}

secret_root() {
    if [[ -n "${WORKTREE_SECRET_ROOT:-}" ]]; then
        printf '%s\n' "$WORKTREE_SECRET_ROOT"
        return
    fi

    if [[ -z "${HOME:-}" ]]; then
        echo "HOME is not set; set WORKTREE_SECRET_ROOT to your secret directory." >&2
        exit 1
    fi

    printf '%s/.config/worktree-secrets\n' "$HOME"
}

absolute_path() {
    case "$1" in
        /* | [A-Za-z]:* | \\\\*) printf '%s\n' "$1" ;;
        *) printf '%s/%s\n' "$(pwd)" "$1" ;;
    esac
}

cd "$repo_root"

secret_dir="$(absolute_path "$(secret_root)")/$(repo_key)"
env_file="$secret_dir/.env"

if [[ ! -f "$env_file" ]]; then
    cat >&2 <<EOF
Missing env file: $env_file

Create it with:
  mkdir -p "$secret_dir"
  cp .env.example "$env_file"

Then fill in the secret values before running Docker Compose.
EOF
    exit 1
fi

exec docker compose --env-file "$env_file" "$@"
