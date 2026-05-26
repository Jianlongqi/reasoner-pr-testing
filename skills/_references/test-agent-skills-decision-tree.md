# Test-Agent Skills — Decision Tree

Four skills that all "test an Agentforce agent" but exercise different code paths and serve different needs. This page is the canonical "which one do I pick?" guide.

## Skills at a glance

| Skill | One-line | Backend |
|---|---|---|
| **`/test-agent-chat`** | Send chat messages to a deployed agent on a test env, get raw replies. | Agent API (mTLS) |
| **`/test-agent-assert`** | Run utterances with built-in assertions (topic/action/latency/quality), or test a non-Active committed version. | Evaluation Sync API (mTLS) |
| **`/test-agent-public-api`** | Same as test-agent-chat but for production / sandbox orgs (uses customer JWT, no mTLS). | Agent API (JWT) |
| **`/test-agent-local`** | Talk to a reasoner running in your local docker-compose (or your IDE), bypassing the SFAP gateway entirely. | Local HTTP via `rtc` CLI |

## Decision flow

```
What are you testing?
  │
  ├── Production / sandbox org (real customer org)?
  │       └── /test-agent-public-api
  │
  ├── Local docker-compose reasoner (you're iterating on uncommitted code)?
  │       └── /test-agent-local
  │
  └── Deployed test reasoner (test1, dev4, perf, einstein2, OrgFarm)?
          │
          ├── You want pass/fail assertions (topic, action, latency, quality)?
          │       └── /test-agent-assert
          │
          ├── You need to test a committed-but-not-Active agent version?
          │       └── /test-agent-assert  (planner-id mode bypasses the Active requirement)
          │
          └── You just want raw chat back-and-forth?
                  └── /test-agent-chat
```

## "I want to ___ → use ___"

| Goal | Skill |
|---|---|
| Reproduce a bug a user reported on a test1 OrgFarm | `/test-agent-chat` |
| Reproduce the same bug on production sandbox | `/test-agent-public-api` |
| Iterate on uncommitted reasoner code | `/test-agent-local` |
| Verify "this PR doesn't regress topic routing" | `/test-agent-assert` |
| Verify "this PR doesn't regress action invocation" | `/test-agent-assert` |
| Compare two committed versions of the same agent | `/test-agent-assert` (planner-id mode) |
| Test a draft/committed version that hasn't been activated yet | `/test-agent-assert` (planner-id mode) |
| Capture trace files for step-level debugging | None of these — use `sf agent preview --authoring-bundle` (see `.claude/show_tool_results/REFERENCE_sf_agent_preview_vs_mtls.md`) |
| Run a regression suite against a deployed PR build | `/test-agent-chat` (one shot per utterance), or write a script that loops over `/test-agent-chat` (e.g., `.claude/show_tool_results/run_benchmark_mtls.sh`) |

## Auth and prerequisites at a glance

| Skill | Cert | Token | Other prereq |
|---|---|---|---|
| `/test-agent-chat` | FIT mTLS cert at `/tmp/dktool_repo/` (see test-agent-chat Step 1 — use **maddog-ca** image) | Optional org JWT | VPN |
| `/test-agent-assert` | Same FIT mTLS cert | Optional org JWT | VPN |
| `/test-agent-public-api` | None | Customer org JWT (named user) | VPN |
| `/test-agent-local` | None | None | `rtc services start`, target agent activated locally |

**About the cert:** `/test-agent-chat` and `/test-agent-assert` share the **exact same** FIT mTLS cert. Only generate it once; both skills consume it. As of 2026-05, you must use the `maddog-ca` Docker image (not the legacy `einstein/dynamic-keytool:latest`, whose signing CA expired May 3, 2026).

## Common gotchas

- **Active version requirement** — `/test-agent-chat` requires an Active (Published) BotVersion on the target agent. If you get `404 No valid version available`, either activate via Agent Builder UI, or switch to `/test-agent-assert` with `--planner-id` (which bypasses the requirement).
- **Wrong env routing** — agent `0Xx` IDs are bound to a specific tenant/falcon-instance. JQI_AEA on test2 org actually serves traffic via test1-uswest2/einsteintest1 reasoner pods. Verify with Splunk by looking at the reasoner pod's k8s_cluster after a test run.
- **Cert chain expired** — if you see TLS alert `certificate_expired` (42) or `unknown_ca` (48) from the server, your cert was minted with a CA that the server's trust bundle no longer accepts. Re-mint with the maddog-ca image (see Step 1 of `/test-agent-chat`).
- **OrgFarm orgs need mTLS** — `/test-agent-public-api` against an OrgFarm URL gives 404. Use `/test-agent-chat` instead.

## Cross-references

- **Backend ID model** (BotDefinition `0Xx` vs GenAiPlannerDefinition `16j` vs BotVersion `0X9` vs draft/committed/active state) — `agentforce-metadata-model.md`
- **Verifying which version actually ran** — `agent-test-version-verification.md`
- **`sf agent preview` vs mTLS** (per-step trace inspection vs raw API calls) — `.claude/show_tool_results/REFERENCE_sf_agent_preview_vs_mtls.md`
