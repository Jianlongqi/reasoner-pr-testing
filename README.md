# reasoner-pr-testing

Test-pipeline framework + manual for Atlas Daisy / reasoner PRs. Audience: chatbots-runtime developers.

The framework provides the test surfaces (local docker-compose, deployed test1/dev4 mTLS), auth setup, iteration conventions, and result capture. The dataset is per-feature — show-tool (PR #3356) is the worked example, kept in `examples/show-tool/`. A blank skeleton is in `examples/template/`.

## Why this exists

Reasoner PRs change LLM-driven behavior, and the usual safety nets don't catch the failures that matter:

- **Unit tests don't see agent responses.** A green `make test-unit` says the code compiles and the mocks line up; it says nothing about whether the agent still picks the right action on a real prompt.
- **Local pass ≠ deployed pass.** Docker-compose skips SFAP, mesh policies, real org data, and real auth. PRs regularly land clean locally and break on test1.
- **Datasets are feature-specific, but the workflow shouldn't be.** Every PR designs its own prompts and classifier; the framework standardizes everything around them — surfaces, env booking, cert refresh, deploy, diff, capture.
- **Without a checklist, steps get skipped.** Booking the env, verifying `build_sha`, diffing against master baseline — these are the steps that get dropped under deadline pressure and surface as post-merge incidents.
- **Datasets are agent-bound.** A feature only fires if the test agent wires the action and the gate is open. Picking the right agent is a precondition, not a detail.

Two consumers:

- **Humans** — read [`playbook.md`](playbook.md).
- **Claude Code** — invoke the [`/test-pr`](SKILL.md) skill (no setup required when running from this workspace; see [Using `/test-pr` from another repo](#using-test-pr-from-another-repo) otherwise).

## Layout

```
pr-testing/
├── README.md          ← you are here
├── SKILL.md           ← /test-pr (symlinked into .claude/skills/test-pr/)
├── playbook.md        ← the manual
├── examples/
│   ├── show-tool/     ← worked example (PR #3356)
│   └── template/      ← blank skeleton (copy + fill)
└── skills/
    ├── README.md
    ├── _references/
    │   └── test-agent-skills-decision-tree.md
    ├── test-agent-chat/                ← reasoner-team snapshots
    ├── test-agent-local/
    ├── env-farm/
    ├── deploy-and-test-orgfarm-env/
    ├── get-orgjwt/
    └── playwright-cli/
```

Skill cross-references in `playbook.md` and `SKILL.md` resolve from two locations:

- **Workspace canonical** (`~/soma/workspace/.claude/skills/`) — `sfdc-gus`, `sfdc-sonar`, `sfdc-jenkins`, `moncloud`. Available out of the box.
- **Reasoner-team snapshots** (`pr-testing/skills/`) — `test-agent-*`, `env-farm`, `deploy-and-test-orgfarm-env`, `get-orgjwt`, `playwright-cli`. Read-only here; copy into your repo's `.claude/skills/` to invoke. See `skills/README.md`.

## The four steps

`playbook.md` follows the normal dev routine. No single skill orchestrates everything — each step uses different skills, and the framework's job is the glue (dataset format, surfaces, env booking, diff conventions).

| Step | What | Skills |
|---|---|---|
| 1 | Code | (none) |
| 2 | Local test with **test data** | `test-agent-local`, `rtc` |
| 3 | Push + monitor CI (build, SonarQube) | `sfdc-jenkins`, `sfdc-sonar` |
| 4 | Orgfarm test with the **same test data** + capture evidence | `env-farm`, `deploy-and-test-orgfarm-env`, `test-agent-chat`, `moncloud` |

The **test data** (`prompts.tsv` + `analyze.py`) is the artifact reused across steps 2 and 4. Designing it is a one-time per-PR task — see `examples/template/` for the skeleton and `examples/show-tool/` for a worked example.

## Using `/test-pr` from another repo

When running Claude Code from this workspace, `/test-pr` works out of the box — `.claude/skills/test-pr/SKILL.md` is already a symlink to `../../../pr-testing/SKILL.md`.

To use `/test-pr` from another repo (e.g., `service-agentic-reasoner`), symlink across:

```bash
mkdir -p ~/soma/service-agentic-reasoner/.claude/skills/test-pr
ln -sf ~/soma/workspace/reasoner-pr-testing/SKILL.md \
       ~/soma/service-agentic-reasoner/.claude/skills/test-pr/SKILL.md
```
