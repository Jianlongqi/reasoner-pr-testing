---
name: test-agent-chat
description: Test an Agentforce agent via the Agent API (mTLS) against deployed test environments (OrgFarm, test1, dev4, perf) — requires an Active agent version
allowed-tools: Bash(*), Skill(get-orgjwt), Skill(gus)
---

> **Picking the right skill?** See `.claude/references/test-agent-skills-decision-tree.md` for a side-by-side comparison of all four `test-agent-*` skills.

Test an agent via the **Agent API** with mTLS authentication against deployed test environments (Mode A). This bypasses docker-compose entirely — you talk directly to the deployed reasoner through the SFAP gateway on port 9443.

## Architecture at a glance

| | test-agent-chat (this skill) | test-agent-assert |
|---|---|---|
| Endpoint host:port | `test.api.salesforce.com:9443` | `test.api.salesforce.com:9443` (same) |
| API path | `/einstein/ai-agent/v1` | `/einstein/evaluation/v1/tests` |
| Addressing | `--agent-id` (0Xx, `BotDefinition`) only | `--planner-id` (16j) **or** `--agent-id` + `--use-agent-api` |
| Requires Active version? | **Yes** — Agent API resolves BotDefinition → Active BotVersion → planner. No active version = 404. | `--planner-id` mode: **no**. `--use-agent-api` mode: **yes**. |
| Built-in evaluators? | No — returns the agent's raw response | Yes — topic/action/latency/response-quality assertions |
| Use when | You want to exercise the same front door your users hit, or you want raw agent responses | You want structured assertions, or you need to test a committed-but-not-active version |

**When to use this skill:** Testing agents in OrgFarm, test1, dev4, einstein2, or perf — and the agent has an Active version.
**When NOT to use:** For production/sandbox orgs, use `/test-agent-public-api`. For local docker-compose, use `/test-agent-local`. For evaluation with built-in evaluators or for committed-not-active versions, use `/test-agent-assert`.

**Script location:** `.claude/scripts/agent_api_test.py`

**Background on IDs and versioning** — if the distinction between `--agent-id` (BotDefinition, `0Xx`), `--planner-id` (GenAiPlannerDefinition, `16j`), and `--agent-version-id` (BotVersion, `0X9`) is unclear, or if you need to understand draft vs committed vs active state, read `.claude/references/agentforce-metadata-model.md` before running commands.

**Verifying which version actually ran** — UI version labels (e.g. "Version 40 (Committed)") count drafts and DO NOT match backend `BotVersion.VersionNumber` or planner DeveloperName (`<agent>_v40`). Before declaring a test pass/fail, confirm the `planner_name` from Splunk for that session. See `.claude/references/agent-test-version-verification.md`.

The user will provide ARGUMENTS containing some combination of:
- An org URL with credentials (or a GUS work item)
- A FIT config environment name (dev4, test1/einsteintest1, test1/einstein2)
- An agent name or agent ID
- One or more test messages

---

## Step 1: Generate mTLS certificates

FIT identity certs are required for mTLS to the SFAP gateway. These certs only work for low environments (dev4, test1, einstein2, perf — including OrgFarms on those stacks).

**Use the `maddog-ca` image** — the older `docker.repo.local.sfdc.net/einstein/dynamic-keytool:latest` is from 2020 and signs with `SFDC Internal Root CA (Fiaz CA)` which **expired May 3, 2026**. SFAP servers reject the resulting chain with TLS alerts `certificate_expired` (42) or `unknown_ca` (48), even though the leaf says `notAfter=2029`. The `maddog-ca` image signs with a current CA.

```bash
docker run -v /tmp/dktool_repo:/dktool_repo --rm \
  --entrypoint java \
  docker.repo.local.sfdc.net/sfci/infrastructure-security/dynamic-keytool/maddog-ca \
  -cp keytool-generator.jar com.salesforce.sds.keystore.utils.CertificateGenerator \
  -repodir /dktool_repo \
  -role fit.integration-test-service \
  -san integration-test-service.fit.sfdc-role
```

Verify certs were generated:
```bash
ls /tmp/dktool_repo/user/client/certificates/client.pem /tmp/dktool_repo/user/client/keys/client-key.pem /tmp/dktool_repo/ca/cacerts.pem
```

Certs are valid for a limited time. If you get SSL errors, regenerate them.

### Legacy image (DO NOT USE — kept for reference only)

```bash
# OLD — signs with expired SFDC Internal Root CA, will fail handshake on SFAP servers
# whose trust bundle has been refreshed past May 3, 2026.
docker run -v /tmp/dktool_repo/:/dktool_repo \
  docker.repo.local.sfdc.net/einstein/dynamic-keytool \
  "-role fit.integration-test-service -san integration-test-service.fit.sfdc-role"
```

Reference: `https://salesforce-internal.slack.com/archives/C04JGDKLQJ3/p1777890343475489` — root CA expiry thread.

---

## Step 2: Get org identity (choose one)

### Option A: FIT config agents (easiest — no login needed)

For test environments, use the pre-configured agent/org values from `falcon/addons/fit-config.tf`. Pass `--tenant-id` and `--user-id` directly — no JWT or bootstrap login required.

Read `fit-config.tf` and find the `testrunconfig_overrides` block for the target environment. Key fields:

| fit-config.tf field | Script flag |
|---------------------|-------------|
| `tenant_id` | `--tenant-id` |
| `user_id` | `--user-id` |
| `core_org_endpoint` | `--instance-endpoint` |
| `e2e_sa_agent_id` / `e2e_ea_agent_id` | `--agent-id` |
| `e2e_tenant_id` | `--tenant-id` (for e2e agents) |
| `e2e_user_id` | `--user-id` (for e2e agents) |
| `e2e_core_org_endpoint` | `--instance-endpoint` (for e2e agents) |

Example using dev4 config:
```bash
uv run python .claude/scripts/agent_api_test.py \
  --tenant-id "core/falcondeva/00Dfi200000B5UDEA0" \
  --user-id "005fi2000007Y6bAAE" \
  --instance-endpoint "https://orgfarm-0be743938a.deva.my.pc-rnd.salesforce.com/" \
  --api-base https://test.api.salesforce.com:9443/einstein/ai-agent/v1 \
  --agent-id <AGENT_ID_0Xx> \
  --mtls --no-stream \
  -m "hello"
```

**Note:** The agent must have an **Active** version for the Agent API. If you get 404, use `/test-agent-assert` with `--planner-id` instead.

### Option B: Bootstrap login (for OrgFarm with credentials)

**If a GUS work item is provided**, use the `gus` skill to extract org URL, username, and password from the work item.

The script handles JWT acquisition automatically via `--org-url`, `--username`, `--password`. No separate step needed.

### Domain conversion

Convert lightning URLs to classic (my.salesforce.com) format:
- `{instance}.{env}.lightning.{cloud}.force.com` -> `{instance}.{env}.my.{cloud}.salesforce.com`
- Example: `orgfarm-2a17a0a234.test2.lightning.pc-rnd.force.com` -> `orgfarm-2a17a0a234.test2.my.pc-rnd.salesforce.com`

---

## Step 3: Find the agent ID

Query the org's REST API to find the agent ID (0Xx...):

```bash
# Get a session for REST API calls
ORG_URL="<CLASSIC_DOMAIN_URL>"
USERNAME="<USERNAME>"
PASSWORD="<PASSWORD>"

uv run python3 -c "
import requests, json

s = requests.Session()
s.post('${ORG_URL}/', data={'un': '${USERNAME}', 'pw': '${PASSWORD}', 'Login': 'Log In'}, allow_redirects=True, timeout=30)

# Query BotVersion to find agents
resp = s.get('${ORG_URL}/services/data/v62.0/query', params={
    'q': 'SELECT Id, DeveloperName, BotId, Status, VersionNumber FROM BotVersion ORDER BY DeveloperName, VersionNumber DESC'
}, timeout=30)
for r in resp.json().get('records', []):
    print(f\"{r['DeveloperName']:40s} v{r['VersionNumber']:3s} {r['Status']:10s} BotId={r['BotId']}  Id={r['Id']}\")

# Query GenAiPlannerDefinition for agent IDs (0Xx)
resp2 = s.get('${ORG_URL}/services/data/v62.0/query', params={
    'q': 'SELECT Id, DeveloperName, MasterLabel FROM GenAiPlannerDefinition'
}, timeout=30)
print()
for r in resp2.json().get('records', []):
    print(f\"AgentId={r['Id']}  {r['DeveloperName']:40s} {r['MasterLabel']}\")
"
```

The Agent API requires a `GenAiPlannerDefinition` ID (0Xx...) as the agent-id, and the agent must have an **Active** version. If all versions are Inactive, the Agent API will return 404 — use `/test-agent-assert` with `--planner-id` instead (it bypasses the Active requirement).

---

## Step 4: Run the test

### With bootstrap login (OrgFarm credentials)

```bash
cd ~/soma/service-agentic-reasoner

uv run python .claude/scripts/agent_api_test.py \
  --org-url <CLASSIC_DOMAIN_URL> \
  --username <USERNAME> \
  --password <PASSWORD> \
  --api-base https://test.api.salesforce.com:9443/einstein/ai-agent/v1 \
  --agent-id <AGENT_ID_0Xx> \
  --mtls \
  -m "message 1" "message 2" "message 3"
```

### With FIT config IDs (no login needed)

```bash
cd ~/soma/service-agentic-reasoner

uv run python .claude/scripts/agent_api_test.py \
  --tenant-id "<TENANT_ID from fit-config.tf>" \
  --user-id "<USER_ID from fit-config.tf>" \
  --instance-endpoint "<CORE_ORG_ENDPOINT from fit-config.tf>" \
  --api-base https://test.api.salesforce.com:9443/einstein/ai-agent/v1 \
  --agent-id <AGENT_ID_0Xx> \
  --mtls --no-stream \
  -m "hello"
```

### Key flags

| Flag | Description |
|------|-------------|
| `--mtls` | **Required.** Enables mTLS auth (no Bearer token in headers) |
| `--cert-dir` | Path to certs (default: `/tmp/dktool_repo`) |
| `--no-stream` | Use synchronous mode instead of SSE streaming |
| `--no-end` | Keep session alive after messages (for manual follow-up) |
| `--bypass-user` | Send `bypassUser=true` in session creation |
| `--region` | Override region header (default: `us-west-2`) |

### Save output to a log file

```bash
uv run python .claude/scripts/agent_api_test.py \
  --org-url <URL> --username <USER> --password <PASS> \
  --api-base https://test.api.salesforce.com:9443/einstein/ai-agent/v1 \
  --agent-id <AGENT_ID> --mtls \
  -m "hello" 2>&1 | tee /tmp/agent_test_output.log
```

---

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `SSL: CERTIFICATE_VERIFY_FAILED` | Missing certs or local CA bundle out of date | Regenerate certs with the maddog-ca image (Step 1) |
| `SSLV3_ALERT_CERTIFICATE_EXPIRED` (alert 42) or `unknown_ca` (alert 48) from server | Cert was minted with the OLD `einstein/dynamic-keytool:latest` image, whose signing CA expired May 3, 2026. Leaf says `notAfter=2029`, but the chain doesn't validate on SFAP servers whose trust bundle has been refreshed. | Re-mint with the maddog-ca image (Step 1). Confirmed working 2026-05-11. |
| `SSL: [SSL] PEM lib` | Wrong cert password | Certs use `password="password"` — already handled by script |
| `403 Forbidden` / RBAC error | FIT identity not authorized | Ensure cert role is `fit.integration-test-service` |
| `404 Not Found` on session create | Agent has no Active version | Activate the agent, or use `/test-agent-assert` with `--planner-id` |
| `Connection refused` / timeout | Not on VPN | Connect to Salesforce VPN |
| `404` on OrgFarm with public API | OrgFarms require mTLS (port 9443) | You're in the right place — use `--mtls` |

ARGUMENTS: $ARGUMENTS
