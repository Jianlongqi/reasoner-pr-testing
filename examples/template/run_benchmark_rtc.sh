#!/usr/bin/env bash
# TEMPLATE — rtc / docker-compose benchmark for <YOUR_FEATURE>.
#
# This path exercises the LOCAL reasoner running on http://localhost:8128,
# which is what you want when validating uncommitted code in your current
# worktree.
#
# Pre-req:
#   1. Local reasoner must be running from THIS worktree:
#        cd <worktree-root> && make run > /tmp/reasoner.log 2>&1 &
#      (Confirm: curl -s http://localhost:8128/health -> {"status":"OK"})
#   2. rtc must be configured for the agent your feature targets. See the
#      test-agent-local skill for the full set-jwt + set-config flow:
#        ~/soma/service-agentic-reasoner/.claude/skills/test-agent-local/SKILL.md
#      (Confirm: cd ~/soma/runtime-docker-compose && uv run rtc org active-config)
#   3. local_dev_feature_flags.json must enable MGR / atlas_v2 if your feature
#      lives there.
#
# Optional — REASONER_MARKER controls what string analyze.py greps in
# reasoner.log to count internal events for the session. Default is the
# show-tool marker; replace with whatever marker your feature emits.
#
# Usage: bash run_benchmark_rtc.sh
# Override defaults via env: ITERATIONS=1 PROMPTS_FILE=/tmp/single.tsv bash ...
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

: "${ITERATIONS:=5}"
: "${RTC_DIR:=$HOME/soma/runtime-docker-compose}"
: "${PROMPTS_FILE:=$SCRIPT_DIR/prompts.tsv}"
: "${REASONER_LOG:=/tmp/reasoner.log}"
: "${REASONER_MARKER:=__show_tool_results__}"   # TODO — replace with your marker

ts="$(date +%Y%m%dT%H%M%S)"
OUT_DIR="${OUT_DIR:-$SCRIPT_DIR/results/${ts}_rtc}"
mkdir -p "$OUT_DIR/raw"

echo "[rtc] iter=$ITERATIONS prompts=$PROMPTS_FILE"
echo "[rtc] out=$OUT_DIR"
echo "[rtc] reasoner: $(curl -s http://localhost:8128/health 2>&1 | head -1)"

cd "$RTC_DIR"

tail -n +2 "$PROMPTS_FILE" | while IFS=$'\t' read -r label expected prompt; do
  [ -z "${label:-}" ] && continue
  mkdir -p "$OUT_DIR/raw/$label"
  echo ""
  echo "[$label] $prompt"
  for i in $(seq 1 "$ITERATIONS"); do
    out=$(uv run rtc session send --message "$prompt" 2>&1) || true
    echo "$out" > "$OUT_DIR/raw/$label/run_$i.json"
    sid=$(echo "$out" | grep -oE '"sessionId":\s*"[^"]+"' | head -1 | grep -oE '"[a-f0-9-]+"' | tr -d '"')
    marker_count=0
    if [ -n "${sid:-}" ] && [ -f "$REASONER_LOG" ]; then
      marker_count=$(grep -c "\"$sid\".*$REASONER_MARKER" "$REASONER_LOG" 2>/dev/null || echo 0)
    fi
    echo "  run $i: sid=$sid marker=$marker_count"
    sleep 2
  done
done

uv run python "$SCRIPT_DIR/analyze.py" \
  "$OUT_DIR" "$PROMPTS_FILE" mtls > "$OUT_DIR/results.tsv"

echo ""
echo "[done] results: $OUT_DIR/results.tsv"
echo ""
tail -8 "$OUT_DIR/results.tsv"
