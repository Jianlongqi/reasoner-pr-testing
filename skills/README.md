# Skills index

Two kinds of entries here:

1. **Reasoner-team snapshots** — read-only copies of skills used by the framework. Not invocable from this directory; copy into `~/soma/<your-repo>/.claude/skills/` to use.
2. **`_references/`** — supporting docs (decision tree).

## Reasoner-team skill snapshots (in this directory)

| Skill | Purpose |
|---|---|
| `test-agent-chat` | Test a deployed agent (test1/dev4/orgfarm) via mTLS — raw chat replies |
| `test-agent-local` | Test a local docker-compose reasoner via `rtc` — uncommitted-code iteration |
| `env-farm` | Reserve / release shared test envs (test1, dev4) |
| `deploy-and-test-orgfarm-env` | Composed flow: Falcon deploy + FIT + Splunk verify |
| `get-orgjwt` | Extract org JWT for local testing (transitive dep of `test-agent-chat`) |

These live here because they're maintained by the reasoner team and aren't yet promoted into the workspace canonical `.claude/skills/`. To make any of them invocable in your repo:

```bash
cp -r ~/soma/workspace/reasoner-pr-testing/skills/<name> ~/soma/<your-repo>/.claude/skills/<name>
```

> **`env-farm` requires `playwright-cli`** as a transitive dep. It isn't snapshotted here (it ships with bulky screenshots). Install separately via your reasoner repo's `.claude/skills/playwright-cli/` or wherever your team distributes it.

## Workspace canonical skills (cited by the playbook, but live elsewhere)

These are referenced by `playbook.md` and `SKILL.md` but live in the workspace root:

| Skill | Path |
|---|---|
| `sfdc-gus` | `~/soma/workspace/.claude/skills/sfdc-gus/` |
| `sfdc-sonar` | `~/soma/workspace/.claude/skills/sfdc-sonar/` |
| `sfdc-jenkins` | `~/soma/workspace/.claude/skills/sfdc-jenkins/` |
| `moncloud` | `~/soma/workspace/.claude/skills/moncloud/` |

Available out of the box when running Claude Code from this workspace.

## Picking the right test surface

See `_references/test-agent-skills-decision-tree.md` for the side-by-side comparison.
