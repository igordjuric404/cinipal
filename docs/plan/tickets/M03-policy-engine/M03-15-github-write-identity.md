---
id: M03-15
title: GitHub write identity
epic: M03
priority: P1
status: done
size: M
depends_on: [M03-04, M04-01, M04-02]
reqs: [REQ-ADM-017, REQ-WF-090, REQ-WF-091, REQ-WF-133]
---

## Goal

A GitHub write runs as the approver's own GitHub identity when they have connected GitHub, never as a shared credential. The approver's user token is stored encrypted for at most 8 hours and is not refreshed. The GitHub App used for writes requires Read and write on Contents, Pull requests and Actions.

## Current state

- No GitHub integration (M09).
- Secrets are in a plaintext `.env` (`CLAUDE.md`, `README.md`). No credential store (M03-04 adds the encrypted store for connections).
- No GitHub App definition in the repo.

## Scope

- Table `user_oauth_tokens`: `org_id`, `person_id`, `provider` (`github`), `ciphertext`, `key_id`, `expires_at` (now + 8 hours, no refresh), `created_at`. Never a shared row.
- Approve path: for a GitHub write request, `execute` looks up the approver's token. If absent or expired, the run is refused with a reply "Connect GitHub to approve this action" and the request stays `needs_approval`. No fallback to the shared connection credential (ADM-017, WF-090).
- Expiry job (WF-091): deletes tokens past `expires_at` (scheduler from M01). No refresh flow.
- GitHub App manifest (WF-133): the connection config (M09) records required permissions for write tools: `contents: write`, `pull_requests: write`, `actions: write`. Adding the integration checks these and refuses a connection with fewer.
- Slack card sign-in (SLK-014, deferred from M03-06): when the approver clicks Approve in Slack and has no token, the card opens the browser sign-in for GitHub. The flow returns to the approval.

## Acceptance criteria

- [ ] A GitHub write requested by approver A runs with A's token and never with the shared credential (ADM-017, WF-090).
- [ ] An approver without a connected GitHub account is refused; the request stays pending and the reply asks to connect (ADM-017, WF-090).
- [ ] A token is stored encrypted and carries `expires_at` 8 hours after issue; a token older than that is deleted by the job (WF-091).
- [ ] No refresh call is made (WF-091): a test asserts no refresh endpoint is called.
- [ ] Connecting a GitHub App with fewer than Read and write on Contents, Pull requests and Actions is refused (WF-133).
- [ ] A Slack approval without a GitHub token opens the sign-in link instead of running (SLK-014).

## Tests

- Unit, `tests/test_github_identity.py` (new): token lookup per approver, no shared fallback, expiry at 8 hours with a fake clock, no refresh, permission manifest check.
- Unit: the GitHub client is a fake; no network.
- No live GitHub test in this epic; a live check belongs to M09.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ADM-017 | Resolve GitHub actions set to approval shall run as the approver only when the approver has connected GitHub, and shall never fall back to shared credentials. | R |
| REQ-WF-090 | A GitHub action can run as the approver's own identity, and never falls back to shared credentials when that identity is not connected. | R |
| REQ-WF-091 | An approver's GitHub user token is stored encrypted for at most 8 hours and is not refreshed. | R |
| REQ-WF-133 | Resolve's App for GitHub write tools require Read and write on Contents, Pull requests, and Actions. | R |

## Notes

- Cross-epic: the GitHub connector and its read and write tools are M09 (INT E4-E6). This ticket covers identity only, and it cannot be finished before M09 exists.
- Cross-epic: the SLK-014 sign-in flow touches the Slack adapter (M03-06) and the web sign-in (M04).
- Depends on the encrypted store and the key outside the DB from M03-04 and M02.
- Risk: storing user tokens is sensitive. The key must not be in the DB (WF-091 says the same); the key id is stored, the key is not.
- Waits on decision D19 ([DECISIONS.md](../../DECISIONS.md)): Is the 8-hour limit per token or per session? The requirement says per token, not refreshed. Proposed: per token.
- Soft link: M09-04 (GitHub connector; it is read-only, so no GitHub write tool is owned by any ticket yet); until then the token store and expiry job are built and tested alone and no GitHub write runs.
