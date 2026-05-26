# Template benchmark — copy this for your PR

A blank skeleton. Copy the directory, fill in the TODOs, run.

```bash
cp -r ~/soma/workspace/reasoner-pr-testing/examples/template ~/soma/workspace/reasoner-pr-testing/examples/<your-feature>
cd ~/soma/workspace/reasoner-pr-testing/examples/<your-feature>
```

## What's in here

| File | What you customize |
|---|---|
| `prompts.tsv` | Replace TODO rows with your real test cases. Define your own `expected` labels. |
| `analyze.py` | Replace `classify()` with logic that reads the agent's response and emits one of your `expected` labels. |
| `run_benchmark_mtls.sh` | Replace `TENANT_ID`, `USER_ID`, `INSTANCE_ENDPOINT`, `AGENT_ID` defaults with your target agent's values. |
| `run_benchmark_rtc.sh` | Optionally replace `REASONER_MARKER` if your feature emits a different log marker than show-tool. |
| `README.md` | This file — overwrite with your PR's specifics. |

## Quick start

1. **Pick your agent.** The dataset is bound to a specific agent — its actions, its planner, its Gater flags, its org. Source candidates from `falcon/addons/fit-config.tf` (in `service-agentic-reasoner`), the GUS work item, or `chatbots/module-copilot-evaluations`. Record the four IDs you'll need for step 4: `AGENT_ID`, `TENANT_ID`, `USER_ID`, `INSTANCE_ENDPOINT`. If the agent isn't already in rtc, add it (`rtc org add` or copy a config in `runtime-docker-compose/configs/`) before running locally.

2. **Define the binary outcome** for your feature. What signal in the agent's response means "the feature fired"? Decide on two `expected` label values (e.g. `HAS_FOLLOWUPS` / `NO_FOLLOWUPS`, or `POP` / `EMP`, or `YES` / `NO`).

3. **Edit `prompts.tsv`** — replace the TODO rows with your prompts. Aim for 7-9 positives and 4-6 negatives.

4. **Edit `analyze.py`'s `classify()` function** — implement the regex / parsing that maps a response to your `expected` labels. Adjust the pass-counting logic at the bottom of `main()` if your label semantics differ.

5. **Edit `run_benchmark_mtls.sh`** — replace the four `TODO` defaults with the IDs you recorded in step 1.

6. **Run a 1-iter smoke test** to sanity-check the wiring:
   ```bash
   ITERATIONS=1 PROMPTS_FILE=<(head -2 prompts.tsv) bash run_benchmark_rtc.sh
   ```

7. **Run the full benchmark** at both surfaces (see the playbook for details):
   - Local docker-compose: `bash run_benchmark_rtc.sh`
   - Deployed mTLS: `bash run_benchmark_mtls.sh`

## Reference

- See `examples/show-tool/README.md` for a step-by-step retrospective on how a real benchmark was assembled.
- See `~/soma/workspace/reasoner-pr-testing/playbook.md` for the full workflow context.
