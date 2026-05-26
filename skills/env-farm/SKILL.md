---
name: env-farm
description: Request and manage environment access via Environment Farm before deployments
allowed-tools: Bash(playwright-cli *), Skill(playwright-cli)
---

Request, check, and release environment access on the Environment Farm (https://still-ridge-80500-d136819c9ef2.herokuapp.com/). **Must be done before any deployment** to dev4, test1, or other shared environments.

**When to use:** Before running `/deploy-and-test-dev4` or any falcon deployment. Also when checking environment availability or releasing a space after testing.

The user will provide ARGUMENTS containing:
- An action: `request`, `check`, `release`, or `status`
- A service name (default: `agent-svc-reasoner`)
- An environment name (e.g., `test1-uswest2`, `aws-dev4-uswest2`, `dev1-uswest2`)

---

## Credentials

| Field | Value |
|---|---|
| URL | `https://still-ridge-80500-d136819c9ef2.herokuapp.com/` |
| Email | The user's `@salesforce.com` email |
| API Key | Get from `#agentforce-bots-release-sync` Slack channel canvas |

If the email or API key is not provided and not previously stored, ask the user.

---

## Step 1: Open and login

```bash
playwright-cli open "https://still-ridge-80500-d136819c9ef2.herokuapp.com/"
# Fill email field
playwright-cli fill <email_ref> "<EMAIL>"
# Fill API key field
playwright-cli fill <apikey_ref> "<API_KEY>"
# Click Access button
playwright-cli click <access_button_ref>
```

After login, the page shows the Dashboard with services, environments, and their status.

---

## Step 2: Find the target service and environment

```bash
# Search for the service
playwright-cli fill <search_ref> "<SERVICE_NAME>"
```

Wait for the dashboard to filter. Take a snapshot or screenshot to see the environments.

Each environment card shows:
- **Environment name** (e.g., `test1-uswest2`)
- **Status**: ✅ Available, or 👤 occupied by `user@salesforce.com`
- **Queue**: "N in queue" if others are waiting
- **Buttons**: "📝 Request" (available) or "📝 Join Queue" (occupied) or "❌ Leave Queue" (already in queue)

---

## Step 3: Take action

### Request (environment is available)

Click the "📝 Request" button on the target environment card. Confirm in the dialog by clicking "Request Access".

After requesting:
- The environment shows your email as the occupant
- Others will see it as occupied and can join the queue
- **You now own the space — safe to deploy**

### Join Queue (environment is occupied)

Click "📝 Join Queue" on the target environment. Confirm by clicking "Request Access".

After joining:
- You're added to the queue
- The dashboard shows "N in queue" and "❌ Leave Queue"
- **Do NOT deploy until you own the space**
- Check back periodically or wait for a Slack notification

### Release (done testing)

When testing is complete, release the environment so others can use it:

Click "🔓 Release" on the environment card you occupy. Confirm in the dialog.

### Check Status

Just search for the service and screenshot the dashboard. Report:
- Which environments are available vs occupied
- Who holds each occupied environment
- Queue length

---

## Step 4: Close browser

```bash
playwright-cli close
```

---

## Common workflows

### Before deployment

```
User: "take test1 for reasoner"
→ Login → Search "agent-svc-reasoner" → Find test1-uswest2
→ If Available: Request → Confirm → "Space taken, safe to deploy"
→ If Occupied: Join Queue → Confirm → "Queued, wait for release"
```

### After testing

```
User: "release test1"
→ Login → Search "agent-svc-reasoner" → Find test1-uswest2
→ Click Release → Confirm → "Released"
```

### Quick status check

```
User: "check env farm for reasoner"
→ Login → Search "agent-svc-reasoner" → Screenshot → Report status
```

---

## Environment mapping

| Deploy target | Environment Farm name |
|---|---|
| `falconInstance=test1-uswest2` | `test1-uswest2` |
| `falconInstance=aws-dev4-uswest2` | `aws-dev4-uswest2` |
| `falconInstance=dev1-uswest2` | `dev1-uswest2` |

## Important rules

1. **Always take the space before deploying.** Deploying without owning the space may overwrite someone else's test build.
2. **Release when done.** Don't hold environments overnight unless actively testing.
3. **Check the queue.** If someone is waiting, finish promptly or coordinate via Slack.
