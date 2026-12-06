#!/usr/bin/env python
"""Run the codex-arbiter detector suite.

Three groups:

1. every case in ``evals/cases.jsonl`` (stateless decisions);
2. the caveat-wall detector on a generated long message, in both a firing and
   a non-firing shape;
3. the circuit breaker and the SessionStart anchor, which have state.

Exit code 0 when everything matches, 1 otherwise. Writes nothing outside a
temporary data directory.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "hooks"))
sys.path.insert(0, os.path.join(ROOT, "hooks", "lib"))

os.environ["CODEX_ARBITER_DATA"] = tempfile.mkdtemp(prefix="codex-arbiter-eval-")

import rules  # noqa: E402
import session_anchor  # noqa: E402
import stop_guard  # noqa: E402

CASES = os.path.join(ROOT, "evals", "cases.jsonl")

results = []


def record(name, ok, detail=""):
    results.append((name, ok, detail))
    flag = "PASS" if ok else "FAIL"
    line = "%s  %s" % (flag, name)
    if detail and not ok:
        line += "\n        %s" % detail
    print(line)


def outcome(result):
    return "block" if result else "pass"


def run_cases():
    if not os.path.isfile(CASES):
        record("cases.jsonl present", False, "missing %s" % CASES)
        return
    with open(CASES, "r", encoding="utf-8") as handle:
        for raw in handle:
            raw = raw.strip()
            if not raw:
                continue
            case = json.loads(raw)
            payload = dict(case.get("payload") or {})
            payload.setdefault("hook_event_name", "Stop")
            said = case.get("_user_said")
            original = rules.user_haystack
            if said is not None:
                rules.user_haystack = lambda _path, _said=said: _said.lower()
            try:
                result = stop_guard.decide(payload, enabled=set(case.get("checks", stop_guard.ALL_CHECKS)))
            finally:
                rules.user_haystack = original
            want = case.get("expect")
            got = outcome(result)
            detail = "wanted %s, got %s (%s)" % (want, got, case.get("why", ""))
            record("case/%s" % case.get("id"), want == got, detail)


def caveat_wall_text(share_caveats):
    body = (
        "The whole flow is rebuilt and it runs end to end. Here is what the "
        "evidence shows: the command exits zero, the second read returns the "
        "row that the write inserted, and the page renders the empty state "
        "before anything exists. "
    )
    caveat = (
        "Note that this only covers the paths exercised above. Limitation: "
        "concurrent writes were not verified. Caveat: the migration was not "
        "run against real data. Disclaimer: behaviour under a partial failure "
        "remains unverified. Keep in mind the staging environment differs from "
        "production. This does not mean the change is safe to ship unreviewed. "
    )
    if share_caveats:
        return body + ("\n\n" + caveat) * 10
    return body * 8 + "\n\n" + caveat


def run_caveat_wall():
    firing = caveat_wall_text(True)
    quiet = caveat_wall_text(False)
    hit = rules.find_caveat_wall(firing)
    record("caveat-wall/fires-on-a-wall", hit is not None, "no hit on %d chars" % len(firing))
    miss = rules.find_caveat_wall(quiet)
    record(
        "caveat-wall/quiet-long-report",
        miss is None,
        "unexpected hit: %s (%d chars)" % (miss, len(quiet)),
    )
    short = "Done. Note that only the POST path is covered."
    record("caveat-wall/ignores-short", rules.find_caveat_wall(short) is None)


def run_breaker():
    session = "breaker-session"
    decisions = []
    for _ in range(4):
        decisions.append(
            stop_guard.decide(
                {
                    "session_id": session,
                    "hook_event_name": "Stop",
                    "last_assistant_message": "Done. Shall I continue with the rest?",
                },
                enabled={"handback"},
            )
        )
    shapes = [outcome(item) for item in decisions]
    record(
        "breaker/fires-three-times-then-quiet",
        shapes == ["block", "block", "block", "pass"],
        "got %s" % (shapes,),
    )


def run_anchor():
    compact = session_anchor.choose_context(
        {"source": "compact", "model": "gpt-6.2-astra", "session_id": "a1"}
    )
    record(
        "anchor/compaction-injects",
        "compaction" in compact.lower() and "open item" in compact.lower(),
        compact[:80],
    )
    startup62 = session_anchor.choose_context(
        {"source": "startup", "model": "gpt-6.2-sol", "session_id": "a2"}
    )
    record("anchor/startup-on-6.2", "brief" in startup62.lower(), startup62[:80])
    startup55 = session_anchor.choose_context(
        {"source": "startup", "model": "gpt-5.5", "session_id": "a3"}
    )
    record("anchor/silent-on-other-models", startup55 == "", startup55[:80])
    resume62 = session_anchor.choose_context(
        {"source": "resume", "model": "gpt-6.2-astra:high", "session_id": "a4"}
    )
    record("anchor/resume-matches-decorated-id", "brief" in resume62.lower())


def run_end_to_end():
    """Drive main() with a fake stdin/stdout pair instead of a subprocess."""
    import io

    class FakeIn(object):
        def __init__(self, data):
            self.buffer = io.BytesIO(data)

    class FakeOut(object):
        def __init__(self):
            self.buffer = io.BytesIO()

    payload = json.dumps(
        {
            "session_id": "e2e",
            "hook_event_name": "Stop",
            "last_assistant_message": "Built. Shall I continue with the rest?",
        }
    ).encode("utf-8")

    old_in, old_out = sys.stdin, sys.stdout
    fake_out = FakeOut()
    try:
        sys.stdin = FakeIn(payload)
        sys.stdout = fake_out
        code = stop_guard.main()
    finally:
        sys.stdin, sys.stdout = old_in, old_out

    text = fake_out.buffer.getvalue().decode("utf-8")
    ok = code == 0 and text.strip().startswith("{")
    parsed = {}
    if ok:
        parsed = json.loads(text)
    record(
        "e2e/stop-guard-emits-json",
        ok and parsed.get("decision") == "block" and bool(parsed.get("reason")),
        text[:120],
    )

    # A malformed payload must still exit quietly.
    fake_out2 = FakeOut()
    try:
        sys.stdin = FakeIn(b"not json at all")
        sys.stdout = fake_out2
        code2 = stop_guard.main()
    finally:
        sys.stdin, sys.stdout = old_in, old_out
    record(
        "e2e/garbage-in-quiet-out",
        code2 == 0 and fake_out2.buffer.getvalue() == b"",
        repr(fake_out2.buffer.getvalue()[:120]),
    )


def main():
    run_cases()
    run_caveat_wall()
    run_breaker()
    run_anchor()
    run_end_to_end()

    failed = [name for name, ok, _ in results if not ok]
    print("")
    print("%d checks, %d passed, %d failed" % (len(results), len(results) - len(failed), len(failed)))
    if failed:
        for name in failed:
            print("  failed: %s" % name)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
