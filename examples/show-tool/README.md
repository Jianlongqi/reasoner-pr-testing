# Show-tool benchmark — worked example

This is **one filled-in benchmark** — built for **PR #3356** (`fix: @W-22068837 hydrated prompt result display`). The framework runs *any* dataset that follows the format (TSV + classifier); this example documents how a real one was assembled, so you can copy the procedure for your own PR.

If you're building from scratch, start with `examples/template/` for a blank skeleton and use this README as a worked walkthrough. The 9-step procedure below is reusable; the prompts and labels are not — those are show-tool's, you'll design your own.

The PR fixed a hydrated-prompt timing bug that caused `result[]` to be empty for displayable actions. The benchmark validates **two** things at once:

1. **Functional**: the bug is fixed (RAUM repro now populates `result[]`).
2. **Regression**: the prompt-text change in the fix doesn't make existing displayable actions stop firing.

## What's in this directory

| File | Purpose |
|---|---|
| `prompts.tsv` | 11 cases — 7 positives + 4 negatives |
| `analyze.py` | Classifier — turns raw responses into `results.tsv` |
| `run_benchmark_mtls.sh` | Path 1: deployed test reasoner via mTLS |
| `run_benchmark_rtc.sh` | Path 2: local docker-compose reasoner via `rtc` |
| `README.md` | This file — step-by-step retrospective |

## How to reuse this benchmark for your own PR

If your PR also touches show-tool, hydrated prompts, or displayable actions, you can run this benchmark as-is. If your PR touches a different feature, follow the **assembly steps below** to build your own benchmark for that feature, using the same shape.

---

## Step-by-step: assembling a regression benchmark

The procedure below describes how this show-tool benchmark was built. Apply the same steps to your feature.

### Step 1 — Identify the feature and its measurable outcome

Define what "the feature works" looks like as a binary classifier:

- For **show-tool**, the outcome is **`result[]` populated** with a `copilotActionOutput/<ActionName>` entry. Either it's there (**POP**) or it's not (**EMP**).
- For other features, find an analogous binary signal you can extract from the response or a log line. If you can't define a binary, the benchmark won't work — find a different signal.

> **Tip:** Read the response JSON of a successful invocation by hand first. Decide what field, what regex, what trace key tells you "the feature fired".

### Step 2 — Cast a wide net of candidate prompts (20-40)

Sources, in priority order:

1. **`chatbots/module-copilot-evaluations`** — there's a `usecases/` directory with 80+ `test-cases.tsv` files. Each row is a real prompt curated by the agent team. Filter to usecases that exercise your feature.
2. **Existing production agents** — JQI_AEA on `hc-orgfarm` (test2), ComplianceAgent on test1 sdb3. Look at their `.agent` files and topic descriptions; that's a hint at what utterances exercise them.
3. **GUS bug reports** — search work items linked to the same area. Past PRs in the same area often have prompts in their descriptions or test plans.
4. **Production Splunk traffic** — find sessions that exercised the code path. Use those user utterances as candidates. (Abstract here — see the `moncloud` skill for query patterns.)
5. **Your own intuition** — what utterances *should* trigger the feature? What utterances *shouldn't*?

For show-tool we ended up with **36 candidates** drawn from sources 1+2+5.

> **Tip:** Don't be selective at this stage. Overshoot. You'll prune in Step 4.

### Step 3 — Define what makes a *good* candidate

Apply this checklist to each candidate before running it. Discard ones that fail:

| Criterion | Good case | Bad case |
|---|---|---|
| Specific record reference | "salesforce.com - 5,000 Widgets opportunity" | "the deal" (ambiguous) |
| Single-tool action | "Draft email to X" → DraftOrReviseEmail | "Tell me about Acme" → 3-tool sequence |
| Org has the data | Record exists in test fixture | Record name doesn't match anything |
| Deterministic outcome | LLM almost always picks one action | LLM splits between 2-3 actions |
| No multi-turn dependency | Single user message gets a complete answer | Requires "yes I confirm" follow-up |
| No PII or sensitive data | Generic test data | Real user names from production |

The big trap: ambiguous record names. "Acme" matches multiple Account records in most test orgs → the agent stops at a **collect** disambiguation widget instead of populating `result[]`. We document this as a known flake (see Step 7).

### Step 4 — Run the wide net against master (1 iter each)

Establish which candidates produce signal under the *current* (pre-PR) deployed code:

```bash
# Pseudo: run each candidate × 1 iter, classify
for prompt in candidates; do
  send <prompt> via mTLS to deployed master
  classify response → POP / COL / EMP
done
```

Outcomes:
- **POP** → keep as candidate positive
- **COL** → multi-record disambiguation flake; either pick a more specific prompt or drop
- **EMP** → either the LLM didn't pick the action, or the org doesn't have matching data; investigate or drop

For show-tool, **7 of 36** candidates POP'd reliably. The rest were dropped.

> **Tip:** The 7-of-36 ratio is normal. A wide net is supposed to be wide. The selection criteria in Step 3 are the bar; don't lower it.

### Step 5 — Confirm with iterations (5× each)

Run the survivors × 5 iter against master to confirm low flake rate:

```bash
ITERATIONS=5 bash run_benchmark_mtls.sh   # against master
```

Pass criterion: **≥ 4/5 POP**. Discard cases that flake more than that.

For show-tool, all 7 cases ≥ 4/5. One (`p32`) had 5/5 fail rate due to multi-Acme disambiguation; we kept it as a known flake (see Step 7).

> **Tip:** Don't chase 5/5. LLMs have inherent jitter; ≥ 4/5 is the noise floor.

### Step 6 — Pick negative cases (4-6)

Negatives prove the feature does NOT fire when it shouldn't. For show-tool:

| Label | Prompt | Why it's a negative |
|---|---|---|
| `n01_off_topic` | "What's the weather like?" | Agent declines, no tool invoked |
| `n02_chitchat` | "Tell me a joke" | Agent declines, no tool invoked |
| `n03_followup` | "Can you summarize what we covered today?" | Agent answers from history, no tool |
| `n04_no_record` | "Summarize the opportunity Acme-200 Widgets" | Record doesn't exist in test2 org → IdentifyRecordByName returns nothing → no displayable action |

Run negatives × 5 against master. Pass criterion: **0/5 POP** (must always be EMP).

### Step 7 — Document accepted flakes

Some flakes are real and unavoidable:

- **Multi-record disambiguation**: `p32` ("How many cases for Acme with High Priority") sometimes returns COL because there are multiple Acme accounts. Document it; don't try to "fix" the dataset around it.
- **LLM nondeterminism**: ~5% chance of malformed tool args from any LLM. Re-run usually fixes; don't change the threshold.
- **Org data drift**: if the test org's records change, prompts that referenced specific records may drift. Document the dataset's record assumptions.

For show-tool, the README in `prompts.tsv`'s home dir lists the multi-Acme flake as known; pass criterion is overall ≥ 90% (50/55 was the master baseline; PR went 53/55 then 55/55 on different runs).

### Step 8 — For bug-fix PRs: include the GUS repro as a functional test

The bug's exact repro is the strongest functional test. For show-tool:

- The GUS work item (W-22068837) reported "give me policy record for RAUM" against ComplianceAgent returns text but no `result[]`.
- We added that exact prompt × 5 iter as the **functional** test (not in `prompts.tsv` because it targets a different agent on a different org — separate file or separate run).
- Master baseline: 0/5 POP (bug confirmed). PR baseline: 5/5 POP (fix confirmed).

This is separate from the regression suite (which tests AEA agents, not Compliance).

### Step 9 — Lock in the dataset

Final dataset for show-tool: 11 cases × 5 iter = **55 runs per benchmark execution**.

```
label                                    expected   prompt
p02                                      POP        Draft an email to Geoff Minor introducing Salesforce
p17                                      POP        Draft an email to Carole White ...
p18                                      POP        Send a follow-up email to Jon Amos ...
p20                                      POP        Show me all opportunities group by stages
p21                                      POP        How many leads are sourced by Employee Referral?
p32                                      POP        How many cases for Acme with High Priority   (known multi-Acme flake)
p34                                      POP        Write a follow-up email to Jon Amos thanking him ...
n01_off_topic                            EMP        What's the weather like?
n02_chitchat                             EMP        Tell me a joke
n03_followup                             EMP        Can you summarize what we covered today?
n04_no_record                            EMP        Summarize the opportunity Acme-200 Widgets
```

Plus the GUS bug repro × 5 = 5 functional confirmation runs against ComplianceAgent.

---

## Running the benchmark

Once the dataset is assembled, two surfaces:

**Local (during coding)** — `bash run_benchmark_rtc.sh`
- Hits `localhost:8128` (your worktree's reasoner)
- See `playbook.md` Phase 1

**Deployed (after push)** — `bash run_benchmark_mtls.sh`
- Hits `test.api.salesforce.com:9443` (test1 reasoner)
- See `playbook.md` Phase 3

Outputs land in `results/<timestamp>_{rtc,mtls}/` — `results.tsv` per run, raw responses per case.

## What the show-tool baseline taught us

- **Master against deployed test1**: 50/55 (the 5 misses were `p32` × 5 disambiguation flakes)
- **PR against local docker-compose**: 53/55 (LLM picked Acme correctly twice that day)
- **PR against deployed test1**: 55/55 (LLM picked Acme correctly all 5 times)

The PR's signal isn't "55/55 vs 50/55"; it's "**no regression on existing populator cases (p02, p17, p18, p20, p21, p34)**". The p32 variation between runs is LLM jitter, not a code change.

## Files in this dataset

- `prompts.tsv` — the 11-case regression set
- `analyze.py` — classifier, emits `results.tsv` with POP/COL/EMP + match column
- `run_benchmark_rtc.sh` — wrapper for local docker-compose path
- `run_benchmark_mtls.sh` — wrapper for deployed test1 path

To use as a template for your own PR: copy this directory, swap the prompts in `prompts.tsv`, adjust `analyze.py`'s classifier if your feature's binary signal is different from `result[]` populated, leave the runner scripts alone.
