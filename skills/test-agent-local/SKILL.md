---
name: test-agent-local
description: API-based debug workflow — get org JWT, configure agent via rtc CLI, send test messages via API, and verify logs. For Chat UI debugging, use /rtc-chat-ui-debug instead.
allowed-tools: Bash(*), Skill(gus)
---

> **Picking the right skill?** See `.claude/references/test-agent-skills-decision-tree.md` for a side-by-side comparison of all four `test-agent-*` skills.

You are an API-based debugging assistant. Your job is to help the user test an agent conversation against their local reasoner instance using the `rtc` CLI and inspect the resulting logs.

**Note:** This skill uses the rtc CLI to send messages via API. For interactive Chat UI debugging via http://127.0.0.1:9898/, use `/rtc-chat-ui-debug` instead.

**Architecture reference:** See `agent-skills/service-agentic-reasoner/references/reasoner-architecture.md` for:
- API routing paths (V1 Published vs V2 Draft vs Turner)
- "V2" disambiguation (API V2 vs atlas_v2 engine)
- Version number mapping (project versions vs bot versions)
- Domain format conversion (lightning vs classic)

**Verifying which agent version actually ran** — UI version labels (e.g. "Version 40 (Committed)") count drafts and DO NOT match backend `BotVersion.VersionNumber` or planner DeveloperName (`<agent>_v40`). After running tests against a deployed reasoner, confirm the `planner_name` from logs/Splunk for the session. See `.claude/references/agent-test-version-verification.md`.

The user will provide ARGUMENTS containing some combination of:
- A GUS work item (W-XXXXXXXX) or org URL with credentials
- An agent name to test
- A conversation (one or more messages to send)

Follow the steps below in order. Skip steps that are already satisfied (e.g., JWT already set, agent already configured).

---

## Step 1: Obtain org credentials

**If a GUS work item is provided:**
- Use the `gus` skill to query the work item: `sf data query --json --query "SELECT Name, Subject__c, Details_and_Steps_to_Reproduce__c, Status__c FROM ADM_Work__c WHERE Name = 'W-XXXXXXXX'"`
- Parse the `Details_and_Steps_to_Reproduce__c` HTML to extract:
  - **Org URL** (e.g., `https://sdb14.test2.pc-rnd.pc-aws.salesforce.com`)
  - **Username** (e.g., `epic.out.xxxxx@orgfarm.salesforce.com`)
  - **Password** (e.g., `orgfarm1234`)
- If credentials are not found in the work item, ask the user.

**If a URL is provided directly:**
- Ask the user for username and password if not provided.

---

## Step 2: Get JWT token

If you already have a JWT (e.g., from `/get-orgjwt`), skip this step entirely.

### Domain conversion

API calls require the **classic domain** (`my.salesforce.com`), not the lightning domain. If the user provides a lightning URL, convert it first:
- `{instance}.{env}.lightning.{cloud}.force.com` → `{instance}.{env}.my.{cloud}.salesforce.com`
- Example: `orgfarm-2a17a0a234.test2.lightning.pc-rnd.force.com` → `orgfarm-2a17a0a234.test2.my.pc-rnd.salesforce.com`

### Option A: Form POST login (preferred — fully automated, no browser needed)

Use this when username and password are available (e.g., OrgFarm credentials from GUS tickets). This simulates a browser form login and works even when SOAP API login is disabled.

```bash
uv run python3 -c "
import requests

instance_url = '<CLASSIC_DOMAIN_URL>'  # must be my.salesforce.com domain
username = '<USERNAME>'
password = '<PASSWORD>'

s = requests.Session()

# 1. POST login form (simulates browser login)
s.post(f'{instance_url}/', data={
    'un': username,
    'pw': password,
    'Login': 'Log In'
}, allow_redirects=True, timeout=30)

# 2. Get org JWT via Agentforce bootstrap endpoint
token = s.get(f'{instance_url}/agentforce/bootstrap/nameduser', timeout=30).json()['access_token']
print(token)
" > /tmp/orgjwt_<WORK_ITEM_OR_LABEL>.txt
```

**Why this over SOAP?** Many OrgFarm/test orgs have SOAP API login disabled by policy. The form POST approach bypasses this restriction by using the standard web login flow.

### Option B: SOAP login (fallback — if form POST fails)

Use this when the org supports SOAP API login (some production orgs).

```bash
uv run python3 -c "
import requests, re

instance_url = '<CLASSIC_DOMAIN_URL>'  # must be my.salesforce.com domain
username = '<USERNAME>'
password = '<PASSWORD>'

# 1. SOAP login to get session ID
soap_body = f'''<?xml version=\"1.0\" encoding=\"utf-8\"?>
<env:Envelope xmlns:xsd=\"http://www.w3.org/2001/XMLSchema\"
    xmlns:xsi=\"http://www.w3.org/2001/XMLSchema-instance\"
    xmlns:env=\"http://schemas.xmlsoap.org/soap/envelope/\">
  <env:Body>
    <n1:login xmlns:n1=\"urn:partner.soap.sforce.com\">
      <n1:username>{username}</n1:username>
      <n1:password>{password}</n1:password>
    </n1:login>
  </env:Body>
</env:Envelope>'''

resp = requests.post(f'{instance_url}/services/Soap/u/58.0',
    data=soap_body, headers={'Content-Type': 'text/xml', 'SOAPAction': 'login'})
session_id = re.search(r'<sessionId>(.+?)</sessionId>', resp.text).group(1)

# 2. Exchange session ID for org JWT via bootstrap
s = requests.Session()
s.get(f'{instance_url}/secur/frontdoor.jsp?sid={session_id}')
token = s.get(f'{instance_url}/agentforce/bootstrap/nameduser').json()['access_token']
print(token)
" > /tmp/orgjwt_<WORK_ITEM_OR_LABEL>.txt
```

**Note:** Use API version 58.0 — some orgs reject newer versions for SOAP login.

### Option C: sf CLI interactive login (fallback — for SSO/MFA orgs)

Use this when password-based login is not possible (SSO, MFA required).

```bash
# 1. Login via browser (user authenticates manually)
sf org login web --instance-url <CLASSIC_DOMAIN_URL>

# 2. Get session ID
sf org display --target-org <USERNAME> --json
# Extract "accessToken" and "instanceUrl" from the JSON output

# 3. Exchange session ID for org JWT
uv run python3 -c "
import requests
session_id = '<SESSION_ID>'
instance_url = '<INSTANCE_URL>'
s = requests.Session()
s.get(f'{instance_url}/secur/frontdoor.jsp?sid={session_id}')
token = s.get(f'{instance_url}/agentforce/bootstrap/nameduser').json()['access_token']
print(token)
" > /tmp/orgjwt_<WORK_ITEM_OR_LABEL>.txt
```

### Option D: Playwright-based login (`/get-orgjwt`)

Use `/get-orgjwt` as a last resort when all other options fail (e.g., orgs requiring JavaScript-heavy login flows). It returns a JWT saved to a tmp file.

---

## Step 3: Configure rtc and start session

All rtc commands must be run from `~/soma/runtime-docker-compose`.

```bash
cd ~/soma/runtime-docker-compose

# 3a. Set JWT
ORG_JWT=$(cat /tmp/orgjwt_<LABEL>.txt)
uv run rtc org set-jwt --json --org-jwt "$ORG_JWT"

# 3b. List agents and find the requested agent
uv run rtc org list-bots --json
# Filter output for the agent name the user requested

# 3c. Configure the agent (use values from set-jwt response and list-bots)
uv run rtc org set-config --json \
  --org-id "<ORG_ID>" \
  --tenant-id "<TENANT_ID>" \
  --org-endpoint "<ORG_ENDPOINT>" \
  --agent-id "<AGENT_ID>" \
  --agent-version-id "<AGENT_VERSION_ID>" \
  --user-id "<USER_ID>" \
  --name debug \
  --set-active

# 3d. Send messages
# First message auto-starts a session:
uv run rtc session send --message "<FIRST_MESSAGE>"

# Capture session_id for follow-ups:
SESSION_ID="$(uv run rtc session send --message "<MESSAGE>" | jq -r '.session_id')"

# Follow-up messages on same session:
uv run rtc session send --session-id "$SESSION_ID" --message "<NEXT_MESSAGE>"
```

**Agent selection notes:**
- If the agent name has multiple versions, prefer the **Active** version with the highest version number.
- If the agent is in DRAFT/INACTIVE status, inform the user it must be activated first.
- Show the user which agent/version was selected before sending messages.
- If the user specifies a project version number (e.g., "version 11"), cross-reference with `rtc org list-projects --include-versions` and `rtc org list-bots` to find the correct `agent-version-id`. See the architecture reference for version mapping details.

**Handling Confirm responses:**
- If the agent returns a `type: "Confirm"` message, show the user what action will be taken and ask for confirmation before sending "yes" as the next message.

---

## Step 4: Verify logs

After the conversation completes, inspect logs from both the local reasoner and docker services.

### Local reasoner logs
The local reasoner runs via `uv run uvicorn atlas.main:app --reload --port 8128` and logs to `/tmp/reasoner.log`.

```bash
# Search reasoner log for the session
grep "$SESSION_ID" /tmp/reasoner.log | tail -50

# Check for errors
grep -i "error\|exception\|traceback" /tmp/reasoner.log | tail -30

# Full recent log tail
tail -200 /tmp/reasoner.log
```

### Docker service logs (via rtc)
```bash
cd ~/soma/runtime-docker-compose

# Check service health
uv run rtc info status

# API gateway logs filtered by session
uv run rtc info logs api --session-id "$SESSION_ID" --tail 500 --timestamps

# Worker logs
uv run rtc info logs worker --since 15m --contains "ERROR" --tail 1000

# bot-svc-api logs (via docker directly)
docker logs runtime-docker-compose-bot-svc-api-1 --since 15m 2>&1 | tail -200

# bot-svc-llmagent logs
docker logs runtime-docker-compose-bot-svc-llmagent-1 --since 15m 2>&1 | tail -200
```

### What to look for
- **Action execution**: Did the agent invoke the correct actions/tools?
- **LLM calls**: Were LLM requests and responses as expected?
- **Errors/Exceptions**: Any stack traces or error messages?
- **Latency**: How long did each step take?
- **Session flow**: Was the session created, messages routed correctly through bot-svc-api → bot-svc-llmagent → reasoner?
- **Engine used**: Check `plannerMetrics.other.atlas_v2` — `true` means MGR/graph runtime, absent means legacy atlas

Summarize findings to the user including:
- Agent name/version used
- Session ID
- Each message sent and response received
- Any errors or unexpected behavior found in logs
- Build version (from plannerMetrics in response)

ARGUMENTS: $ARGUMENTS
