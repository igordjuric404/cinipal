---
id: M09-04
title: GitHub read-only connector and directory import
epic: M09
priority: P1
status: done
size: M
depends_on: [M09-01, M09-03, M03-01, M09-15]
reqs: [REQ-DEP-130, REQ-DEP-210, REQ-DEP-211, REQ-DEP-212, REQ-DEP-220, REQ-INT-054, REQ-INT-055, REQ-INT-072, REQ-INT-101, REQ-INT-226, REQ-KNW-022]
---

## Goal

Add a GitHub connector that reads code, pull requests and a runbook directory through the GitHub API, with no clone,
no mirror and no write tools. The scope (repositories or organization) limits what can be read, and a write flag is
enforced in the connector even though M09 registers no writes.

## Current state

- No GitHub connector, no Git access, no repository checkout. `connector/app/` has no code-host module.
- The only knowledge source is the local `kb/` seed (`connector/compose.yml`, `kb.seed()` in `connector/app/kb.py`).
- The agent reads no code. Its shell is denied by rule in `agent/bin/cinipal-agent` (deny list, lines 124 to 145).

## Scope

- Connector plugin `github` (M02 interface: `config_schema`, `health()`, `tools()`, `webhook_parsers()`), built on the official **`PyGithub`** SDK (D25 — do not hand-roll GitHub HTTP, auth, or pagination; configure custom `base_url` for mocks).
- Auth, two options:
  - GitHub App (preferred): installation token. At connect time, check that the App's permissions are Read-only on
    contents and pull requests and that no other write permission is granted; refuse otherwise (REQ-DEP-220).
  - Personal access token: check the `repo` and `read:org` scopes at connect (response header `X-OAuth-Scopes`).
    Refuse if either is missing (REQ-INT-226).
- Scope field: `scope.mode` is `repositories` (explicit list) or `organization` (one org). Every listing and read is
  filtered to the scope, and a request for a repository outside it returns not-found (REQ-INT-101).
- Read path: GitHub REST or GraphQL only. No `git clone`, `git fetch` or `git remote` process (REQ-DEP-130, REQ-DEP-212).
  Source is streamed per request. Only snippets (at most `snippet_max_lines`, proposal 40) are stored, as investigation evidence.
- Checkouts (REQ-DEP-210): none ship in M09. If one is added later, it runs in an ephemeral sandbox and is refused for any
  repository outside the connection's scope.
- Writes (REQ-DEP-211, REQ-INT-072, REQ-INT-054, REQ-INT-055): the connector registers only read tools. The
  `disable_writes` column (M09-01, default true) is checked by the tool layer: with `true`, any write tool call is refused,
  and a token-only connection with the flag omitted is read-only.
- Directory import (REQ-KNW-022): a `kb_sources` row with `kind = github`, `connection_id`, `root_path` (a directory in one
  repository), `include = ["*.md"]`. Sync runs through M09-03. Adding the source is refused without a connected
  GitHub connection (M09-01 `require_connected`).

## Acceptance criteria

- [ ] A PAT connection without `repo` or without `read:org` is refused at connect (REQ-INT-226).
- [ ] A GitHub App with any write permission on code or pull requests is refused at connect (REQ-DEP-220).
- [ ] With `scope.mode = repositories`, a read of a repository not on the list returns not-found; with `organization`, a repository of another org does (REQ-INT-101).
- [ ] A test with `subprocess` patched to fail shows that reading code never starts a git process (REQ-DEP-130, REQ-DEP-212).
- [ ] Only snippets up to `snippet_max_lines` are stored in evidence; whole file bodies are not stored (REQ-DEP-130).
- [ ] With `disable_writes: true`, every write tool call is refused; with the flag omitted on a token-only connection, the connection is read-only (REQ-INT-054, REQ-INT-055).
- [ ] `tools()` for the GitHub connector returns read tools only, and the write-tool list is empty (REQ-DEP-211, REQ-INT-072).
- [ ] A repository checkout request for a repository outside scope is refused; if no checkout path exists, a test asserts that none is registered (REQ-DEP-210).
- [ ] A directory source imports only `*.md` files from its directory of one repository (REQ-KNW-022).

## Tests

- Unit (`tests/test_github_connector.py`, new file): mocked HTTP for the API; scope filter; App and PAT checks; write refusal;
  no-subprocess guard; snippet cap; source import through the M09-03 engine with a fake GitHub listing.
- No network to GitHub in unit tests.
- Live check (optional, unlocked, in `scripts/`): only against the test GitHub organisation, with synthetic repositories.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-130 | Resolve shall stream source code from GitHub at runtime and shall not persist or mirror it, except for small snippets saved in investigations. | R |
| REQ-DEP-210 | Traversal repository checkouts shall run in an ephemeral sandbox limited to repositories allowed by the integration. | T |
| REQ-DEP-211 | Traversal shall reject customer repository writes unless writes are explicitly granted. | T |
| REQ-DEP-212 | Traversal repository access shall use read-only Git operations for clone and remote references. | T |
| REQ-DEP-220 | Resolve GitHub App permissions of Read-only on code and pull requests shall keep Resolve investigate-only. | R |
| REQ-INT-054 | A Git connection with `disableWrites: true` shall reject every write tool. | R |
| REQ-INT-055 | A token-only Git connection with `disableWrites` omitted shall default to read-only. | R |
| REQ-INT-072 | Traversal shall reject customer repository writes from the code integrations. | T |
| REQ-INT-101 | A Traversal GitHub integration with a Repositories or Organization scope shall narrow the repositories Traversal can access. | T |
| REQ-INT-226 | A Traversal GitHub connection by personal access token shall use the `repo` and `read:org` scopes. | T |
| REQ-KNW-022 | Import runbooks, docs and skills from a GitHub directory scoped to a team. | R |

## Notes

- Largest ticket in M09 by requirement count. If it runs past five days, split the App and PAT auth from the import (KNW-022) into a follow-up.
- Waits on decision D19 ([DECISIONS.md](../../DECISIONS.md)): A classic PAT with `repo` can write, and REQ-INT-226 requires that scope. Should the connector also accept a fine-grained PAT with read-only permissions, which does not match the wording? Proposal: yes, with the same checks on effective permissions.
- Question: Snippet cap (`snippet_max_lines`, proposal 40) is not in the spec. Confirm the number. **Default (applies unless the owner objects):** `snippet_max_lines` = 40, as proposed.
- Cross-epic: `disable_writes` (REQ-INT-053) is owned outside M09 (see EPIC.md). REQ-INT-057 and the GitHub write path (PR creation) belong to M16.
- REQ-KNW-024 is in M09-01; the GitHub source refuses without a connected connection there.
- Team level excluded (no enterprise features).
