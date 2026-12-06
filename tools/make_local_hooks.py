#!/usr/bin/env python
"""Write hooks/hooks.local.json with absolute script paths.

The shipped hooks.json relies on the shell expanding `$PLUGIN_ROOT` or
`%PLUGIN_ROOT%`. Codex normally runs hook commands through a shell, so that
works. If it does not on your machine, generate this variant and point the
manifest at it:

    "hooks": "./hooks/hooks.local.json"

    python tools\\make_local_hooks.py
"""

from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, "hooks", "hooks.json")
TARGET = os.path.join(ROOT, "hooks", "hooks.local.json")

try:  # keep CJK paths readable when a Windows console defaults to cp936
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass


def rewrite(value):
    if isinstance(value, str):
        return value.replace("$PLUGIN_ROOT", ROOT).replace("%PLUGIN_ROOT%", ROOT)
    if isinstance(value, list):
        return [rewrite(item) for item in value]
    if isinstance(value, dict):
        return {key: rewrite(item) for key, item in value.items()}
    return value


def main():
    with open(SOURCE, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    local = rewrite(data)

    # A relative plugin root is not a path, so drop the placeholder-free form
    # for the platform that will actually run it.
    for groups in local.values():
        for group in groups:
            for handler in group.get("hooks", []):
                if os.name == "nt" and handler.get("commandWindows"):
                    handler["command"] = handler["commandWindows"]
                else:
                    handler.pop("commandWindows", None)
                    handler.pop("command_windows", None)

    with open(TARGET, "w", encoding="utf-8") as handle:
        json.dump(local, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    print("wrote %s" % TARGET)
    return 0


if __name__ == "__main__":
    sys.exit(main())
