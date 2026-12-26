# Knowledge base (`kb/`)

`kb/` is what the agent reads (read-only) and what a saved runbook draft writes. It is the
seed: at each start the connector copies missing files into the Docker volume `cinipal-kb`
and refreshes files nobody edited (`.seed-hashes.json` in the volume). A file someone edited
in the volume is never overwritten. Edits in `kb/` reach the volume at the next connector
restart; no image rebuild is needed.

## Folders

| Folder | One file per | Name |
|---|---|---|
| `services/` | service: what it does, its components, its fix actions and their parameter | `<service>.md` |
| `runbooks/` | known problem: alert, known pattern, steps, the fix action | `<runbook id>.md` |
| `runbooks/history/` | old version of a runbook (created at runtime when a draft is saved) | `<id>-<UTC time>.md` |
| `incidents/` | past incident | `<YYYY-MM-DD>-<runbook id>[-<channel>].md` |

A runbook id is lower case letters, digits and hyphens, at most 48 characters
(`connector/app/kb.py`, `clean_id`).

## Front matter

Only incident notes need front matter. It links the note to its runbook:

```markdown
---
runbook: db-pool
---
# Incident note: ...
```

"Seen before" in Slack is counted by code, not by the model: the number of files in
`incidents/` whose front matter says `runbook: <id>` (`kb.count_notes`). A note without
this line is not counted.
Runbooks and service cards have no front matter.

## Skills

A skill is one `SKILL.md` in Postgres (`connector/app/skills.py`), saved through the connector's `/skills` routes
(`connector/README.md`). It is stored as `skills/<name>/SKILL.md`, whatever the uploaded file was called, and is
published at once. It is not copied to the `cinipal-kb` volume, so agents do not read it as a plain file.

```markdown
---
name: checkout-triage
description: When the checkout service alerts on failures or latency.
---
1. ...
```

- `name`: 1 to 64 lower case letters, digits and single hyphens, and equal to the folder name.
- `description`: 1 to 1024 characters.
- `license`, `compatibility` and `metadata` are optional and kept. YAML aliases and repeated keys are refused;
  the front matter may be up to 64 KiB.
- The whole file is UTF-8 text, up to 10 MiB (10,485,760 bytes). The same limit applies to each supporting file.
- Supporting files need the skill first, one request per file. They are stored, not loaded.

Progressive loading: investigation and chat turns receive a discovery block titled "Available skills" with only
`name` and `description`. The block is capped at 200 published skills, ordered by last use and then name (a plan
choice). When the model chooses a matching description, `cinipal-knowledge skill <name>` returns only the Markdown
body of `SKILL.md`, capped at 20,000 characters with a truncation marker. It can never address `scripts/`, references
or assets. The connector records each activation as `skill_invoked` with the skill, investigation, alert, turn and time.

### Authoring skills

Start with a deployment monitoring, triage flow, or postmortem generation template.
List templates with `GET /skill-templates` and publish one with
`POST /skill-templates/{name}` using the skills API bearer key.

- Write the description for the trigger, not a summary of the contents. Start with
  "When ..." and say which alert, situation, or request should activate the skill.
- Keep one procedure per skill. Give separate procedures their own skills.
- Use prescriptive numbered steps for fragile operations. Say what to check,
  in which order, and when to stop or ask for human approval.

Authoring warnings are advisory; they do not block saving a valid skill.

To import an existing GitHub directory, use the scoped GitHub reader and the
skill authoring check. With the repository's Python dependencies available and
`GITHUB_READ_TOKEN` set for the test repository, run
`python -m scripts.skill_authoring_check OWNER/REPO DIRECTORY`. The check expects
a skill and a `notes.md` runbook and uses an isolated in-memory store by default.
To persist the import in a test database, set `DATABASE_URL` and pass `--org-id`
for the destination test org.
In an application with a configured reader, use `import_github_directory` from
`connector/app/skill_git_import.py` with the org's `SkillStore`. The import walks
subdirectories, saves each `SKILL.md` as a skill and other Markdown under
`runbooks/`, and skips non-Markdown files. It does not create alert links.

A correction in an investigation thread can produce a skill proposal. Review the
one-off correction before approving it. After it is published, use **Generalise**
to draft a broader trigger for the same skill. The broader trigger takes effect
only after separate approval, and both versions remain in the skill's history.

## Rules

- The connector and the agent prompts must not name the 7 test incident kinds
  (`tests/test_consistency.py`). The KB may describe the problems in its own words.
- A fix action named in a service card must exist in `connector/app/messages.py` `FIX_ACTIONS`,
  or the proposal gets no Approve button.

This page lives in `docs/`, not in `kb/`: the connector copies every file of `kb/` into the
volume, so a README there would become part of what the agent reads.
