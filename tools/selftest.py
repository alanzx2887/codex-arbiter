#!/usr/bin/env python
"""Local verification for codex-arbiter. Never touches $CODEX_HOME.

Checks the two manifests, every SKILL.md frontmatter, that each hook command
points at a real file, and then runs the detector suite.

    python tools\\selftest.py
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

try:  # keep CJK paths readable when a Windows console defaults to cp936
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

failures = []


def check(name, ok, detail=""):
    flag = "PASS" if ok else "FAIL"
    line = "%s  %s" % (flag, name)
    if detail and not ok:
        line += "\n        %s" % detail
    print(line)
    if not ok:
        failures.append(name)


def load_json(rel):
    path = os.path.join(ROOT, rel)
    if not os.path.isfile(path):
        return None, "missing %s" % rel
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle), ""
    except ValueError as exc:
        return None, "%s is not valid JSON: %s" % (rel, exc)


def check_manifest():
    data, err = load_json(os.path.join(".codex-plugin", "plugin.json"))
    check("manifest/parses", data is not None, err)
    if not data:
        return
    name = data.get("name")
    check("manifest/name", name == "codex-arbiter", "name is %r" % (name,))
    check("manifest/version", bool(re.match(r"^\d+\.\d+\.\d+$", str(data.get("version")))))
    skills = data.get("skills")
    check("manifest/skills-path", skills == "./skills/", "skills is %r" % (skills,))
    if skills:
        target = os.path.join(ROOT, skills.replace("./", "").rstrip("/"))
        check("manifest/skills-directory-exists", os.path.isdir(target), target)
    if "hooks" in data:
        path = os.path.join(ROOT, data["hooks"].replace("./", ""))
        check("manifest/hooks-file-exists", os.path.isfile(path), path)


def referenced_scripts(command):
    found = []
    for match in re.finditer(r"\$PLUGIN_ROOT[/\\]([^\s\"']+)", command):
        found.append(match.group(1))
    for match in re.finditer(r"%PLUGIN_ROOT%[\\/]([^\s\"']+)", command):
        found.append(match.group(1))
    return [item.replace("\\", os.sep).replace("/", os.sep) for item in found]


def check_hooks():
    data, err = load_json(os.path.join("hooks", "hooks.json"))
    check("hooks/parses", data is not None, err)
    if not data:
        return
    check("hooks/stop-wired", "Stop" in data, "events: %s" % list(data))
    check("hooks/sessionstart-wired", "SessionStart" in data, "events: %s" % list(data))

    commands = []
    for event, groups in data.items():
        for group in groups:
            for handler in group.get("hooks", []):
                for key in ("command", "commandWindows", "command_windows"):
                    if handler.get(key):
                        commands.append((event, key, handler[key]))

    check("hooks/has-commands", len(commands) > 0, "no command handlers")
    for event, key, command in commands:
        scripts = referenced_scripts(command)
        if not scripts:
            check("hooks/%s/%s/uses-PLUGIN_ROOT" % (event, key), False, command)
            continue
        for script in scripts:
            path = os.path.join(ROOT, script)
            check(
                "hooks/%s/%s/script-exists" % (event, key),
                os.path.isfile(path),
                "command points at missing %s" % script,
            )

    stop = data.get("Stop") or []
    if stop:
        handler = stop[0].get("hooks", [{}])[0]
        check("hooks/stop-has-timeout", "timeout" in handler, "no timeout on the Stop hook")


def check_skills():
    skills_dir = os.path.join(ROOT, "skills")
    names = sorted(
        entry
        for entry in os.listdir(skills_dir)
        if os.path.isdir(os.path.join(skills_dir, entry))
    )
    check("skills/three-present", len(names) == 3, "found %s" % (names,))
    for name in names:
        path = os.path.join(skills_dir, name, "SKILL.md")
        if not os.path.isfile(path):
            check("skills/%s/SKILL.md" % name, False, "missing")
            continue
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
        ok_front = text.startswith("---\n")
        body = ""
        if ok_front:
            end = text.find("\n---\n", 3)
            body = text[3:end] if end > 0 else ""
        check("skills/%s/frontmatter" % name, ok_front and bool(body), "no --- block")
        declared = ""
        description = ""
        for line in body.splitlines():
            if line.startswith("name:"):
                declared = line.split(":", 1)[1].strip()
            elif line.startswith("description:"):
                description = line.split(":", 1)[1].strip()
        check("skills/%s/name-matches-dir" % name, declared == name, "name is %r" % declared)
        check("skills/%s/has-description" % name, len(description) > 40, "short description")
        check("skills/%s/not-empty" % name, len(text) > 800, "%d bytes" % len(text))


def check_agents_snippet():
    path = os.path.join(ROOT, "agents-md", "AGENTS.snippet.md")
    if not os.path.isfile(path):
        check("agents/snippet-exists", False, "missing")
        return
    with open(path, "r", encoding="utf-8") as handle:
        text = handle.read()
    check("agents/has-markers", "codex-arbiter:begin" in text and "codex-arbiter:end" in text)
    size = len(text.encode("utf-8"))
    check("agents/stays-small", size < 2500, "%d bytes, keep it under 2500" % size)


def run_evals():
    path = os.path.join(ROOT, "evals", "run_evals.py")
    if not os.path.isfile(path):
        check("evals/present", False, path)
        return
    spec = importlib.util.spec_from_file_location("codex_arbiter_evals", path)
    module = importlib.util.module_from_spec(spec)
    buffer = io.StringIO()
    code = 1
    try:
        with contextlib.redirect_stdout(buffer):
            spec.loader.exec_module(module)
            code = module.main()
    except SystemExit as exc:
        code = int(exc.code or 0)
    except Exception as exc:  # noqa: BLE001
        check("evals/ran", False, repr(exc))
        return
    check("evals/all-detectors", code == 0, buffer.getvalue()[-1200:])
    if code == 0:
        tail = [line for line in buffer.getvalue().splitlines() if line.strip()]
        print("      " + tail[-1] if tail else "")


def main():
    if sys.version_info < (3, 8):
        print("python 3.8 or newer is required, found %s" % sys.version.split()[0])
        return 1
    print("codex-arbiter selftest in %s" % ROOT)
    print("")
    check_manifest()
    check_hooks()
    check_skills()
    check_agents_snippet()
    run_evals()
    print("")
    if failures:
        print("%d failed" % len(failures))
        for name in failures:
            print("  %s" % name)
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
