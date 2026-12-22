#!/bin/sh
# CI attribution check (CLAUDE.md §8, owner C4): no AI may be credited as a contributor.
# Applies the rules of .githooks/commit-msg (one set of rules) to every commit of the PR (message, author and
# committer) and to the PR title and description.
#   usage: check-attribution.sh <base-sha> <head-sha>      PR title and body come from $PR_TITLE / $PR_BODY.
set -eu

base="$1"
head="$2"
hook="$(dirname "$0")/../../.githooks/commit-msg"
message_file="$(mktemp)"
trap 'rm -f "$message_file"' EXIT
failed=0

# On its own line, so that an unknown base or head stops the check (set -e) instead of looping over nothing.
if ! commits="$(git rev-list "$base..$head")"; then
  echo "::error::Cannot list the commits $base..$head; the check cannot pass without seeing them."
  exit 1
fi

violates() {
  # 0 when the hook rejects the text in $message_file.
  ! sh "$hook" "$message_file" 2>/dev/null
}

for commit in $commits; do
  summary="$(git log -1 --format='%h %s' "$commit")"
  git log -1 --format=%B "$commit" > "$message_file"
  if violates; then
    echo "::error::Commit $summary credits an AI agent in its message (CLAUDE.md §8)."
    failed=1
  fi
  # Author and committer go through the hook's co-author rule, so the list of AI names lives only in the hook.
  git log -1 --format='Co-authored-by: %an <%ae>%nCo-authored-by: %cn <%ce>' "$commit" > "$message_file"
  if violates; then
    echo "::error::Commit $summary has an AI agent as author or committer (CLAUDE.md §8)."
    failed=1
  fi
done

# The hook drops lines that start with "#" (git comments). In a PR description those are Markdown headings, so the
# leading "#" characters are removed first: "# Generated with ..." must not slip through.
printf '%s\n\n%s\n' "${PR_TITLE:-}" "${PR_BODY:-}" | sed 's/^[[:space:]]*#*//' > "$message_file"
if violates; then
  echo "::error::The PR title or description credits an AI agent (CLAUDE.md §8)."
  failed=1
fi

if [ "$failed" -eq 0 ]; then
  echo "No AI attribution in $(printf '%s' "$commits" | grep -c .) commit(s) and the PR title and description."
fi
exit "$failed"
