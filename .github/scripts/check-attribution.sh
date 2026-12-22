#!/bin/sh
# CI attribution check (CLAUDE.md §8, owner C4): no AI may be credited as a contributor.
# Applies the same rules as .githooks/commit-msg to every commit of the PR and to the PR title and description,
# so the rules live in one place.
#   usage: check-attribution.sh <base-sha> <head-sha>      PR title and body come from $PR_TITLE / $PR_BODY.
set -eu

base="$1"
head="$2"
hook="$(dirname "$0")/../../.githooks/commit-msg"
message_file="$(mktemp)"
trap 'rm -f "$message_file"' EXIT
failed=0

for commit in $(git rev-list "$base..$head"); do
  git log -1 --format=%B "$commit" > "$message_file"
  if ! sh "$hook" "$message_file" 2>/dev/null; then
    echo "::error::Commit $(git log -1 --format='%h %s' "$commit") credits an AI agent (CLAUDE.md §8)."
    failed=1
  fi
done

printf '%s\n\n%s\n' "${PR_TITLE:-}" "${PR_BODY:-}" > "$message_file"
if ! sh "$hook" "$message_file" 2>/dev/null; then
  echo "::error::The PR title or description credits an AI agent (CLAUDE.md §8)."
  failed=1
fi

if [ "$failed" -eq 0 ]; then
  echo "No AI attribution in $(git rev-list --count "$base..$head") commit(s) and the PR description."
fi
exit "$failed"
