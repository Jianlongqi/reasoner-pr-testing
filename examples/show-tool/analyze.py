#!/usr/bin/env python3
"""Classify benchmark runs into POP/COL/EMP and emit results.tsv.

Usage: analyze.py <out_dir> <prompts_file> <mode>
  mode: "mtls" or "preview" (preview adds show_tool_in_trace column)
"""
import json
import re
import sys
from pathlib import Path


def classify(text: str) -> tuple[str, list[str]]:
    pop = bool(re.search(r'"result":\s*\[\s*\{[^]]*?copilotActionOutput', text, re.DOTALL))
    col = '"collect":' in text and '"copilotActionOutput' in text
    actions = sorted(set(re.findall(r"copilotActionOutput/([A-Za-z_]+)", text)))
    if pop:
        return ("POP", actions)
    if col:
        return ("COL", actions)
    return ("EMP", actions)


def session_id(text: str) -> str | None:
    m = re.search(r'"sessionId":\s*"([a-f0-9-]+)"', text)
    return m.group(1) if m else None


def show_tool_in_trace(trace_dir: Path) -> int:
    if not trace_dir.exists():
        return 0
    for tf in trace_dir.glob("*.json"):
        if "__show_tool_results__" in tf.read_text():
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
        headers.append("show_tool_in_trace")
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
            if exp == "POP":
                pos_total += 1
                if cls == "POP":
                    pos_match += 1
            elif exp == "EMP":
                neg_total += 1
                if cls == "EMP":
                    neg_match += 1

    print("")
    print(f"# === aggregate ({mode}) ===")
    print(f"# positives (POP expected): {pos_match}/{pos_total}")
    print(f"# negatives (EMP expected): {neg_match}/{neg_total}")
    print(f"# total match: {pos_match + neg_match}/{pos_total + neg_total}")


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("usage: analyze.py <out_dir> <prompts_file> <mode>", file=sys.stderr)
        sys.exit(2)
    main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
