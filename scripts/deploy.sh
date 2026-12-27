#!/usr/bin/env bash
# Updates the public site to the newest commit on main. deploy/mtg-deploy.timer runs this every
# two minutes on the machine that hosts the site; see "Updating automatically" in README.md.
#
#   bash scripts/deploy.sh           update if main has moved
#   bash scripts/deploy.sh --force   rebuild even if it hasn't, such as after editing the env file
set -euo pipefail

max_tries=3

compose() {
    bash scripts/compose.sh -f docker-compose.prod.yml --profile tunnel "$@"
}

# Asks the API something through nginx. "Not signed in" means the whole chain is working.
site_answers() {
    local address status
    address="$(compose port web 80)" || return 1
    for _ in {1..15}; do
        status="$(curl -s -o /dev/null -m 5 -w '%{http_code}' "http://$address/api/auth/me" || true)"
        [[ "$status" == 401 ]] && return 0
        sleep 2
    done
    echo "The site answered $status instead of 401." >&2
    return 1
}

# Building comes first, so a commit that doesn't build leaves the running site alone.
# nginx only looks up the backend's address and reads its mounted config files when it starts,
# and Compose doesn't notice either changing, so it is always restarted.
update_site() {
    compose build &&
        compose up -d --wait &&
        compose restart web &&
        site_answers
}

main() {
    cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
    local state target tries=0 failed_commit=""
    state="$(git rev-parse --absolute-git-dir)"

    exec 9>"$state/deploy.lock"
    if ! flock -n 9; then
        echo "Another update is already running."
        exit 0
    fi

    if [[ "$(git branch --show-current)" != main ]]; then
        echo "This checkout is not on main, so it was left alone." >&2
        exit 1
    fi

    git fetch --quiet origin main
    target="$(git rev-parse FETCH_HEAD)"

    if [[ "${1:-}" != --force ]]; then
        if [[ -f "$state/deployed" && "$(<"$state/deployed")" == "$target" ]]; then
            exit 0
        fi
        if [[ -f "$state/deploy-failed" ]]; then
            read -r failed_commit tries <"$state/deploy-failed"
            [[ "$failed_commit" == "$target" ]] || tries=0
        fi
        if ((tries >= max_tries)); then
            echo "Gave up on ${target:0:7} after $tries tries. Merge a fix, or run: bash scripts/deploy.sh --force" >&2
            exit 1
        fi
    fi

    if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
        echo "This checkout has local changes, so it was left alone." >&2
        exit 1
    fi
    git merge --quiet --ff-only "$target"

    echo "Updating the site to $(git log -1 --format='%h %s')"
    if ! update_site; then
        echo "$target $((tries + 1))" >"$state/deploy-failed"
        echo "Updating to ${target:0:7} failed (try $((tries + 1)) of $max_tries)." >&2
        exit 1
    fi

    echo "$target" >"$state/deployed"
    rm -f "$state/deploy-failed"
    # Only this site's own replaced images; other projects on the machine keep theirs.
    docker image prune -f --filter label=com.docker.compose.project=mtg-search-prod >/dev/null || true
    echo "The site is running ${target:0:7}."
}

# On one line so Bash has read all of it before the update replaces this file.
main "$@"; exit
