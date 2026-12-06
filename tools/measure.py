#!/usr/bin/env python
"""Measure the four codex-arbiter effects on real output.

    python tools\\measure.py --file answer.txt
    python tools\\measure.py --transcript "$env:CODEX_HOME\\sessions"
    Get-Content answer.txt -Raw | python tools\\measure.py

Text mode reports one final answer: length, hedge share, hand-back, caveat
markers.

Transcript mode reports a session directory or one .jsonl file: assistant
turns, tool calls per turn, share of turns ending on a hand-back, and the
median hedge share. The parser is deliberately loose, because Codex's record
format is not a stable interface; rows it cannot classify are counted as
"unknown" instead of being dropped silently.
"""

from __future__ import annotations

import json
import os
import re
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "hooks", "lib"))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

import rules  # noqa: E402

CAVEAT = getattr(rules, "_CAVEAT")


# ---------------------------------------------------------------------------
# text mode
# ---------------------------------------------------------------------------


def measure_text(text):
    chars = len(text)
    caveat_chars, caveat_paras, paras = rules.caveat_paragraph_stats(text)
    share = (caveat_chars / float(chars)) if chars else 0.0
    handback = rules.find_handback(text)
    wall = rules.find_caveat_wall(text)
    return {
        "chars": chars,
        "paragraphs": paras,
        "caveat_paragraphs": caveat_paras,
        "caveat_share": round(share, 3),
        "caveat_markers": len(CAVEAT.findall(text)),
        "handback": handback,
        "would_block": bool(handback or wall),
        "wall_note": wall,
    }


def print_text(result, label):
    print("text: %s" % label)
    print("  chars                  %d" % result["chars"])
    print("  paragraphs             %d (%d of them hedged)" % (result["paragraphs"], result["caveat_paragraphs"]))
    print("  hedge share            %d%%" % round(result["caveat_share"] * 100))
    print("  caveat markers         %d" % result["caveat_markers"])
    print("  ends on a hand-back    %s" % (result["handback"] or "no"))
    print("  Stop hook would fire   %s" % ("yes" if result["would_block"] else "no"))
    if result["wall_note"]:
        print("  caveat wall            %s" % result["wall_note"])
    if result["chars"] < 800:
        print("  note: under 800 chars, the hedge share is noise")


# ---------------------------------------------------------------------------
# transcript mode
# ---------------------------------------------------------------------------


def iter_jsonl(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                if isinstance(record, dict):
                    yield record
    except OSError:
        return


def iter_records(path):
    if os.path.isdir(path):
        for base, _dirs, files in os.walk(path):
            for name in sorted(files):
                if name.endswith(".jsonl"):
                    for record in iter_jsonl(os.path.join(base, name)):
                        yield record
    elif os.path.isfile(path):
        for record in iter_jsonl(path):
            yield record


def role_of(record):
    for holder in (record, record.get("message"), record.get("payload")):
        if isinstance(holder, dict) and isinstance(holder.get("role"), str):
            return holder["role"].lower()
    return None


def looks_like_tool(record):
    kinds = []
    for holder in (record, record.get("payload"), record.get("message")):
        if isinstance(holder, dict) and isinstance(holder.get("type"), str):
            kinds.append(holder["type"].lower())
    for kind in kinds:
        for marker in ("function_call", "tool_call", "tool_use", "local_shell_call", "custom_tool", "mcp_tool"):
            if marker in kind:
                return True
    return role_of(record) == "tool"


def text_of(record):
    chunks = []
    for holder in (record.get("payload"), record.get("message"), record):
        if isinstance(holder, (dict, list)):
            rules.strings(holder, chunks)
    return "\n".join(chunk for chunk in chunks if chunk and chunk.strip())


def measure_transcript(path):
    turns = []
    tool_calls = 0
    total = 0
    unknown = 0
    for record in iter_records(path):
        total += 1
        if looks_like_tool(record):
            tool_calls += 1
            continue
        role = role_of(record)
        if role == "assistant":
            body = text_of(record)
            if body.strip():
                turns.append(body)
        elif role is None:
            unknown += 1

    handbacks = [t for t in turns if rules.find_handback(t)]
    shares = []
    for body in turns:
        if len(body) < 200:
            continue
        chars = len(body)
        caveat_chars, _, _ = rules.caveat_paragraph_stats(body)
        shares.append(caveat_chars / float(chars))

    return {
        "records": total,
        "unknown": unknown,
        "assistant_turns": len(turns),
        "tool_calls": tool_calls,
        "handbacks": len(handbacks),
        "handback_rate": (len(handbacks) / float(len(turns))) if turns else 0.0,
        "median_chars": int(statistics.median([len(t) for t in turns])) if turns else 0,
        "median_hedge": statistics.median(shares) if shares else 0.0,
        "turns": turns,
    }


def print_transcript(result, label):
    print("transcript: %s" % label)
    print("  records                %d (%d unclassified)" % (result["records"], result["unknown"]))
    print("  assistant turns        %d" % result["assistant_turns"])
    print("  tool calls             %d (%.1f per turn)" % (
        result["tool_calls"],
        (result["tool_calls"] / float(result["assistant_turns"])) if result["assistant_turns"] else 0.0,
    ))
    print("  turns ending on offer  %d (%d%%)" % (
        result["handbacks"],
        round(result["handback_rate"] * 100),
    ))
    print("  median answer chars    %d" % result["median_chars"])
    print("  median hedge share     %d%%" % round(result["median_hedge"] * 100))
    if not result["assistant_turns"]:
        print("  note: no assistant turns found; check that the path holds .jsonl records")


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    flags = [a for a in argv[1:] if a.startswith("--")]

    if "--help" in flags or "-h" in flags:
        print(__doc__)
        return 0

    if "--transcript" in flags:
        index = argv.index("--transcript")
        if index + 1 >= len(argv):
            print("--transcript needs a path")
            return 2
        path = argv[index + 1]
        if not os.path.exists(path):
            print("no such path: %s" % path)
            return 2
        print_transcript(measure_transcript(path), path)
        return 0

    if "--file" in flags:
        index = argv.index("--file")
        if index + 1 >= len(argv):
            print("--file needs a path")
            return 2
        path = argv[index + 1]
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        print_text(measure_text(text), path)
        return 0

    if args:
        path = args[0]
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        print_text(measure_text(text), path)
        return 0

    text = sys.stdin.buffer.read().decode("utf-8", "replace")
    if not text.strip():
        print(__doc__)
        return 0
    print_text(measure_text(text), "stdin")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
