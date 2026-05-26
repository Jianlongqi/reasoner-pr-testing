#!/usr/bin/env bash
# Show-tool benchmark — mTLS path against JQI_AEA on einsteintest1.
# Usage: bash run_benchmark_mtls.sh
# Override defaults via env: ITERATIONS=1 PROMPTS_FILE=/tmp/single.tsv bash ...
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# agent_api_test.py lives in the parent repo's .claude/scripts (not in worktrees)
: "${AGENT_API_TEST_SCRIPT:=$HOME/soma/service-agentic-reasoner/.claude/scripts/agent_api_test.py}"
: "${MAIN_REPO:=$HOME/soma/service-agentic-reasoner}"
cd "$MAIN_REPO"

: "${TENANT_ID:=core/falcontest2-core4/00DRZ000005OKyn2AG}"
: "${USER_ID:=005RZ000003SQttYAG}"
: "${INSTANCE_ENDPOINT:=https://orgfarm-d17f36b255.test2.my.pc-rnd.salesforce.com}"
: "${API_BASE:=https://test.api.salesforce.com:9443/einstein/ai-agent/v1}"
: "${AGENT_ID:=0XxRZ000000DjLt0AK}"
: "${ITERATIONS:=5}"
: "${PROMPTS_FILE:=$SCRIPT_DIR/prompts.tsv}"

ts="$(date +%Y%m%dT%H%M%S)"
OUT_DIR="${OUT_DIR:-$SCRIPT_DIR/results/${ts}_mtls}"
mkdir -p "$OUT_DIR/raw"

echo "[mtls] agent=$AGENT_ID iter=$ITERATIONS prompts=$PROMPTS_FILE"
echo "[mtls] out=$OUT_DIR"

tail -n +2 "$PROMPTS_FILE" | while IFS=$'\t' read -r label expected prompt; do
  [ -z "${label:-}" ] && continue
  mkdir -p "$OUT_DIR/raw/$label"
  echo ""
  echo "[$label] $prompt"
  for i in $(seq 1 "$ITERATIONS"); do
    out=$(uv run python "$AGENT_API_TEST_SCRIPT" \
      --tenant-id "$TENANT_ID" \
      --user-id "$USER_ID" \
      --instance-endpoint "$INSTANCE_ENDPOINT" \
      --api-base "$API_BASE" \
      --agent-id "$AGENT_ID" \
      --mtls --no-stream \
      -m "$prompt" 2>&1)
    echo "$out" > "$OUT_DIR/raw/$label/run_$i.log"
    sid=$(echo "$out" | grep -oE '"sessionId":\s*"[^"]+"' | head -1 | grep -oE '"[a-f0-9-]+"' | tr -d '"')
    sha=$(echo "$out" | grep -oE '"build_sha":\s*"[^"]+"' | head -1 | cut -d'"' -f4)
    echo "  run $i: sid=$sid build=$sha"
    sleep 2
  done
done

uv run python "$SCRIPT_DIR/analyze.py" \
  "$OUT_DIR" "$PROMPTS_FILE" mtls > "$OUT_DIR/results.tsv"

echo ""
echo "[done] results: $OUT_DIR/results.tsv"
echo ""
tail -8 "$OUT_DIR/results.tsv"
