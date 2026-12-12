# Worktree setup

Every member works only in their own git worktree. Each member clones the repo once; the clone (`DRS-Tim12`)
stays on `main` and is never used for work. Paths contain spaces, so always quote them.

| ID | Name | Prefix | Work worktree | Coord worktree (TASKS.md / MESSAGES.md only) |
|---|---|---|---|---|
| C1 | Musli | `musli/` | `../drs-wt-musli` | `../drs-wt-musli-coord` |
| C2 | Kiki | `kiki/` | `../drs-wt-kiki` | `../drs-wt-kiki-coord` |
| C3 | Nikola | `nikola/` | `../drs-wt-nikola` | `../drs-wt-nikola-coord` |
| C4 | Vuk | `vuk/` | `../drs-wt-vuk` | `../drs-wt-vuk-coord` |

Below, replace `<ime>` with your prefix without the slash (e.g. `musli`).

## 0. One-time repo setup (C1, done once in T-0.1)

Branch `coord` is created from `main` after the T-0.1 PR is merged, so it contains `.githooks/`, then gets
`TASKS.md` and `MESSAGES.md`. Until `origin/coord` exists, the coord worktree in §1 cannot be created.

## 1. One-time member setup (run inside the main clone `DRS-Tim12`)

```sh
git fetch origin

# work worktree
git worktree add "../drs-wt-<ime>" -b <ime>/setup origin/main
# if the branch <ime>/setup already exists:
git worktree add "../drs-wt-<ime>" <ime>/setup

# coord worktree (shared branch for TASKS.md and MESSAGES.md; needs origin/coord, see §0)
git worktree add "../drs-wt-<ime>-coord" coord
# if git says "coord is already checked out", you already have it: use that folder.

# git hooks (relative path: resolved in each worktree, all of which contain .githooks/)
git config core.hooksPath .githooks
```

Then in the work worktree folder `../drs-wt-<ime>`:

1. Copy `CLAUDE.local.md.example` to `CLAUDE.local.md` and fill it in. It is gitignored, so it exists per folder.
   It is only a suggestion; the agent always asks who you are.
2. Optional: in your own `.claude/settings.local.json` (gitignored) add `"permissions": {"additionalDirectories": ["../drs-wt-<ime>-coord"]}`
   so the work session can edit TASKS.md and MESSAGES.md without running `/add-dir` each time.
3. Open Claude Code in `../drs-wt-<ime>`. Never start a session in `DRS-Tim12`, a `-coord` folder or a `drs-review-*` folder:
   the agent stops there (CLAUDE.md §2).

## 2. Every task

```sh
git fetch origin
git switch --no-track -c <ime>/T-<it>.<n>-<short-desc> origin/main
# ... work, commit (Conventional Commits) ...
git fetch origin && git rebase origin/main
git push -u origin <ime>/T-<it>.<n>-<short-desc>        # after a later rebase: git push --force-with-lease
gh pr create --base main --fill                         # then edit the description (REQ-xx, commands, review findings)
```

After the PR is merged:

```sh
gh pr view <n> --json state --jq .state                 # must print MERGED, otherwise stop
git fetch origin
git switch --detach origin/main                         # valid "between tasks" state (CLAUDE.md §2)
git branch -D <ime>/T-<it>.<n>-<short-desc>             # -D: squash merges are not ancestors of main
git push origin --delete <ime>/T-<it>.<n>-<short-desc>  # ignore "remote ref does not exist" if GitHub already deleted it
git switch --no-track -c <ime>/T-<next> origin/main
```

## 3. Writing to TASKS.md / MESSAGES.md (from the work session)

Once per session (if not set in `settings.local.json`): `/add-dir "../drs-wt-<ime>-coord"`.

```sh
git -C "../drs-wt-<ime>-coord" pull --rebase
# edit: append your message at the end of MESSAGES.md, or change status in your own TASKS.md rows
git -C "../drs-wt-<ime>-coord" add MESSAGES.md TASKS.md
git -C "../drs-wt-<ime>-coord" commit -m "docs(coord): MSG-### <short subject>"     # or: "docs(coord): T-x.y <status>"
git -C "../drs-wt-<ime>-coord" push
# if the push is rejected: pull --rebase, on conflict keep both blocks (theirs first, yours after), push again
```

Reading without a checkout: `git fetch origin && git show origin/coord:MESSAGES.md`.

## 4. Reviewing another member's PR

Preferred: GitHub UI, `gh pr view <n>`, `gh pr diff <n>`.

To run a PR locally (detached, read-only use):

```sh
git fetch origin pull/<n>/head
git worktree add --detach "../drs-review-<n>" FETCH_HEAD
# stop your own stack first (docker compose down) or use: docker compose -p review-<n> up --build
# run tests in that folder; never commit there
git worktree remove "../drs-review-<n>"                 # ask the user first (CLAUDE.md §3)
```

## 5. Wrong-folder checklist (what the agent does, CLAUDE.md §2)

- Basename of `git rev-parse --show-toplevel` is not `drs-wt-<ime>` of the confirmed member → STOP and report.
- `--git-dir` equals `--git-common-dir` (main clone or a copied repo) → STOP and report.
- Branch does not start with `<ime>/` and is not a detached HEAD in your own worktree (between tasks) → STOP and report.
- Own worktree missing and the session is in the main clone → with the user's confirmation run §1, then ask the user
  to restart Claude Code in `../drs-wt-<ime>`.
