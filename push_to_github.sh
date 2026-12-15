#!/usr/bin/env bash
# Update the existing origin only. Do not save account details or access tokens.
set -euo pipefail
cd "$(dirname "$0")"
branch="${1:-main}"
git check-ref-format --branch "$branch" >/dev/null
if [[ "$(git branch --show-current)" != "$branch" ]]; then
    echo "请先切换至要推送的分支。" >&2
    exit 1
fi
git push --set-upstream origin "HEAD:refs/heads/$branch"
