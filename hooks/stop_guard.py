#!/usr/bin/env python
"""Stop hook for codex-arbiter.

Runs when Codex is about to end a turn. It can send the model back exactly once
per turn (Codex sets stop_hook_active on the continuation), and it turns itself
off for a session after a check has fired three times, so a detector that
disagrees with the user costs three turns and then goes quiet.

Contract: print one JSON object for a continuation, print nothing to allow the
turn to end, and never exit non-zero. A hook that crashes must not be able to
hold a session open.

Environment:
  CODEX_ARBITER_CHECKS   comma list of handback, own-work, caveat-wall (default all)
  CODEX_ARBITER_DEBUG=1  append a decision log under the plugin data directory
"""

from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))

import rules  # noqa: E402  (path is set up just above)

ALL_CHECKS = ("handback", "own-work", "caveat-wall")
DEFAULT_CHECKS = ",".join(ALL_CHECKS)

REASONS = {
    "handback": (
        "That turn ended by offering to continue work that is inside the task. "
        "Take the next step now: it is reversible and already authorised. "
        "If something genuinely needs the user, finish everything that does not "
        "depend on it first, then name that one item together with the default "
        "you would pick."
    ),
    "own-work": (
        "That closing question is about a file, path or id you produced this "
        "session. It is on disk, so inspect it, decide, and carry on. Do not ask "
        "the user for something you can read yourself."
    ),
    "caveat-wall": (
        "Now that the work is finished, rewrite the final message once. Lead with "
        "the result and the evidence for it, keep what is still open as one short "
        "list, and drop the restated limits. Do not redo the work, re-run checks, "
        "or add anything new."
    ),
}


def enabled_checks():
    raw = os.environ.get("CODEX_ARBITER_CHECKS", os.environ.get("ASTRATUNE_CHECKS"))
    if raw is None or not raw.strip():
        raw = DEFAULT_CHECKS
    raw = raw.strip().lower()
    if raw == "all":
        return set(ALL_CHECKS)
    if raw == "none":
        return set()
    return {part.strip() for part in raw.split(",") if part.strip()}


def debug(message):
    if os.environ.get("CODEX_ARBITER_DEBUG", os.environ.get("ASTRATUNE_DEBUG")) not in ("1", "true", "yes"):
        return
    try:
        os.makedirs(rules.data_dir(), exist_ok=True)
        path = os.path.join(rules.data_dir(), "codex-arbiter.log")
        with open(path, "a", encoding="utf-8") as handle:
            handle.write("%s %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S"), message))
    except OSError:
        pass


def decide(payload, enabled=None):
    """Return a continuation dict, or None to let the turn end.

    Pure with respect to the payload; the only side effects are the per-session
    strike counters.
    """
    if enabled is None:
        enabled = enabled_checks()
    if not enabled:
        return None
    if payload.get("stop_hook_active"):
        return None
    if payload.get("permission_mode") == "plan":
        return None

    text = payload.get("last_assistant_message")
    if not isinstance(text, str) or not text.strip():
        return None

    session = payload.get("session_id") or "unknown"

    if "handback" in enabled and not rules.tripped(session, "handback"):
        hit = rules.find_handback(text)
        if hit:
            rules.strike(session, "handback")
            debug("handback session=%s hit=%r" % (session, hit))
            return {"decision": "block", "reason": REASONS["handback"]}

    if "own-work" in enabled and not rules.tripped(session, "own-work"):
        haystack = rules.user_haystack(payload.get("transcript_path"))
        token = rules.find_own_work_question(text, haystack)
        if token:
            rules.strike(session, "own-work")
            debug("own-work session=%s token=%r" % (session, token))
            return {"decision": "block", "reason": REASONS["own-work"]}

    if "caveat-wall" in enabled and not rules.tripped(session, "caveat-wall"):
        # The first final answer after a compaction is still rebuilding context;
        # judging its shape there produces noise, not signal.
        if rules.take_compact_flag(session):
            debug("caveat-wall skipped after compaction session=%s" % session)
        else:
            note = rules.find_caveat_wall(text)
            if note:
                rules.strike(session, "caveat-wall")
                debug("caveat-wall session=%s %s" % (session, note))
                return {"decision": "block", "reason": REASONS["caveat-wall"]}

    return None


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
        result = decide(payload)
        if result:
            emit(result)
    except Exception as exc:  # noqa: BLE001 - a hook must never block on its own bug
        debug("error %r" % (exc,))
    return 0


if __name__ == "__main__":
    sys.exit(main())
