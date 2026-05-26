# PR Regression Testing Manual — Atlas Daisy / Reasoner

Workflow for testing a reasoner PR end-to-end, organized around the normal dev routine: code, local test, push, orgfarm test. Each step ends with a show-tool callout (PR #3356) showing what that step looked like for a real PR.

No single skill covers the whole flow — each step lists the skills that apply.

## §0. Environment

This manual assumes you have the two reasoner repos checked out:

- **service-agentic-reasoner** — the reasoner (Atlas Daisy)
- **runtime-docker-compose** — the rtc CLI + docker-compose stack

Examples use the standard `~/soma/...` layout. Adjust paths if yours differs.

## §1. Goals

Two pieces of evidence per PR:

1. **Functional** — feature fires on representative inputs (or the GUS repro works, for bug-fix PRs).
2. **Regression** — a test dataset of pre-PR-passing prompts, run at two surfaces (local in step 2, deployed in step 4), with a binary classifier per row. The **same dataset** is reused at both surfaces; deployed-only catches issues docker-compose hides.

## §2. Test agent

The dataset is meaningless without an agent that exercises your code path. The agent provides:

- The actions / tools the feature interacts with
- The instructions / planner behavior the feature changes
- The Gater flags (org-bound) that gate the feature
- The org / tenant context the prompts assume

The agent is a per-feature decision. Show-tool used JQI_AEA (test1-uswest2) for the regression sweep; ComplianceAgent (sdb3) for the W-22068837 RAUM bug repro is a different agent on a different org. A PR can use multiple agents — keep one `prompts.tsv` per agent.

### 2.1 Picking an agent

Source candidates from:

- `falcon/addons/fit-config.tf` in `service-agentic-reasoner` — registered test agents
- The GUS work item — bug-fix PRs usually name the agent
- `chatbots/module-copilot-evaluations` — eval suites tied to specific agents
- Slack `#agentforce-eng` — ask which agent has the action you need

Criteria: has the action your feature touches, has Gater flags you can flip, the org has fixture data your prompts can reference, you have credentials.

### 2.2 Identifiers to record

For each agent, capture once and reuse across the runner scripts:

| Identifier | Used in | Source |
|---|---|---|
| `<agent-config>` (rtc switch name) | step 2 | `runtime-docker-compose/configs/` |
| `AGENT_ID` | step 4 | `falcon/addons/fit-config.tf` or org Setup |
| `TENANT_ID` | step 4 | `core/<pod>/<orgId>` |
| `USER_ID` | step 4 | Org user with the right perms |
| `INSTANCE_ENDPOINT` | step 4 | The orgfarm URL |

Document these in your dataset's README so the next person can rerun.

### 2.3 Adding the agent to rtc

If the agent isn't already in rtc, add it (`rtc org add`, or by copying an existing config in `runtime-docker-compose/configs/`) before running step 2.

> **Skills available**
> - `/sfdc-gus` — read the work item to find the agent the bug was filed against
> - `/rtc` — list / switch / add agent configs

> **Worked example (show-tool)**
> JQI_AEA was already in rtc; one-line switch was enough. The ComplianceAgent path was deployed-only — the bug repro ran against test1 via mTLS without a local rtc step.

## §3. Test data

> **This section describes the framework's expectations for the test data** — file format, conventions, classifier integration. **The contents (which prompts, what `expected` labels mean) are entirely feature-specific.** Show-tool's dataset is one example, not a template you must follow. The framework runs whatever dataset you bring; your job as the PR owner is designing it. Steps 2 and 4 both consume the same dataset.

The test dataset has two parts:

1. **`prompts.tsv`** — the test cases (rows: `label`, `expected`, `prompt`)
2. **`analyze.py`** — the classifier that maps each agent response to one of the `expected` values

### 3.1 prompts.tsv format

Three tab-separated columns. One row per test case.

| Column | What it means |
|---|---|
| `label` | A short ID for the case so results can be tracked. Convention: `p*` for positive cases (feature fires), `n*` for negative cases (feature doesn't fire). Not enforced. |
| `expected` | The outcome you expect. **Labels are yours to define** — they're whatever binary (or trinary) classification your feature produces. The classifier in `analyze.py` decides what to compute and how to compare. |
| `prompt` | The user utterance the agent will receive. |

**Show-tool's example** — feature is "hydrated prompt actions populate `result[]` on the client":

```
label   expected   prompt
p02     POP        Draft an email to Geoff Minor introducing Salesforce
p17     POP        Draft an email to Carole White introducing our new Service Cloud features
n01     EMP        What's the weather like?
```

`POP` = `result[]` populated (feature fired). `EMP` = `result[]` empty (didn't fire). The classifier reads each response, runs a regex for `copilotActionOutput`, decides POP or EMP, compares to `expected`, and reports `match=TRUE/FALSE`.

**A different feature's example** — say a PR adds a "follow-up suggestions" feature where the agent appends a Markdown bullet list of follow-up questions to certain replies:

```
label                expected         prompt
p01_summary          HAS_FOLLOWUPS    Tell me about the Acme account
p02_compare          HAS_FOLLOWUPS    Compare the salesforce.com - 1,000 Widgets and salesforce.com - 5,000 Widgets opportunities
p03_email_draft      HAS_FOLLOWUPS    Draft an email to Jon Amos introducing Service Cloud
n01_off_topic        NO_FOLLOWUPS     What's the weather like?
n02_chitchat         NO_FOLLOWUPS     Tell me a joke
n03_bug_report       NO_FOLLOWUPS     I want to report a bug with the system
```

Same TSV shape; different labels; different classifier. The classifier here would regex for the bullet list section header (e.g. `## Follow-up questions`) and emit `HAS_FOLLOWUPS` or `NO_FOLLOWUPS`.

### 3.2 Sizing

| | Count | Why |
|---|---|---|
| Positive cases | 7-9 | Cases where the feature SHOULD fire — proves the feature works |
| Negative cases | 4-6 | Cases where the feature should NOT fire — proves it isn't over-eagerly applied |
| Total cases | 8-15 | More than this is diminishing returns; less might miss edge cases |
| Iterations per case | × 5 | LLM nondeterminism — single iter is noise, ≥ 4/5 is signal |

A typical benchmark execution: **11 cases × 5 iter = 55 runs**.

### 3.3 Functional + regression cases

A complete dataset has both:

- **Functional cases** — exercise the new feature. For bug-fix PRs, include the exact GUS repro as one of these.
- **Regression cases** — exercise existing features that should keep working.

These can be in one file or separate files. (Show-tool's example splits them: an 11-case AEA regression set in `prompts.tsv`, plus a separate ComplianceAgent RAUM repro run for the bug case. Two different agents, two different orgs.)

### 3.4 Two starting points for building your dataset

**Empty template** — `examples/template/` has a blank `prompts.tsv`, a stub `analyze.py` with TODO markers, and runner scripts pre-wired. Copy the directory, fill in your prompts and classifier.

**Worked example with retrospective** — `examples/show-tool/README.md` walks through how PR-3356's benchmark was built in 9 numbered steps. Useful if you've never assembled one. Briefly:

1. **Identify the feature's binary outcome** — what response signal tells you "the feature fired"?
2. **Cast a wide net** — 20-40 candidate prompts from `chatbots/module-copilot-evaluations`, existing test agents, GUS work items, Splunk, your own intuition.
3. **Apply the good-case checklist** (§3.5) — discard ambiguous, multi-turn, or LLM-split cases.
4. **Run candidates against master, 1 iter each** — keep the ones that produce the expected signal.
5. **Confirm with × 5 iterations** — keep cases ≥ 4/5. Discard the rest.
6. **Pick negative cases** — 4-6 prompts that should NOT fire the feature.
7. **Document accepted flakes** — track org-data flakes, multi-record disambiguation, etc., explicitly.
8. **For bug-fix PRs, add the GUS repro as a functional test.**

### 3.5 Good-case checklist

Apply this to every candidate before keeping it:

| Criterion | Good case | Bad case |
|---|---|---|
| Specific record reference | "salesforce.com - 5,000 Widgets opportunity" | "the deal" |
| Single-tool action | "Draft email to X" → `DraftOrReviseEmail` | "Tell me about Acme" → 3-tool sequence |
| Org has the data | Record exists in test fixture | Record name doesn't match anything |
| Deterministic outcome | LLM almost always picks one action | LLM splits between 2-3 actions |
| No multi-turn dependency | Single user message gets a complete answer | Requires "yes I confirm" follow-up |
| No PII or sensitive data | Generic test data | Real user names from production |

The big trap: ambiguous record names. "Acme" matches multiple Account records in most test orgs → the agent stops at a *collect* disambiguation widget instead of populating `result[]`.

### 3.6 Edge cases and accepted flakes

Some flakes are real and unavoidable. Don't try to engineer them away:

- **Multi-record disambiguation** — prompts that match multiple records can return COL (collect widget) instead of POP. If keeping the case, document it as a known flake; don't change the threshold to compensate.
- **LLM cold starts** — occasional malformed JSON in tool args. Rare; re-run usually fixes.
- **Org data drift** — if the test org's records change, prompts referencing them may drift. Track which org/records the dataset assumes.

> **Skills available**
> - `/sfdc-gus` — read the work item that motivated the PR; useful when sourcing the bug repro
> - `/moncloud` — find production traffic that exercised your feature; mine real user utterances as candidate prompts

> **Worked example (show-tool)**
> The show-tool benchmark was assembled from 36 candidates → 7 master populators (DraftOrReviseEmail × 4, QueryRecordsWithAggregate × 3) + 4 negatives. Plus a separate ComplianceAgent RAUM repro for the bug case. Full retrospective in `examples/show-tool/README.md`.

---

## §4. Step 1+2 — Code, then local test with the dataset

Local exercises uncommitted code; full `/tmp/reasoner.log` access; ~5s per request. Doesn't exercise SFAP / mesh policies — Phase 3 covers those.

### Setup

```bash
# 1. Services
cd ~/soma/runtime-docker-compose && rtc services start

# 2. Reasoner from your worktree (restart after every code change)
cd <your-worktree>
make run > /tmp/reasoner.log 2>&1 &
# wait for http://localhost:8128/health

# 3. local_dev_feature_flags.json
#    af_agent_svc_reasoner_enable_mgr: true     (for atlas_v2 / MGR path)

# 4. rtc config for your target agent
python3 /tmp/switch_rtc_config.py <agent-config>
```

### Run

```bash
bash examples/show-tool/run_benchmark_rtc.sh
# smoke: ITERATIONS=1 PROMPTS_FILE=/tmp/single.tsv bash ...
```

Wraps `rtc session send` per case × N iter → raw responses to `results/<ts>_rtc/raw/<label>/run_<i>.json` → `analyze.py` → `results.tsv`.

### Read

`results.tsv`: one row per (case, iter) plus an aggregate footer.

```
label    iter   session_id   expected   actual   match   actions
p02      1      019e...      POP        POP      TRUE    DraftOrReviseEmail_
...
# === aggregate (rtc) ===
# positives: 35/35   negatives: 20/20   total: 55/55
```

Step-level evidence:
```bash
grep "<sid>" /tmp/reasoner.log | grep "<your_marker>"
```

### Diff workflow

1. Run benchmark on master → save baseline `results.tsv`
2. Edit code, restart reasoner, run again
3. `diff <(cut -f1-6 baseline/results.tsv) <(cut -f1-6 latest/results.tsv)`
4. Clean diff (or only known flakes) → ready for Phase 2

### Local disagrees with expected

- **Stale code**: `ps aux | grep uvicorn` — confirm the running pid is from your worktree
- **Wrong agent**: `cd ~/soma/runtime-docker-compose && uv run rtc org active-config`
- **Feature flag off**: edit `local_dev_feature_flags.json`, restart reasoner
- **rtc not routing**: `rtc services status`

> **Skills available**
> `/test-agent-local` — one-off cases via rtc.
> `/rtc` — agent config / JWT management.

> **show-tool**: 0/35 POP on master with the bug → 53/55 on PR after the timing fix; the 2 misses were the multi-Acme `p32` flake.

---

## §5. Step 3 — Push and monitor CI

Push your branch. CI builds a docker image and runs unit tests, lint, SAST, SonarQube. Don't deploy until CI is fully green.

### What to watch

| Check | What it gates |
|---|---|
| `continuous-integration/sfci/build` | The actual Jenkins build — must pass to produce the docker image you'll deploy |
| `SonarQube Code Analysis` | Quality gate (coverage, code smells, duplication on new code) |
| `strata-falcon/pr-head` | Falcon-side PR-build readiness |
| `Lock The Line Check`, `CODEOWNERS Validation`, `Credential Scanning` | Compliance — usually pass automatically |

`gh pr checks <PR>` shows all of them. Watch for both `pass` *and* a recent timestamp — a stale `pass` from before your latest push isn't valid.

### Diagnosing SonarQube failures

SonarQube fails the gate if any "new code" condition is too high:

- `new_line_coverage < 80%` — write more tests on the lines you added
- `new_maintainability_rating > 1` — code smells, often **cognitive complexity** on a single function
- `new_duplicated_lines_density > 3%` — duplicated changes (often genuine when sweeping fixture files)
- `new_reliability_rating > 1` — bugs flagged by the rule set
- `new_security_rating > 1` — security smells (rare on backend code)

Use the `sfdc-sonar` skill or curl directly:

```bash
TOKEN=$(sfdc-auth get --service sonarqube --format json | python3 -c "import json,sys; print(json.load(sys.stdin)['token'])")
SONAR=https://sonarqube.sfcq.buildndeliver-s.aws-esvc1-useast2.aws.sfdc.cl

curl -s -u "$TOKEN:" "$SONAR/api/qualitygates/project_status?projectKey=chatbots.service-agentic-reasoner&pullRequest=<N>" \
  | python3 -m json.tool

curl -s -u "$TOKEN:" "$SONAR/api/issues/search?componentKeys=chatbots.service-agentic-reasoner&pullRequest=<N>&statuses=OPEN" \
  | python3 -m json.tool
```

### When CI says pass but you don't trust it

Run the equivalent check locally:

```bash
make test-unit                    # full unit suite
uv run pytype atlas atlas_v2     # type checks (CI runs them too)
make pre-commit                   # format + smaller test scope
```

Per the rule: don't push if `make test-unit` is failing locally. Pre-commit hooks help here.

> **Skills available**
> - `/sfdc-sonar` — fetch SonarQube quality gate status and per-issue details for a PR
> - `/sfdc-jenkins` — Jenkins build status and console logs

> **Worked example (show-tool)**
> PR-3356's first build push hit a SonarQube failure: `python:S3776` "Cognitive Complexity 25/15" on `_execute_action`. We refactored to extract `_process_hydrated_prompt_or_yield` (no behavior change), the complexity dropped below 15, and SonarQube flipped from FAIL to PASS. Coverage was 100% on changed lines — that part was fine.

---

## §6. Step 4 — Orgfarm test with the same dataset

Even with a clean local pass, you should validate against the deployed PR build on `test1` or `dev4`. Production-shape infrastructure surfaces things that don't exist in docker-compose: real SFAP, real mesh policies, real CDP/STDM pipelines, real auth.

### Step 1 — Book the env

Shared test envs (test1-uswest2/einsteintest1, dev4) get overwritten when someone else deploys. **Book first.** Use `/env-farm`:

```
/env-farm request agent-svc-reasoner test1
```

If the env is occupied, queue and wait. Don't deploy without owning the slot.

After Phase 4 cleanup, release the booking:

```
/env-farm release agent-svc-reasoner test1
```

### Step 2 — Refresh mTLS certs

If your local certs are older than ~5 days, refresh them. Use the `maddog-ca` Docker image — the older `einstein/dynamic-keytool:latest` was signed with a CA that expired 2026-05-03 (see Appendix A1).

```bash
docker run -v /tmp/dktool_repo:/dktool_repo --rm \
  --entrypoint java \
  docker.repo.local.sfdc.net/sfci/infrastructure-security/dynamic-keytool/maddog-ca \
  -cp keytool-generator.jar com.salesforce.sds.keystore.utils.CertificateGenerator \
  -repodir /dktool_repo \
  -role fit.integration-test-service \
  -san integration-test-service.fit.sfdc-role
```

Verify: `openssl x509 -in /tmp/dktool_repo/user/client/certificates/client.pem -noout -enddate` should show a date 2-3 years out.

### Step 3 — Trigger Falcon deploy

The deploy command pins the atlas-daisy docker image to your PR's specific build:

```bash
falcon release latest --deploy \
  --target-selector "falconInstance=test1-uswest2,functionalDomain=einsteintest1" \
  --artifact-details "artifact=docker::sfci:chatbots:service-agentic-reasoner:atlas-daisy,version=PINNED_VERSION(jenkins-chatbots-service-agentic-reasoner-PR-<N>-latest-itest)" \
  --declaration "91f3b1f9-2f58-4147-bdd5-9d9e62208246" \
  --rollback-eligible \
  --non-interactive
```

Replace `<N>` with your PR number. Note the activity UUID from the output.

For dev4: change `--target-selector` to `falconInstance=aws-dev4-uswest2,functionalDomain=einstein`.

### Step 4 — Wait for COMPLETED

Poll until done (typically 5-12 minutes):

```bash
falcon release status <activity-uuid>   # or just `falcon release status` for the latest
```

When it shows `COMPLETED`, the new image is on the pods. Don't run tests during the rollout — you'll get a mix of old and new pod responses.

### Step 5 — Verify the deploy landed

The fastest check is to send a `Hi` and inspect the build_sha:

```bash
out=$(uv run --project ~/soma/service-agentic-reasoner python ~/soma/service-agentic-reasoner/.claude/scripts/agent_api_test.py \
  --tenant-id "<TENANT>" \
  --user-id "<USER>" \
  --instance-endpoint "<ENDPOINT>" \
  --api-base https://test.api.salesforce.com:9443/einstein/ai-agent/v1 \
  --agent-id "<AGENT>" \
  --mtls --no-stream \
  -m "Hi" 2>&1)
echo "$out" | grep -oE '"build_sha":\s*"[^"]+"' | head -1
```

The `build_sha` should equal your PR head. If it doesn't, two possibilities:

1. The deploy is still rolling out — wait and retry.
2. Your agent is on a different falcon instance — check Splunk for which `k8s_cluster` served the request, and confirm you deployed to the right place.

### Step 6 — Run the benchmark

```bash
bash examples/show-tool/run_benchmark_mtls.sh
```

Output goes to `results/<ts>_mtls/`. Each row's `build_sha` should be your PR head — that's logged so you can confirm every iteration hit the right code.

### Step 7 — Diff against the master baseline

If you captured a baseline in Phase 1 against master, diff:

```bash
diff <(cut -f1-6 baseline-master/results.tsv) \
     <(cut -f1-6 latest-pr/results.tsv)
```

Any row where `match` flipped from TRUE to FALSE is a candidate regression. Investigate before merging.

### When deployed disagrees with local

This is the case Phase 3 exists for. Possible causes:

- **SFAP policy** — request rejected at the gateway before reaching the reasoner. Check Splunk for the session in the SFAP-side logs (different index).
- **Mesh routing** — request landed on a pod still running the old build. Re-check `build_sha`.
- **Fixture/data difference** — the test1 org has different records than your local docker-compose seed.
- **Real network latency** — some timing-sensitive flows expose differently.

Mitigation: grep Splunk for the session, look at the full reasoner trace there. The `moncloud` skill helps.

> **Skills available**
> - `/env-farm` — book/release shared test envs (don't skip this)
> - `/deploy-and-test-orgfarm-env` — orchestrates the full deploy + verify + test flow as one skill
> - `/test-agent-chat` — mTLS testing of a deployed agent
> - `/moncloud` — verify build_sha, grep show-tool invocations, find sessions in production logs

> **Worked example (show-tool)**
> Booked test1, deployed PR-3356 build `ab861ef37` (image sha `2293ce0f...`), refreshed certs with maddog-ca image. The mTLS sweep returned 55/55 — perfect score. p32's multi-Acme flake didn't surface that day; LLM picked the right Acme all 5 times. The benchmark proved both no-regression on existing populator cases and the bug fix on the deployed PR build.

### Step 8 — Capture evidence in the PR + release the env

Add a "Test plan" or "Evidence" section to the PR description with:

- **Local results** — aggregate (e.g., 53/55), known flakes, reasoner.log session ids if relevant
- **Falcon deploy activity** — UUID + dashboard link
- **Image SHA** — the atlas-daisy sha you deployed
- **Deployed mTLS results** — aggregate, build_sha confirmation, sample session ids
- **Diff vs master baseline** — net change (e.g., "0 regressions, p32 LLM jitter improved 0/5 → 5/5")
- **Accepted flakes** — name them so a reviewer doesn't ask

Then clean up:

- Release env booking: `/env-farm release agent-svc-reasoner test1`
- Move benchmark scripts/results out of the worktree if you want to keep them (`.claude/*` is gitignored and vanishes on `git worktree remove`)

---

## Appendix

### A1. mTLS cert TLS alerts (`certificate_expired` or `unknown_ca`) on a fresh cert

**Symptom:** mTLS handshake fails with `SSLV3_ALERT_CERTIFICATE_EXPIRED` (alert 42) or `unknown_ca` (alert 48), even though `openssl x509 -in client.pem -noout -enddate` shows the cert valid until 2029.

**Cause:** Older `docker.repo.local.sfdc.net/einstein/dynamic-keytool:latest` image is from 2020 and signs certs with `SFDC Internal Root CA (Fiaz CA)` — that CA expired 2026-05-03. The leaf cert is fine but the chain doesn't validate on SFAP servers whose trust bundle has been refreshed.

**Fix:** Use the `maddog-ca` image (Phase 3 §2 above). Confirmed working 2026-05-11.

Reference Slack thread: `#einstein-sdk-tools-public` 2026-05-04, thread starting at `p1777890343475489`.

### A2. Multi-record disambiguation flakes

**Symptom:** A prompt referencing a record (e.g., "Acme") sometimes returns a `collect` widget instead of populating `result[]`.

**Cause:** Multiple records in the test org match the name. The agent's `IdentifyRecordByName` returns >1 candidate, and the agent stops to ask the user which one.

**Mitigation:** Use specific record references ("salesforce.com - 1,000 Widgets" instead of "the deal"). Document accepted flakes; ≥4/5 threshold tolerates them.

### A3. LLM nondeterminism

**Symptom:** Same prompt picks different actions on different runs.

**Mitigation:** 5 iterations per case; ≥4/5 match is the noise floor. Don't try to push to 5/5 — LLMs have inherent jitter.

### A4. Wrong env routing — build_sha doesn't change after deploy

**Symptom:** You deployed your PR build, but the post-deploy `build_sha` probe returns the old build (typically master).

**Cause:** Your agent ID's traffic is served by a different falcon instance than the one you deployed to. Even though the org URL says "test2", the actual reasoner cluster handling the request might be on a different stack.

**Diagnosis:**

```bash
# Splunk grep your session_id, look at k8s_cluster
moncloud splunk query -i preprod 'search index=globaldefault k8s_container_name="agent-svc-reasoner" "<session_id>" | head 1'
```

Confirm the `k8s_cluster` field matches the falcon instance you deployed to (e.g., `sam-processing1` for test1-uswest2).

---

## Cross-references

- `examples/show-tool/` — full benchmark for PR-3356 (assembly retrospective in `examples/show-tool/README.md`)
- `examples/template/` — blank skeleton to copy
- `skills/_references/test-agent-skills-decision-tree.md` — picking the right test surface
- `skills/README.md` — index of where each cited sub-skill lives (this dir vs workspace `.claude/skills/`)
