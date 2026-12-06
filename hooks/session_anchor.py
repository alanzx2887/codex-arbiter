#!/usr/bin/env python
"""SessionStart hook for codex-arbiter.

Two jobs, both cheap:

- after a compaction, replace "re-read and re-announce the rules" with "read the
  summary and take the next open item". This is the mechanical half of the
  repeat-after-compaction behaviour; no prompt can reliably ask for it, because
  the model's contract at that moment says the opposite.
- at the start of a GPT-6.2 session, one line about writing the brief first.

Context is only injected for GPT-6.2 models, and only as a short developer
note. Anything longer competes with the base instructions it is meant to
resolve, and 6.2 is documented as sensitive to competing instructions.
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))

import rules  # noqa: E402

COMPACT_ANCHOR = (
    "A compaction just happened. Do not restate the rules, do not relist finished "
    "work, and do not re-announce the plan. Take the goal and the open items from "
    "the summary, then start the next open item with one tool call. Assumptions "
    "written down before the compaction still hold; the user has already seen them."
)

STARTUP_HINT = (
    "For build or fix work, put the brief, the assumptions and what counts as done "
    "in one commentary update before the first edit."
)


def is_gpt62(model):
    return "6.2" in (model or "").lower()


def choose_context(payload):
    source = payload.get("source") or ""
    model = payload.get("model") or ""
    session = payload.get("session_id") or "unknown"

    if source == "compact":
        rules.mark_compacted(session)
        return COMPACT_ANCHOR
    if source in ("startup", "resume", "clear"):
        return STARTUP_HINT if is_gpt62(model) else ""
    return ""


def read_payload():
    raw = sys.stdin.buffer.read()
    if not raw or not raw.strip():
        return {}
    try:
        data = json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def emit(obj):
    sys.stdout.buffer.write(json.dumps(obj, ensure_ascii=False).encode("utf-8"))
    sys.stdout.buffer.flush()


def main():
    try:
        payload = read_payload()
        context = choose_context(payload)
        if context:
            emit(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "SessionStart",
                        "additionalContext": context,
                    }
                }
            )
    except Exception:  # noqa: BLE001 - never block a session start
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
