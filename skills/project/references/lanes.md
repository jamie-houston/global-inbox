# Lanes

Read when another lane is in flight (a live session under `## Topics`, or a row), when the lane is `deploy`, `review`,
`docs` or `publish`, or when a write looks like it crosses into another lane.

| Lane | Steps it takes | May write | Must not touch |
|---|---|---|---|
| `plan` | `needs-decision`, `needs-planning` | its story file, that story's ledger row if it has a status, the inbox | the repo, CURRENT POSITION |
| `impl` | `planned`, `in-progress`, `verified` | everything: working tree, repo git, CURRENT POSITION | — |
| `deploy` | `committed`, `deployed` | `operations.md`, the deployed story's log, the inbox, `open-work.md` (rows this promote discharges) | the working tree: no commits, branch switches, `build`, `db:generate`, dev server or integration tests. It promotes refs that already exist; the push belongs to `impl` |
| `review` | any; reads a diff or a PR | `open-work.md`, the inbox, the reviewed story's log and ledger row | the working tree: read-only in the repo |
| `docs` | any | vault files; repo docs **only when no `impl` row is in flight** | the working tree while `impl` holds it |

**Every lane** also writes `decisions.md`, with `task-session decide`: it copes with several at once.

**What coexists:** `impl` + `plan` on a *different* story, `impl` + `review`,
`impl` + `deploy` of an already-committed story. Two `impl` lanes only in
`global-inbox`, started by the front desk, each in its own worktree and on files the
other doesn't touch; never
two `plan` lanes on one story, never `docs` editing repo files while `impl`
holds the tree.

**Only `impl` touches the repo**, including its dev server, database, generated
client and git. Another lane that wants a check run names the command and leaves
it to `impl`.

**A stale row** from a crashed session is normal: say so and take it over. A topic
whose session died says With the desk by itself: join its step and go on.

**A gate on one lane is not a gate on all of them.** A promote gate blocks
`deploy` and nothing else. Check each lane against its own steps before reporting
that nothing is available.

## Deploy

`impl` pushes, `deploy` promotes, and promotes go in batches. Read
`references/deploying.md` before taking the lane or offering it.

## Publish

**`/project publish` is the `deploy` lane for a project with no staging.** It
follows the repo `CLAUDE.md` "Publish" section, which owns the recipe. One
exception to the no-commit rule: the release-notes commit that recipe names.
Because it commits, don't run it beside an `impl` row on the same repo. End an
`impl` session that leaves commits unpublished by naming it: *"N commits
unpublished — run `/project review` next, then `/project publish`."*
