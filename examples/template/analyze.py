#!/usr/bin/env python3
"""TODO: Classifier for <YOUR_FEATURE> benchmark.

Replace the classify() function below with logic that reads your agent's
response and returns one of the `expected` labels you defined in prompts.tsv.

For example, if your feature appends a Markdown bullet section "## Follow-up
questions" to the agent's reply, your classify() might look like:

    def classify(text: str) -> tuple[str, list[str]]:
        if re.search(r'## Follow-up questions', text):
            return ("HAS_FOLLOWUPS", [])
        return ("NO_FOLLOWUPS", [])

The `actions` list (second tuple element) is optional — use it to capture
extra context (e.g., which action the LLM invoked) for debugging.

Usage: analyze.py <out_dir> <prompts_file> <mode>
  mode: "mtls" or "preview" (preview adds show_tool_in_trace column)
"""
import json
import re
import sys
from pathlib import Path


def classify(text: str) -> tuple[str, list[str]]:
    """TODO: Implement your binary (or trinary) classifier.

    Read the agent's response (full JSON in `text`), decide which `expected`
    label it matches, and return (label, optional_actions_list).
    """
    # TODO — replace this stub
    if "TODO_PATTERN_A" in text:
        return ("TODO_LABEL_A", [])
    return ("TODO_LABEL_B", [])


def session_id(text: str) -> str | None:
    m = re.search(r'"sessionId":\s*"([a-f0-9-]+)"', text)
    return m.group(1) if m else None


def show_tool_in_trace(trace_dir: Path) -> int:
    """Optional — count internal-marker occurrences in trace files (preview mode).

    Replace `__show_tool_results__` with whatever marker your feature emits.
    """
    if not trace_dir.exists():
        return 0
    for tf in trace_dir.glob("*.json"):
        if "__show_tool_results__" in tf.read_text():  # TODO — replace marker
            return 1
    return 0


def main(out_dir: Path, prompts_file: Path, mode: str) -> None:
    expected: dict[str, str] = {}
    with prompts_file.open() as f:
        next(f)
        for line in f:
            parts = line.rstrip("\n").split("\t", 2)
            if len(parts) >= 2:
                expected[parts[0]] = parts[1]

    headers = ["label", "iter", "session_id", "expected", "actual", "match", "actions"]
    if mode == "preview":
        headers.append("trace_marker")
    print("\t".join(headers))

    pos_total = pos_match = neg_total = neg_match = 0
    raw_dir = out_dir / "raw"
    for case_dir in sorted(raw_dir.iterdir()) if raw_dir.exists() else []:
        if not case_dir.is_dir():
            continue
        label = case_dir.name
        exp = expected.get(label, "?")
        for run_file in sorted(case_dir.glob("run_*")):
            text = run_file.read_text()
            cls, actions = classify(text)
            sid = session_id(text) or ""
            m = re.search(r"run_(\d+)", run_file.name)
            iter_n = m.group(1) if m else "?"
            match_str = "TRUE" if cls == exp else "FALSE"
            actions_str = ";".join(actions)
            row = [label, iter_n, sid, exp, cls, match_str, actions_str]
            if mode == "preview":
                trace_dir = out_dir / "traces" / label / f"run_{iter_n}"
                row.append(str(show_tool_in_trace(trace_dir)))
            print("\t".join(row))
            # TODO — adjust pass-counting logic to fit your `expected` labels
            if cls == exp:
                if exp.startswith("TODO_LABEL_A") or exp.startswith("HAS_") or exp == "POP":
                    pos_match += 1
                else:
                    neg_match += 1
            if exp.startswith("TODO_LABEL_A") or exp.startswith("HAS_") or exp == "POP":
                pos_total += 1
            else:
                neg_total += 1

    print("")
    print(f"# === aggregate ({mode}) ===")
    print(f"# positives matched: {pos_match}/{pos_total}")
    print(f"# negatives matched: {neg_match}/{neg_total}")
    print(f"# total match: {pos_match + neg_match}/{pos_total + neg_total}")


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("usage: analyze.py <out_dir> <prompts_file> <mode>", file=sys.stderr)
        sys.exit(2)
    main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
