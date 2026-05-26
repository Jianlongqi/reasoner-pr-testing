---
name: test-pr
description: Walk a reasoner-PR developer through the 4-step test routine — code, local test with dataset, push + monitor CI, orgfarm test with the same dataset. TRIGGER when user asks to validate, test, verify a PR or branch; run a regression benchmark; deploy a PR to test1/dev4 and check it; build a test dataset for a feature; or check what test surfaces a reasoner change needs. Routes each step to the right sub-skill (test-agent-local, test-agent-chat, env-farm, deploy-and-test-orgfarm-env, moncloud, sfdc-sonar, sfdc-gus).
---

# test-pr — PR testing checklist runner

Walks the developer through the standard 4-step routine for testing a reasoner change:

1. **Code**
2. **Local test** with the test dataset
3. **Push + monitor CI**
4. **Orgfarm test** with the same dataset, capture evidence, release env

No single skill covers the whole flow. At each step this skill suggests the right sub-skill (or inline commands) and helps verify the step is complete before moving on.

**Full manual:** `~/soma/workspace/reasoner-pr-testing/playbook.md`
**Worked example (PR-3356, show-tool):** `~/soma/workspace/reasoner-pr-testing/examples/show-tool/`

## Environment

Assumes the user has both reasoner repos checked out: **service-agentic-reasoner** (the reasoner) and **runtime-docker-compose** (rtc CLI + docker-compose stack). Examples use the `~/soma/...` layout — adjust paths for other layouts.

## Goals

For any non-trivial change to atlas / atlas_v2:

1. **Functional** — does the new feature do what it's supposed to? (For bug-fix work: the GUS repro works.)
2. **Regression** — does anything else break? (Test dataset compared against master baseline.)

Both run at two surfaces — **local docker-compose** during coding (step 2), **deployed test1/dev4** after push (step 4) — using the **same dataset**.

## When to use this skill

Invoke when the user asks anything in this shape:

- "test this change"
- "validate my branch doesn't regress feature X"
- "run the show-tool benchmark against my code"
- "deploy my PR to test1 and check it"
- "help me build a test dataset for my feature"

Don't invoke for:

- Pure refactor changes that pass unit tests and don't touch LLM-visible text
- Doc-only changes
- Dependency version bumps (unless an API changes)

## Inputs to gather

Ask only what's needed for the steps the user wants to run. Not all are required up-front:

| Input | Needed for | Notes |
|---|---|---|
| Branch name / worktree path | Steps 1-4 | Always available |
| Feature description | All steps | One-liner: what's new / what should keep working |
| **Target agent** | All steps | **Precondition for the whole flow** — picks which actions / gates / org context the dataset assumes. See "Test agent" below. |
| Test dataset path | Steps 2 and 4 | If none exists, help author one (see "Test data" below) |
| Target test env | Step 4 | `test1/einsteintest1` (default) or `dev4` |
| **PR number** | Steps 3 and 4 only | **Not available during steps 1-2** — the PR is created at the moment of push. Ask after push, or extract from `gh pr view` once it exists. |
| Agent IDs (`AGENT_ID`, `TENANT_ID`, `USER_ID`, `INSTANCE_ENDPOINT`) | Step 4 | From `falcon/addons/fit-config.tf` or GUS |

## Test agent — the precondition

The dataset is meaningless without an agent that exercises the user's code path. The agent provides the actions / tools the feature touches, the planner instructions the feature changes, the Gater flags that gate the feature, and the org / tenant context the prompts assume.

A change can use multiple agents (one `prompts.tsv` per agent). Show-tool used JQI_AEA for the regression sweep and ComplianceAgent for the W-22068837 RAUM bug repro.

**Picking criteria:** has the action the feature touches; has Gater flags you can flip; the org has the fixture data the prompts reference; you have credentials.

**Sources:** `falcon/addons/fit-config.tf` in `service-agentic-reasoner`, the GUS work item, `chatbots/module-copilot-evaluations`, or `#agentforce-eng`.

**Identifiers to record once and reuse** (across `runtime-docker-compose/configs/<name>.json` for step 2 and the mTLS runner for step 4): `<agent-config>`, `AGENT_ID`, `TENANT_ID`, `USER_ID`, `INSTANCE_ENDPOINT`.

If the agent isn't already in rtc, add it (`rtc org add` or by copying an existing config in `runtime-docker-compose/configs/`) before running step 2.

> Sub-skills useful here: `/sfdc-gus` (read the work item to find the agent the bug was filed against), `/rtc` (list / switch / add agent configs).

## Test data — the artifact reused in steps 2 and 4

**This skill is a framework, not a fixed test suite.** The user designs the test dataset for their change; the framework provides the surfaces, auth, iteration conventions, and result capture.

A test dataset is `prompts.tsv` (`label` / `expected` / `prompt`) + an `analyze.py` classifier mapping each response to one of the `expected` values. Contents are change-specific:

- **Bug-fix**: include the GUS repro as a positive case; pick a few related-feature prompts as regression negatives.
- **New feature**: positive cases that exercise the new code path; negatives that confirm it stays inactive when it shouldn't fire.
- **Refactor of LLM-driven behavior**: a sweep of prompts the previous behavior handled correctly, validating no regression.

Two starting points:

- **Empty template** — copy `~/soma/workspace/reasoner-pr-testing/examples/template/` and fill in.
- **Worked example** — read `~/soma/workspace/reasoner-pr-testing/examples/show-tool/README.md` for the assembly retrospective.

Convention: 8-15 cases (7-9 positives + 4-6 negatives), × 5 iter each, ≥ 4/5 match = signal.

> Sub-skills useful here: `/sfdc-gus` (read the work item), `/moncloud` (mine production traffic for candidate prompts).

## Step 1 — Code

The user's normal coding loop. This skill doesn't drive it. Re-engage at step 2 once there's something to test.

## Step 2 — Local test with the dataset

Iterate against `localhost:8128`. Reasoner runs from the worktree; full `/tmp/reasoner.log` access; ~5s per request.

### Setup checklist

```bash
# 1. docker-compose services running
cd ~/soma/runtime-docker-compose && rtc services start

# 2. Reasoner from the worktree (restart after every code change)
cd <worktree>
make run > /tmp/reasoner.log 2>&1 &
# wait until http://localhost:8128/health = OK

# 3. Feature flags — local_dev_feature_flags.json should have:
#    af_agent_svc_reasoner_enable_mgr: true   (for atlas_v2 / MGR path)

# 4. rtc config pointing at the test agent (add it first if missing — see "Test agent" above)
python3 /tmp/switch_rtc_config.py <agent-config>
```

### Run

```bash
bash ~/soma/workspace/reasoner-pr-testing/examples/show-tool/run_benchmark_rtc.sh
```

Or one-off case for fast iteration:
```bash
ITERATIONS=1 PROMPTS_FILE=/tmp/single.tsv \
  bash ~/soma/workspace/reasoner-pr-testing/examples/show-tool/run_benchmark_rtc.sh
```

### Read

`results/<ts>_rtc/results.tsv` — each row is (case, iter) with classifier output. Aggregate at the bottom shows positives/negatives recall.

For step-level evidence: `grep "<sid>" /tmp/reasoner.log | grep "<your_marker>"`.

### Diff workflow during coding

1. Run on master → save baseline `results.tsv`
2. Edit code, restart reasoner, run again
3. `diff <(cut -f1-6 baseline/results.tsv) <(cut -f1-6 latest/results.tsv)`
4. Clean diff (or only known flakes) → step 3

> Sub-skills: `/test-agent-local` (one-off cases via rtc), `/rtc` (config / JWT management).

## Step 3 — Push and monitor CI

Push the branch (the PR is created at push time, or via `gh pr create`). Don't proceed to step 4 until CI is green.

```bash
gh pr checks <PR_NUMBER>
```

Required to be `pass`:
- `continuous-integration/sfci/build` — the Jenkins build that produces the docker image
- `SonarQube Code Analysis` — quality gate
- `strata-falcon/pr-head` — Falcon-side PR-build readiness

### Diagnose SonarQube failures

Common causes:
- `new_maintainability_rating > 1` — cognitive complexity or code smells on changed lines
- `new_line_coverage < 80%` — write more tests
- `new_duplicated_lines_density > 3%` — duplicated changes (sometimes legitimate when sweeping fixture files)

> Sub-skills: `/sfdc-sonar` (quality-gate details + per-issue list), `/sfdc-jenkins` (build status / console).

## Step 4 — Orgfarm test with the same dataset

Validate against the deployed PR build. Production-shape infra surfaces issues docker-compose hides (SFAP, mesh, real CDP/STDM, real auth).

### 4.1 Book the env

Shared envs get overwritten when someone else deploys. **Book first.**

> Sub-skill: `/env-farm` — book/release `agent-svc-reasoner test1` (or `dev4`).

For test1: `falconInstance=test1-uswest2,functionalDomain=einsteintest1`
For dev4: `falconInstance=aws-dev4-uswest2,functionalDomain=einstein`

### 4.2 Refresh mTLS certs

If local certs are older than ~5 days, refresh. Use the `maddog-ca` image — `einstein/dynamic-keytool:latest` is signed with a CA that expired 2026-05-03 (see Common Issues A1).

```bash
docker run -v /tmp/dktool_repo:/dktool_repo --rm \
  --entrypoint java \
  docker.repo.local.sfdc.net/sfci/infrastructure-security/dynamic-keytool/maddog-ca \
  -cp keytool-generator.jar com.salesforce.sds.keystore.utils.CertificateGenerator \
  -repodir /dktool_repo \
  -role fit.integration-test-service \
  -san integration-test-service.fit.sfdc-role
```

### 4.3 Trigger Falcon deploy

```bash
falcon release latest --deploy \
  --target-selector "falconInstance=test1-uswest2,functionalDomain=einsteintest1" \
  --artifact-details "artifact=docker::sfci:chatbots:service-agentic-reasoner:atlas-daisy,version=PINNED_VERSION(jenkins-chatbots-service-agentic-reasoner-PR-<N>-latest-itest)" \
  --declaration "91f3b1f9-2f58-4147-bdd5-9d9e62208246" \
  --rollback-eligible --non-interactive
```

Wait for `falcon release status` → `COMPLETED` (5-12 min typical).

### 4.4 Verify deploy landed

```bash
out=$(uv run --project ~/soma/service-agentic-reasoner python ~/soma/service-agentic-reasoner/.claude/scripts/agent_api_test.py \
  --tenant-id "<TENANT>" --user-id "<USER>" \
  --instance-endpoint "<ENDPOINT>" \
  --api-base https://test.api.salesforce.com:9443/einstein/ai-agent/v1 \
  --agent-id "<AGENT>" --mtls --no-stream -m "Hi")
echo "$out" | grep build_sha
```

`build_sha` should equal the PR head SHA. If not, Splunk-grep one of the session IDs to see which `k8s_cluster` served the request — agent might be on a different falcon instance.

### 4.5 Run the benchmark via mTLS

```bash
bash ~/soma/workspace/reasoner-pr-testing/examples/show-tool/run_benchmark_mtls.sh
```

Each row's captured `build_sha` should match the PR head — any mismatch means that iteration hit an old pod and shouldn't count.

### 4.6 Diff vs master baseline

```bash
diff <(cut -f1-6 baseline-master/results.tsv) \
     <(cut -f1-6 pr-deployed/results.tsv)
```

Any TRUE → FALSE flip is a candidate regression. Investigate before merging.

### 4.7 Capture evidence in the PR + release the env

Add a "Test plan" / "Evidence" section to the PR description:

- **Local results** — aggregate (e.g., 53/55), known flakes, sample session IDs
- **Falcon deploy activity** — UUID + dashboard link
- **Image SHA** — atlas-daisy sha deployed
- **Deployed mTLS results** — aggregate, build_sha confirmation, sample session IDs
- **Diff vs master baseline** — net change, accepted flakes
- **Regressions investigated** — what was found, what was decided

Then release the env booking via `/env-farm`.

> Sub-skills: `/env-farm` (book/release), `/deploy-and-test-orgfarm-env` (composed deploy + verify), `/test-agent-chat` (mTLS testing), `/moncloud` (verify build_sha, grep markers, find sessions).

## Common issues

### A1. mTLS cert TLS alerts (`certificate_expired` or `unknown_ca`) on a fresh cert

**Symptom:** Handshake fails with `SSLV3_ALERT_CERTIFICATE_EXPIRED` (alert 42) or `unknown_ca` (alert 48), but `openssl x509 -in client.pem -noout -enddate` shows the cert valid until 2029.

**Cause:** Older `docker.repo.local.sfdc.net/einstein/dynamic-keytool:latest` is from 2020 and signs certs with `SFDC Internal Root CA (Fiaz CA)` — that CA expired 2026-05-03. Leaf is fine; chain doesn't validate on SFAP servers whose trust bundle has been refreshed.

**Fix:** Use the `maddog-ca` image (Step 4.2 above).

### A2. Multi-record disambiguation flakes

**Symptom:** Prompt referencing "Acme" returns COL (collect widget) instead of POP.

**Cause:** Multiple Acme records in the test org → agent stops to ask user which.

**Mitigation:** Use specific record references; ≥4/5 threshold tolerates occasional flakes. Document in the dataset's README.

### A3. LLM nondeterminism

≥4/5 iterations is the noise floor. Don't chase 5/5.

### A4. Wrong env routing — build_sha doesn't change after deploy

**Diagnosis:** Splunk-grep the session_id, look at `k8s_cluster`. If it doesn't match the falcon instance deployed to, the agent's traffic is served somewhere else.

## Cross-references

(All paths relative to `~/soma/workspace/reasoner-pr-testing/`.)

- `playbook.md` — full manual
- `examples/show-tool/` — worked example with retrospective
- `examples/template/` — blank skeleton to copy
- `skills/_references/test-agent-skills-decision-tree.md` — picking the right test surface
- `skills/README.md` — index of where each cited sub-skill lives (reasoner-team snapshots in `skills/` vs workspace canonicals in `~/soma/workspace/.claude/skills/`)

ARGUMENTS: $ARGUMENTS
