---
name: deploy-and-test-orgfarm-env
description: Deploy a PR branch to orgfarm environments (dev4, test1) via Falcon and verify with FIT + Splunk + Agent API
allowed-tools: Bash(*), Skill(gus), Skill(moncloud-splunk), Skill(test-agent-chat), Skill(env-farm)
---

Deploy a PR to a low environment (dev4 or test1) and verify the bug fix or feature works. This skill handles the full workflow: get PR/GUS context, deploy via Falcon CLI, monitor the release, verify the build via Splunk, run Agent API tests, and check FIT results.

**When to use:** After a PR is ready and you want to deploy + test it on dev4 or test1 before merging.
**Prerequisites:** `falcon login` completed, mTLS certs exist at `/tmp/dktool_repo/`, VPN connected, **environment reserved via `/env-farm`**.

**Verifying which agent version actually ran** — UI version labels (e.g. "Version 40 (Committed)") count drafts and DO NOT match backend `BotVersion.VersionNumber` or planner DeveloperName (`<agent>_v40`). After running tests, confirm the `planner_name` and `build_sha` from Splunk for that session — both matter for "did the fix actually run?". See `.claude/references/agent-test-version-verification.md`.

The user will provide ARGUMENTS containing:
- A PR number (e.g., `#3081`) and/or a GUS work item (e.g., `W-21785586`)
- A target environment: `dev4` or `test1` (default: `dev4`)
- Optionally: specific test instructions, agent ID, org credentials

---

## Environment Configuration

| Config | dev4 | test1/einsteintest1 |
|---|---|---|
| `falconInstance` | `aws-dev4-uswest2` | `test1-uswest2` |
| `functionalDomain` | `einstein` | `einsteintest1` |
| FIT org ID | `00Dfi200000B5UDEA0` | `00DQZ000005aqBh2AI` |
| FIT tenant_id | `core/falcondeva/00Dfi200000B5UDEA0` | `core/falcontest2-core4sdb15/00DQZ000005aqBh2AI` |
| FIT user_id | `005fi2000007Y6bAAE` | `005QZ000003uXcHYAU` |
| FIT core_org_endpoint | `orgfarm-0be743938a.deva.my.pc-rnd.salesforce.com` | `sdb15.test2.pc-rnd.pc-aws.salesforce.com` |
| E2E agent_id (SA) | — | `0XxSB000000YqPB0A0` |
| E2E agent_id (EA) | — | `0XxSB000000YdVB0A0` |
| E2E tenant_id | — | `core/falcontest1-core4sdb3/00DSB00000QcJid2AF` |
| E2E user_id | — | `005SB00000KXDnm` |
| E2E core_org_endpoint | — | `sdb3.test1.pc-rnd.pc-aws.salesforce.com` |
| Splunk instance | `preprod` | `preprod` |

Use the matching row based on the target environment throughout all steps below.

---

## Step 0: Reserve the environment AND wait for CI build (parallel)

These two steps are independent — run them **in parallel** to save time:

1. **Reserve the environment** via `/env-farm` (if not already reserved)
2. **Monitor the CI build** until it passes

**Both must complete before deploying.** Use the Agent tool to run these concurrently.

### Reserve the environment

Reserve the target environment via `/env-farm` to avoid overwriting someone else's test build:

```
/env-farm request agent-svc-reasoner <ENVIRONMENT>
```

If the environment is occupied, join the queue and wait. **Do NOT proceed to deployment until you own the space.**

Skip this step if the user confirms they already own the space.

After testing is complete (end of workflow), release the environment:
```
/env-farm release agent-svc-reasoner <ENVIRONMENT>
```

### Wait for CI build to pass

The PR's CI build must complete successfully before the docker image is available:

```bash
# Check build status
gh pr checks <PR_NUMBER> --repo git.soma.salesforce.com/chatbots/service-agentic-reasoner

# Key checks to wait for:
#   continuous-integration/sfci/build  → must be "pass"
#   strata-falcon/pr-head              → must be "pass"
```

**Do NOT deploy until both checks pass.** The docker image (`jenkins-chatbots-service-agentic-reasoner-PR-<NUMBER>-latest-itest`) is only available after the build succeeds.

To poll until complete:
```bash
for i in $(seq 1 30); do
    BUILD=$(gh pr checks <PR_NUMBER> --repo git.soma.salesforce.com/chatbots/service-agentic-reasoner 2>&1 | grep "continuous-integration/sfci/build" | awk '{print $2}')
    FALCON=$(gh pr checks <PR_NUMBER> --repo git.soma.salesforce.com/chatbots/service-agentic-reasoner 2>&1 | grep "strata-falcon/pr-head" | awk '{print $2}')
    echo "$(date +%H:%M:%S) build=$BUILD falcon=$FALCON"
    [ "$BUILD" = "pass" ] && [ "$FALCON" = "pass" ] && echo "READY TO DEPLOY" && break
    [ "$BUILD" = "fail" ] || [ "$FALCON" = "fail" ] && echo "BUILD FAILED" && break
    sleep 30
done
```

---

## Step 1: Gather context

Get PR details and GUS bug description to understand what to test.

```bash
# Get PR title, branch, files changed
gh pr view <PR_NUMBER> --repo git.soma.salesforce.com/chatbots/service-agentic-reasoner --json title,headRefName,files,body --jq '{title: .title, branch: .headRefName, files: [.files[].path]}'

# Extract GUS work item from PR title (pattern: @W-XXXXXXXX)
# Then query GUS for the bug description
sf data query --json --target-org gus --query "SELECT Name, Subject__c, Details_and_Steps_to_Reproduce__c FROM ADM_Work__c WHERE Name = 'W-XXXXXXXX'"
```

Analyze the bug description and PR changes to determine:
- What the vulnerability/bug/feature is
- Which endpoints or code paths are affected
- What behavior should change after the fix
- What test would verify the fix

---

## Step 2: Deploy

Use Falcon CLI to deploy the PR branch docker image.

**Key values:**
- Declaration UUID: `6bd3cd71-bea8-4de0-8ce2-cf194b3db703` (default deploy for agent-svc-reasoner)
- Docker image tag pattern: `jenkins-chatbots-service-agentic-reasoner-PR-<NUMBER>-latest-itest`
- Target selector: use the environment table above

### Preview first (recommended)

```bash
falcon release latest \
  --declaration 6bd3cd71-bea8-4de0-8ce2-cf194b3db703 \
  --target-selector "falconInstance=<FALCON_INSTANCE>,functionalDomain=<FUNCTIONAL_DOMAIN>" \
  --artifact-details "artifact=docker::sfci:chatbots:service-agentic-reasoner:atlas-daisy, version=PINNED_VERSION(jenkins-chatbots-service-agentic-reasoner-PR-<NUMBER>-latest-itest)" \
  --preview
```

### Execute the release

```bash
falcon release latest \
  --declaration 6bd3cd71-bea8-4de0-8ce2-cf194b3db703 \
  --target-selector "falconInstance=<FALCON_INSTANCE>,functionalDomain=<FUNCTIONAL_DOMAIN>" \
  --artifact-details "artifact=docker::sfci:chatbots:service-agentic-reasoner:atlas-daisy, version=PINNED_VERSION(jenkins-chatbots-service-agentic-reasoner-PR-<NUMBER>-latest-itest)"
```

Note the ROSS execution UUID from the output for tracking.

---

## Step 3: Monitor until deployment completes

Poll `falcon release status` until it shows COMPLETED. Typical deployment takes 5-12 minutes.

```bash
falcon release status
```

**Do NOT start testing until the release shows COMPLETED.** The service may be unavailable (503) during rollout.

Additionally, check for a new FIT PDV run to confirm the deployment reached the target:

Use the FIT MCP tool `get_latest_test_run_id` with:
- falcon_service: `agent-svc-reasoner`
- run_type: `PostDeploymentValidation`
- falcon_instance: `<FALCON_INSTANCE>`
- functional_domain: `<FUNCTIONAL_DOMAIN>`

Then get results with `get_test_run_results` using the test_run_id.

---

## Step 4: Verify build via Splunk

Confirm the deployed build matches the PR by checking Splunk logs on the reasoner.

The `build.*` fields appear in MDC context for sessions processed via the v2/MGR path. Search for recent sessions on the target org:

```bash
moncloud splunk query -i preprod 'search index=globaldefault k8s_container_name="agent-svc-reasoner" "<ORG_ID>" "build.sha" earliest=-15m | head 1'
```

Extract `build.version`, `build.sha`, and `build.message` from the raw log. The `build.message` should reference the PR's GUS work item.

If no logs with `build.sha` appear, find the host IP first:

```bash
moncloud splunk query -i preprod 'search index=globaldefault k8s_container_name="agent-svc-reasoner" "<ORG_ID>" earliest=-15m | head 1'
# Note the host field, then:
moncloud splunk query -i preprod 'search index=globaldefault k8s_container_name="agent-svc-reasoner" host="<HOST>" "build.sha" earliest=-15m | head 1'
```

---

## Step 5: Test via Agent API

### Option A: With OrgFarm credentials (user provides org URL + username + password)

Use the `/test-agent-chat` skill:

```bash
uv run python .claude/scripts/agent_api_test.py \
  --org-url <CLASSIC_DOMAIN_URL> \
  --username <USERNAME> \
  --password <PASSWORD> \
  --api-base https://test.api.salesforce.com:9443/einstein/ai-agent/v1 \
  --agent-id <AGENT_ID_0Xx> \
  --mtls --no-stream \
  -m "message 1" "message 2"
```

**Note:** The agent must have an **Active** (Published) version for the Agent API. If you get 404 "No valid version available", the agent needs to be activated via the Agent Builder UI.

### Option B: With FIT config IDs (no login needed)

```bash
uv run python .claude/scripts/agent_api_test.py \
  --tenant-id "<TENANT_ID>" \
  --user-id "<USER_ID>" \
  --instance-endpoint "<CORE_ORG_ENDPOINT>" \
  --api-base https://test.api.salesforce.com:9443/einstein/ai-agent/v1 \
  --agent-id <AGENT_ID> \
  --mtls --no-stream \
  -m "hello"
```

Use the E2E values from the environment table for test1, or the FIT org values for dev4.

---

## Step 6: Verify specific behavior via Splunk

After running the Agent API test, search Splunk for the session to verify the specific fix/feature:

```bash
moncloud splunk query -i preprod 'search index=globaldefault k8s_container_name="agent-svc-reasoner" "<SESSION_ID>" earliest=-1h'
```

Search for keywords relevant to the fix (e.g., log messages, error patterns, feature flag checks).

---

## Step 7: Check FIT cron tests

FIT cron tests run every 10 minutes inside the cluster and exercise deeper functionality. Check relevant test results:

| Cron | Tests | What it covers |
|------|-------|---------------|
| `SvcAgentReasoner_Voice_Every10minutes` | VoicePlannerWebsocket, VoicePlannerContinueSession | Voice WebSocket flow |
| `SvcAgentReasoner_SOMA_EveryHour` | SOMA happy path | Full agent session flow |
| `SvcAgentReasoner_DetectEndSession_Every10minutes` | DetectEndSession | End session behavior |
| `SvcAgentReasoner_ASA_DSL_Every10minutes` | ASA-DSL-FIT | AgentScript DSL agent |
| `SvcAgentReasoner_SFAPE2E_EveryHour` | SFAPE2E | End-to-end via SFAP |

Use FIT MCP tool `get_test_run_results` with `cron_name`, `falcon_instance=<FALCON_INSTANCE>`, `functional_domain=<FUNCTIONAL_DOMAIN>`.

**Important for dev4:** Do NOT use e2e Agent API tests for dev4 verification — those agents route to **test1**, not dev4. For dev4-specific verification, use Splunk + FIT cron tests.

---

## Step 8: Report results

Summarize findings:

| Check | Status | Details |
|-------|--------|---------|
| CI Build | ... | Build #, pass/fail |
| Deployment | ... | ROSS execution UUID, target environment |
| FIT PDV | ... | All tests passed/failed |
| Build verification | ... | build.sha, build.message matches PR |
| Agent API test | ... | Session ID, agent responded correctly |
| Feature-specific test | ... | Fix/feature verified via Splunk logs |
| FIT cron tests | ... | Relevant cron results |

Offer to update the PR description with the verification results.

---

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `falcon release` fails with auth error | Falcon session expired | Run `falcon login` |
| `--artifact-details` not recognized | Old CLI version | Run `falcon --update` |
| 503 after deployment | Pods still restarting | Wait 30-60s after COMPLETED |
| Build SHA in Splunk doesn't match PR | Another release overwrote yours | Re-deploy with the same command |
| No `build.*` in Splunk logs | Session went through v1 path (no MDC build fields) | Search by host instead of session ID |
| 404 "No valid version available" | Agent has no Active/Published version | Activate via Agent Builder UI |
| `gh pr checks` shows pending forever | Build queue backed up | Check Jenkins URL from checks output |
| e2e agent session hits wrong env | e2e org routes to its home stack | Use the correct org/agent for the target env |
