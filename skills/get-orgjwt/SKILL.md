---
name: get-orgjwt
description: Use when user wants to get orgjwt from a Salesforce org
allowed-tools: Bash(sf*), Bash(uv*), Bash(curl*)
---
If a work item (W-1234xxxx) is passed in, use the gus skill to open the work item to obtain org URL, user name, and password.

## Domain conversion

If the org URL is a lightning domain, convert to classic domain first:
- `{instance}.{env}.lightning.{cloud}.force.com` → `{instance}.{env}.my.{cloud}.salesforce.com`
- Example: `orgfarm-2a17a0a234.test2.lightning.pc-rnd.force.com` → `orgfarm-2a17a0a234.test2.my.pc-rnd.salesforce.com`

## Method A: Form POST login (preferred — fastest, no browser needed)

Use this when username and password are available (e.g., OrgFarm credentials). Works even when SOAP API login is disabled.

```bash
uv run python3 -c "
import requests

instance_url = '<CLASSIC_DOMAIN_URL>'
username = '<USERNAME>'
password = '<PASSWORD>'

s = requests.Session()
s.post(f'{instance_url}/', data={'un': username, 'pw': password, 'Login': 'Log In'}, allow_redirects=True, timeout=30)
token = s.get(f'{instance_url}/agentforce/bootstrap/nameduser', timeout=30).json()['access_token']
print(token)
" > /tmp/orgjwt_<LABEL>.txt
```

## Method B: Playwright login (fallback — for SSO/MFA or when form POST fails)

Use playwright-cli to navigate to the org URL, log into the website with user name and password.

Once logged in, navigate to `/agentforce/bootstrap/nameduser`.

From the json response, capture the value of "access_token". That is the orgjwt. Since the orgjwt is very long, run `playwright-cli eval "JSON.parse(document.body.innerText).access_token" 2>&1 | grep -A1 "### Result" | tail -1 | tr -d '"' > /tmp/<file_name>` to grab the access_token and save it directly to a tmp file for future use.
