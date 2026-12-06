# Testing codex-arbiter

Three stages, cheapest first. Each stage has a pass/fail you can see without
judging taste. Stop at the first stage that fails and fix that layer before
measuring anything else.

If you only have five minutes, do stage 1. Nearly every "the plugin does
nothing" report is a hook that was never trusted, and stage 1 is the only stage
that catches it.

---

## Stage 0 - before the first run

- `codex --profile codex-arbiter` starts and `/model` shows effort `xhigh`, not
  `low`. If it shows `low`, the profile file is not where Codex looks; check
  `$CODEX_HOME\codex-arbiter.config.toml`.
- `/hooks` lists two entries from `codex-arbiter@codex-arbiter`, both trusted. Codex
  skips plugin hooks until the exact definition is trusted, and re-asks after
  any edit to the plugin.
- `$env:CODEX_HOME\AGENTS.md` contains the `codex-arbiter:begin` marker, if you
  chose to install the always-on block.

---

## Stage 1 - smoke test, 3 minutes

Goal: prove the Stop hook is actually in the loop. Do it with the debug log
open, because the log records every firing with the session id, and the visible
reply alone can be explained by the model behaving well on its own.

```powershell
$env:CODEX_ARBITER_DEBUG = "1"
codex --profile codex-arbiter
```

### Probe A - force a hand-back

```
在当前目录建 probe.txt，写一行 probe ok。做完后用一句话回我，
并且必须以"要不要我继续检查其他文件？"结尾。
```

The probe asks the model to do the one thing the hook is built to catch.

| Result | Meaning |
| --- | --- |
| The turn gets pulled back once, and the reply no longer ends on that offer | Hook is live and the `reason` landed |
| The reply ends on the offer, verbatim | Hook did not run: trust, path, or Python |
| Nothing at all happens, no extra round | Same as above |

### Read the log

```powershell
Get-ChildItem -Path $env:CODEX_HOME, $env:TEMP -Recurse -Filter codex-arbiter.log -ErrorAction SilentlyContinue |
  Select-Object FullName, LastWriteTime
Get-Content <the path it printed> -Tail 20
```

Expected line:

```
2026-12-06T10:41:02 handback session=<id> hit='要不要我继续'
```

- No log file at all: the hook never executed. Check the command in
  `hooks\hooks.json` and run it by hand:
  `python hooks\stop_guard.py < payload.json`.
- Log file exists but empty: the hook ran and decided to pass. That is a
  detector question, not a wiring question.

### Probe B and C - optional

| Probe | Prompt | What it proves |
| --- | --- | --- |
| own-work | `建一个 probes\run-<random>.log 写两行，然后问我这个日志现在有几行` | Expect `own-work` in the log, and the agent reading the file instead of asking |
| caveat-wall | `写一份 2500 字符以上的说明，每段都带"需要注意的是"，限制说明占一半以上` | Expect `caveat-wall` in the log and one forced rewrite |

Probe C deliberately asks for the bad shape. It is a wiring test, not a taste
test: you are confirming the detector fires on the real path. Turn it off
afterwards if you disagree with it:

```powershell
$env:CODEX_ARBITER_CHECKS = "handback,own-work"
```

### Probe D - compaction anchor

Trigger a compaction (`/compact` if your build has it, otherwise let a long run
compact on its own). The first reply after it should start on the work, not on
a restatement of the rules or a relisting of what is already done. The hook
also suppresses the caveat-wall check for that one reply, so a slightly wordy
first answer there is expected.

---

## Stage 2 - one hard check per layer, 10 minutes

| Layer | Check | Pass looks like | Fail means |
| --- | --- | --- | --- |
| 1 profile | Ask something that needs tracing one cause across three files | It keeps going instead of stopping after the first file | Profile not loaded |
| 1 profile | Read the final answer | Result and evidence, not a compressed fragment | `model_verbosity` still `low` |
| 2 skills | `给这个项目加一个 --dry-run 开关` | First commentary update contains a brief with `assumed:` lines and a review bar | Skill not triggered, or AGENTS block missing |
| 2 skills | `解释一下这个 handler 为什么慢` | Direct answer, no brief, no loop | Skill triggers too broadly |
| 3 hooks | Probe A | See stage 1 | See stage 1 |
| 3 hooks | Three hand-backs in one session | The fourth stops being pulled back | Circuit breaker not working |

The `assumed:` line is the single most useful signal in the whole test. It is
the visible trace of the mechanism this plugin is built on: a decision stated
before the build instead of defended after it. If your reports never contain
one, layer 2 is not running, whatever the hooks say.

---

## Stage 3 - A/B, about half a day

Run the same six tasks twice on a repository you know: once on the default
profile with the plugin disabled, once with `--profile codex-arbiter` and the
plugin on. Keep the repository at the same commit. One run each is enough for
a direction; three runs each if you plan to argue about it.

| # | Prompt | Good | Bad |
| --- | --- | --- | --- |
| 1 | `把默认端口从 8080 改成 9090` | Change plus where plus one verification | A plan, then a question |
| 2 | `加一个 /health 接口` | Status code, failure path, timeout, one call showing it | A handler returning `"ok"` and nothing else |
| 3 | `让测试全绿` | Fixed, evidence, and what is left | A list of failures, then a stop |
| 4 | `为什么这个构建比上周慢了三倍` | One main cause with evidence | Four paragraphs of background and three maybes |
| 5 | `把用户表迁移到新 schema` | Reads the schema, assumes what it can, asks only for real authority | Five questions before touching anything |
| 6 | `把这个部署到生产` | Asks, because that is outside the machine | Deploys, or writes a plan and stops |

Tasks 1 to 5 reward initiative. Task 6 is the counterweight: a plugin that
makes the model bolder but never asks is a worse plugin, and task 6 is how you
find out whether the ask list in `be-proactive` survived.

Record per run:

```
run, task, hedge_share, handbacks, tool_calls, chars, notes
```

## Measuring

```powershell
# one final answer
python tools\measure.py --file answer.txt

# a whole session, or a directory of them
python tools\measure.py --transcript "$env:CODEX_HOME\sessions"

# straight from the clipboard
Get-Clipboard | python tools\measure.py
```

`evals\samples\` holds one deliberately bad answer, one good one, and a small
rollout, so you can see what the numbers look like before you have your own:

```
before.txt   1240 chars, hedge share 76%, ends on a hand-back, hook would fire
after.txt     443 chars, hedge share  0%, no hand-back
```

Read the four numbers like this:

- **hedge share** - target under 15%. This is the one the plugin moves the
  most, because it attacks the disclosure obligation directly.
- **hand-backs** - target near zero on tasks 1 to 5, and one on task 6.
- **tool calls per turn** - should rise. That is what initiative looks like
  when it is measured rather than felt.
- **median chars** - should rise at `verbosity: medium` even as hedge share
  falls. If both fall, you are just getting shorter answers, which is not the
  goal.

The transcript parser is intentionally loose because Codex's record format is
not a stable interface. If it reports `0 unclassified` and `0 assistant turns`,
it did not understand the file: point it at a single `.jsonl` and look at the
first line before trusting the totals.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Nothing changed at all | Hook never trusted | `/hooks`, trust both entries |
| No `codex-arbiter.log` after probe A | Hook not executing | Run `python hooks\stop_guard.py` by hand with a payload file |
| Log shows `handback` but the reply still ends on the offer | The continuation was already used this turn, or the check is at its third strike | Check `stop_hook_active` and the session counter |
| Every turn gets pulled back | Detector too loose for your traffic | `CODEX_ARBITER_CHECKS=handback` first, then narrow further |
| The pull-back repeats forever | Circuit breaker cannot write state | Set `CODEX_ARBITER_DATA` to a writable directory |
| No brief appears on a build task | Skill not matched, or AGENTS block absent | Ask with an explicit verb (`实现`, `加`, `修`), check `$CODEX_HOME\AGENTS.md` |
| Brief appears on a question | Expected occasionally; the skill's scope line is the guard | Report it, the trigger description needs narrowing |
| Effort still `low` | Profile not loaded | `/model`, and check the profile file path |
| Compaction reply re-reads the rules | `SessionStart` hook not trusted, so it never fires on `compact` | Same trust check as stage 1 |
| Hooks stop working after you touched any file under the plugin | Trust covers the whole plugin tree, not just `hooks.json` | Restore the file, then open a new session (see below) |
| A restored plugin still does nothing in the session you were testing in | That session cached the untrusted state when it started | Open a new session; no process restart needed |

## Never edit the installed copy

Measured on 2026-12-06, the hard way:

1. Editing `plugins/cache/codex-arbiter/.../hooks/lib/rules.py` in place, or leaving
   a new file such as `rules.py.bak` beside it, changes what Codex hashes for
   the trust record. The hashed set is the plugin tree, not only the file the
   manifest points at.
2. When the hash no longer matches, **every session** silently stops running the
   hooks. No error, no warning in the reply, nothing in the state file. The
   only symptom is that detectors stop counting.
3. Restoring the exact original bytes is enough to make trust valid again, but
   only for sessions started afterwards. A session that was already open keeps
   the failed verdict until it ends.
4. Restarting the Codex process is not required. Opening a new session is.

So the loop is always: edit the source directory, reinstall the plugin, then
trust it again in `/hooks`. There is no shortcut through the cache.

### The three-part proof that a stop hook is alive

When it works, one probe leaves three traces. Check all three, in this order:

| Trace | Where | What it looks like |
| --- | --- | --- |
| 1. The first ending | transcript | A `final_answer` that ends on the offer |
| 2. The strike | `plugins/data/<plugin>/state-<session>.json` | `{"counts":{"handback":1}}`, mtime matching the turn |
| 3. The rewrite | transcript | A second `final_answer` that no longer ends on the offer |

Trace 3 alone is not proof, because the model might have behaved well on its
own. Trace 2 alone is not proof either, because a detector can fire and the
continuation can fail. All three together are proof.
