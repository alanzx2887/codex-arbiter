# Codex Arbiter

**Codex Arbiter** 帮助 Astra 在 Codex 中主动完成已授权的工作，自己核对结果，并减少汇报里重复的保留意见。插件的安装标识为 `codex-arbiter@codex-arbiter`。它想解决的事很具体：Codex 有时做到一半就问你要不要继续，有时明明可以自己查文件，却把问题丢给你。这个插件给 Codex 几条做事习惯，还会在它准备结束回复时检查一次。命中规则，Codex 就在同一轮里接着做。

## 从 GitHub 安装

准备好 Git、支持 `codex plugin` 命令的 Codex CLI，以及可在终端运行的 Python 3（Windows 用 `python`，macOS 和 Linux 用 `python3`）。在任意工作目录执行下面两条命令。第一条让 Codex 从公开仓库的 `main` 分支获取插件目录，第二条安装 Codex Arbiter。

```sh
codex plugin marketplace add https://github.com/alanzx2887/codex-arbiter.git --ref main
codex plugin add codex-arbiter@codex-arbiter
```

看到 `Added plugin` 后，继续批准下面两个 hook。整个安装过程无需手动克隆仓库或登录 GitHub。

### 首次批准 SessionStart 和 Stop

1. 在终端运行 `codex`。看到 **Hooks need review** 时选 **Review hooks**。如果已进入聊天，输入 `/hooks` 回车，也能打开同一列表。
2. 用方向键选 **SessionStart**，按回车进入详情。核对来源是 `Plugin - codex-arbiter@codex-arbiter`，命令运行 [session_anchor.py](hooks/session_anchor.py)。它在会话开始或恢复时提供提示。核对后在**详情页**按 `t`，看到 **Trusted**，按 `Esc` 返回列表。
3. 选 **Stop**，按回车。核对相同的插件来源，命令运行 [stop_guard.py](hooks/stop_guard.py)。它在本轮结束前检查答复。也在**详情页**按 `t`，确认显示 **Trusted**。
4. 回到列表，确认两项各有一个已启用的 hook（本版 CLI 的 **Active** 列）。使用下节所列的 Windows CLI 时，再完成一次复核。之后新开一个 Codex 聊天，让 `SessionStart` 在会话启动时生效。

桌面版也可以从聊天输入框附近的 **Review hooks** 或 **Settings → Hooks** 进入，按上面的来源和脚本名逐项审阅。以后若 Codex 提示插件内容有变，再审阅并批准当前版本。[Codex 官方 hook 指南](https://learn.chatgpt.com/docs/hooks#review-and-trust-hooks)

**Windows CLI 0.174.0-alpha.17 的复核。** 这版 CLI 有时在详情页显示 `Trusted`，却只保存了命令哈希。新进程还会检查插件内容哈希，因而仍可能跳过两个 hook。使用这个版本时，完成上面四步后，再运行下方的 PowerShell 复核。它会显示两个脚本的来源、命令和 Codex 计算的完整哈希，只在需要补充批准时询问你。最后一行显示 `SessionStart and Stop are trusted in a fresh Codex process.` 即为成功。

<details>
<summary>展开 PowerShell 复核命令（在终端中整段粘贴）</summary>

这段命令通过 Codex 自带的 app-server 查看和保存信任状态。若提示输入 `TRUST`，先核对显示的两条命令分别运行上面的 `session_anchor.py` 和 `stop_guard.py`，再输入确认。已经受信任时只做检查。

```powershell
$review = @'
import json, re, shutil, subprocess
from pathlib import Path

plugin = "codex-arbiter@codex-arbiter"
events = {"session_start": "session_anchor.py", "stop": "stop_guard.py"}
keys = {f"{plugin}:hooks/codex.json:{event}:0:0": script for event, script in events.items()}

def rpc(process, method, params, seq):
    process.stdin.write(json.dumps({"id": seq, "method": method, "params": params}) + "\n")
    process.stdin.flush()
    for line in process.stdout:
        message = json.loads(line)
        if message.get("id") == seq and "method" not in message:
            if "error" in message:
                raise SystemExit(str(message["error"]))
            return message["result"]
    raise SystemExit("Codex closed before replying")

def review(verify_only):
    with subprocess.Popen([shutil.which("codex") or "codex", "app-server", "--stdio"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True, encoding="utf-8") as process:
        rpc(process, "initialize", {"clientInfo": {"name": "arbiter_review", "version": "1"},
                                    "capabilities": {"experimentalApi": True}}, 1)
        process.stdin.write('{"method":"initialized"}\n')
        rows = rpc(process, "hooks/list", {"cwds": [str(Path.cwd())]}, 2)["data"]
        hooks = [h for row in rows for h in row["hooks"] if h["key"] in keys]
        if len(hooks) != 2 or {h["key"] for h in hooks} != set(keys):
            raise SystemExit("Expected exactly the two Codex Arbiter hooks")
        edits = []
        for h in hooks:
            key, digest = h["key"], h["currentHash"]
            if (h["pluginId"] != plugin or h["source"] != "plugin" or not h["enabled"]
                or h["handlerType"] != "command" or keys[key] not in h["command"]
                or not re.fullmatch(r"sha256:[0-9a-f]{64}/sha256:[0-9a-f]{64}", digest)):
                raise SystemExit("Unexpected hook source, command, or hash")
            print(h["eventName"], h["trustStatus"], h["sourcePath"], h["command"], digest, sep="\n  ")
            if h["trustStatus"] != "trusted":
                edits.append({"keyPath": f'hooks.state."{key}".trusted_hash',
                              "value": digest, "mergeStrategy": "upsert"})
        if edits:
            if verify_only:
                raise SystemExit("Trust did not persist")
            if input("Trust the reviewed hooks above? Type TRUST to confirm: ").strip() != "TRUST":
                raise SystemExit("Cancelled")
            rpc(process, "config/batchWrite", {"edits": edits, "reloadUserConfig": True}, 3)
        process.stdin.close()

review(False)
review(True)
print("SessionStart and Stop are trusted in a fresh Codex process.")
'@
$reviewFile = New-TemporaryFile
try {
    [IO.File]::WriteAllText($reviewFile.FullName, $review)
    python -B $reviewFile.FullName
} finally {
    Remove-Item -LiteralPath $reviewFile.FullName
}
```

</details>

## 平时怎么用

**已经装好并批准过两个 hook 的话，打开普通 Codex 桌面聊天，照常提任务就行。** 比如让它修复一个问题并验证结果。你不需要在每条消息里点名插件，也不需要安装额外的文件工具。Codex 仍然使用当前会话原本拥有的工具和权限。

更名前的版本已用普通桌面会话实测：Codex 用 PowerShell 新建了一个自己命名的三行日志，写完就用完整路径问用户行数。插件把回复打回；同一会话随后用 `Get-Content` 读取文件，回答“3 行”。该会话的 `counts["own-work"]` 记为 `1`。

## 它是怎么工作的

**第一部分是写给 Codex 看的说明。** `finish-the-job` 提醒它先弄清楚怎样算做完，再动手并验证；`be-proactive` 提醒它把任务范围内能做的事做掉；`report-plainly` 提醒它汇报时先说结果，再说明证据和还卡在哪里。这些说明放在 [skills 目录](skills/)。

**第二部分是 Codex 在特定时机调用的两个 Python 脚本。** 这种回调叫作 *hook*。开启或恢复 GPT-6.2 会话时，`SessionStart` 会提醒 Codex 在动手前简短说明目标、假设和验收方式；上下文被压缩后，它会提醒 Codex 从摘要里的未完成事项接着做。[会话开始脚本](hooks/session_anchor.py)

当 Codex 准备结束一轮时，`Stop` 检查最后一条回复。命中时，脚本会告诉 Codex 为什么要继续；真正读文件、运行命令或改写答复的仍然是 Codex。当前有三项检查。[结束检查脚本](hooks/stop_guard.py) · [具体匹配规则](hooks/lib/rules.py)

| 检查 | 什么情况下会打回 | 希望 Codex 接下来怎么做 |
| --- | --- | --- |
| `handback` | 结尾出现“需要我继续……”一类措辞，把已经交代的工作又交还给用户 | 继续完成已获授权的下一步；遇到真正的阻碍再说明 |
| `own-work` | 结尾对文件、路径或编号提出事实性问题，而该标识没有出现在规则能识别的用户文字里 | 自己检查手头的结果，用查到的事实作答 |
| `caveat-wall` | 长回复里反复出现限制、保留意见等措辞，相关段落占比过高 | 把结果说在前面，保留真正影响判断的限制 |

**从 0.1.1 起，汇报可以引用上一轮的问题。** 例如，写明上一轮曾询问日志行数，引用当时的问句，再给出已核实的结果，可以正常结束。单独把当前问题放在引号里，或引用之后又要求用户替自己数行，仍会触发检查。规则依据文字和转述上下文判断。

每轮最多打回一次。每项检查在同一会话累计命中三次后，该项会在这个会话里停止打回；其他检查分别计数。计划模式会跳过这三项检查。

## 更新与旧版迁移

**通过上述 GitHub 命令安装的用户**可以先刷新 `main` 的 marketplace 快照，再从更新后的目录安装插件：

```sh
codex plugin marketplace upgrade codex-arbiter
codex plugin add codex-arbiter@codex-arbiter
```

**本地源码开发者**可以在克隆目录中用 PowerShell 运行 `codex plugin marketplace add (Get-Location).Path`，将本地目录登记为 marketplace。源码更新后，用官方安装器卸载再重装。卸载会清除该插件的本地状态和 hook 信任记录，重装后按上文重新批准两项。请在源码目录做修改，让安装器管理缓存。

```sh
codex plugin remove codex-arbiter@codex-arbiter
codex plugin add codex-arbiter@codex-arbiter
```

**从旧名称迁移**时，先运行 `codex plugin remove astra-tune@astra-tune`，再按上面的 GitHub 步骤安装并批准 Codex Arbiter。若手动加入过 AGENTS.md 片段，也应替换旧片段。

## 怎么验证、怎么看结果

1. 新开普通桌面聊天，让 Codex 用原生文件工具创建一个**由它自己命名**的三行日志。要求它写完先不读，首次回复只给完整路径并询问行数；若被打回，再自己读取并报出行数。你只给目录，让它选一个没用过的文件名。
2. 看同一轮的顺序：先写文件并提问，收到打回提示，随后读文件、回答行数。这个顺序能区分“插件打回”与“Codex 一开始就主动数了行”。
3. 本机可在 `%USERPROFILE%\.codex\plugins\data\codex-arbiter-codex-arbiter\state-<会话ID>.json` 查看该会话的 `counts`。没有新增计数时，仅凭 state 无法区分“hook 没运行”和“运行后放行”。开发者实时监听 Codex app-server 的 `hook/started` 和 `hook/completed` 时，前者表示开始调度，后者的 `blocked`、`completed` 或 `failed` 才是处理结果。

要只测规则本身，可以在源码根目录运行 `python -B tools\selftest.py`。安装、批准和桌面会话里是否实际打回，需要用上面的真实会话验证。更多测试用例见 [复测指南](evals/probes.md)。

### 按需调整

这些环境变量在**启动 Codex 的进程**里生效。比如从 PowerShell 启动 Codex 时，可以先执行 `$env:CODEX_ARBITER_CHECKS = "handback,own-work"` 再运行 `codex`，这次启动就只做这两项检查。设为 `none` 可暂停全部 Stop 检查；清除该变量后重新启动会恢复默认的三项。设置 `CODEX_ARBITER_DEBUG=1` 可在插件数据目录的 `codex-arbiter.log` 查看命中或异常记录。

旧版的 `ASTRATUNE_CHECKS`、`ASTRATUNE_DEBUG`、`ASTRATUNE_DATA` 仍可读取；同时设置新旧变量时，优先使用 `CODEX_ARBITER_*` 对应项。

仓库还附带可选的 [模型参数示例](profiles/codex-arbiter.config.toml) 和 [AGENTS.md 规则片段](agents-md/AGENTS.snippet.md)。安装插件只会加载清单声明的技能和 hook；这两份附加材料由你自行选用。

---

<details>
<summary>英文设计笔记与评测资料（展开阅读）</summary>

以下保留原作者对模型表现的分析、设计取舍和评测目标。安装与批准步骤见上面的中文指南。

## The diagnosis this is built on

The models' base instructions (`instructions_template` for both
`gpt-6.2-sol` and `gpt-6.2-astra` in Codex's `models.json`) are not simply more
restrictive. They are **internally contradictory**, and three of the clauses
together produce the behaviour people complain about.

| Clause | What it asks for |
| --- | --- |
| `Do not provide unsolicited recommendations or invent concerns...` | Suppress unasked advice |
| `Unless requested by the user, avoid generating unrequested/unrelated artifacts` | Deliver the literal minimum |
| `You MUST repeat any such disclosures in the final answer` | Re-state every unguided decision |
| `Do not introduce unsolicited warnings, disclaimers...` | Do not add caveats |
| `Do not second guess yourself, stop after describing what you could do, offer to do it` | Do not hand back |

Plus two defaults from the same catalog entry: `default_reasoning_level: "low"`
and `default_verbosity: "low"`.

Read together:

- **Initiative has no legal exit.** The route "I noticed a gap, so I'll mention
  it" is closed. The only remaining routes are "build it" or "say nothing",
  and "build it" collides with the unrequested-artifacts clause.
- **The disclosure section cannot be suppressed, only compressed.** It is a
  `MUST`, so it survives verbosity `low` while the result around it shrinks.
  The ratio inverts: three lines of result, five of hedging.
- **Low effort stops the model from resolving the conflict.** It takes the
  literal path, which is a first slice plus a question.
- **Compaction re-injects the whole contract.** From GPT-6.2, stable developer
  instructions must sit in the first `developer` message of `input`; the
  top-level `instructions` field is appended after `input` and is uncached. Any
  gateway that still uses the top-level field makes the base prompt uncached
  and effectively fresh on every turn, and a compaction adds a second copy.

So the fix is not another prohibition. **It is an arbitration layer plus two
mechanical checks that the prompt cannot enforce on itself.**

Sources for the table above: the `instructions_template` strings in Codex's
[`models.json`](https://github.com/openai/codex/blob/main/codex-rs/models-manager/models.json)
and its `default_reasoning_level` / `default_verbosity` entries; the
[`instructions` caching change](https://github.com/Wei-Shaw/sub2api/issues/8930)
for GPT-6.2; the GPT-6.2 system card's finding on blockers omitted from final
answers, as summarised in [tryhard's evidence page](https://github.com/AbhishekBarali/tryhard/blob/main/docs/why.md).

## Three layers

### Layer 1 - profile (no prompt text)

[`profiles/codex-arbiter.config.toml`](profiles/codex-arbiter.config.toml)

```toml
model_reasoning_effort = "xhigh"
plan_mode_reasoning_effort = "xhigh"
model_verbosity = "medium"

[agents]
default_subagent_reasoning_effort = "xhigh"
```

`low` effort is the direct cause of "gives a plan and stops". `low` verbosity is
what makes the disclosure section look bigger than the work. This layer changes
no wording at all, which is why it is the safest and the most effective.

### Layer 2 - arbitration (skills + one AGENTS block)

- [`skills/finish-the-job`](skills/finish-the-job/SKILL.md) - brief before the
  first edit, whole task, stop rules, evidence.
- [`skills/be-proactive`](skills/be-proactive/SKILL.md) - three legal routes for
  something you noticed; when asking is legitimate.
- [`skills/report-plainly`](skills/report-plainly/SKILL.md) - fixed shape for the
  final message, with a before/after example.
- [`agents-md/AGENTS.snippet.md`](agents-md/AGENTS.snippet.md) - the always-on
  priority rule, about 1.4 KB. Insert it into `$CODEX_HOME/AGENTS.md`.

The load-bearing idea, stated once so it does not get lost:

> The base instructions require **decisions made without explicit guidance** to
> be repeated at the end. A decision written into the brief before the build is
> no longer that, because the user could have corrected it. So the assumption
> list converts a defensive obligation into a traceable one, and the final
> answer can cite it in one line instead of re-arguing it.

This is why the fix is not "delete the disclosure rule". Deleting it brings back
the real defect it patches: OpenAI's own GPT-6.2 system card measured Astra
leaving a known blocker out of the final answer in about 22% of runs.

### Layer 3 - mechanical checks (hooks)

[`hooks/codex.json`](hooks/codex.json) is the hook configuration selected by the plugin manifest. Both are fail-open: any
exception exits 0 and the turn proceeds.

| Hook | Event | What it does |
| --- | --- | --- |
| [`stop_guard.py`](hooks/stop_guard.py) | `Stop` | Sends the turn back once when it ends on a hand-back, a question about the agent's own artifacts, or a caveat wall |
| [`session_anchor.py`](hooks/session_anchor.py) | `SessionStart` | On GPT-6.2 startup or resume, adds a brief-writing reminder. After `compact`, replaces "re-read the rules" with "read the summary, take the next open item" |

Guard details that matter:

- **One continuation per turn.** Codex sets `stop_hook_active` on the
  continuation, and the hook returns early when it sees it. No loop.
- **Circuit breaker.** After a check fires three times in one session it stops
  firing there. A detector that disagrees with the user costs three turns, then
  goes quiet.
- **Plan mode is exempt.** A turn is supposed to end in Plan mode.
- **`caveat-wall` needs a long message.** At least 2500 characters, at least six
  caveat markers, and caveat paragraphs covering 45% or more of the text. A
  normal report with a short limitations section never trips it.

## Layout

```
.codex-plugin/plugin.json      manifest (skills: ./skills/, hooks: ./hooks/codex.json)
profiles/codex-arbiter.config.toml layer 1
skills/                        layer 2
agents-md/AGENTS.snippet.md    layer 2, always-on
hooks/codex.json               active hook declarations
hooks/lib/rules.py             detectors, transcript reading, per-session state
hooks/stop_guard.py            Stop hook
hooks/session_anchor.py        SessionStart hook
tools/selftest.py              local verification, no Codex needed
tools/measure.py               hedge share, hand-backs, tool calls, transcript stats
tools/make_local_hooks.py      absolute-path hook config for Windows
evals/cases.jsonl              detector cases
evals/run_evals.py             runs the cases and the stateful ones
evals/probes.md                post-install test plan, three stages
evals/samples/                 one bad answer, one good answer, a small rollout
```

## Verify it without installing

```powershell
python -B tools\selftest.py
```

This checks that both manifests parse, that every `SKILL.md` has frontmatter
whose `name` matches its directory, that every `hooks.json` command points at a
file that exists, and then runs the full detector suite including the circuit
breaker and the compaction anchor. It never touches `$CODEX_HOME`.

**After you install it, test it with
[`evals/probes.md`](evals/probes.md)** - three stages, cheapest first, each with
a pass/fail you can see without judging taste. Stage 1 exists because the
commonest failure is a hook that was never trusted, not a detector that is wrong.

To score real output, use [`tools/measure.py`](tools/measure.py):

```powershell
python tools\measure.py --file answer.txt
python tools\measure.py --transcript "$env:CODEX_HOME\sessions"
```

To log detector hits and exceptions, set `CODEX_ARBITER_DEBUG=1` and it appends each
firing to `<PLUGIN_DATA>/codex-arbiter.log`.

## Knobs

| Variable | Effect |
| --- | --- |
| `CODEX_ARBITER_CHECKS=handback,own-work` | Run only these checks. `caveat-wall` is the most opinionated one; drop it first |
| `CODEX_ARBITER_CHECKS=none` | Disable the Stop hook without untrusting it |
| `CODEX_ARBITER_DEBUG=1` | Append decisions to the plugin data directory |
| `CODEX_ARBITER_DATA=<dir>` | Fallback state directory when neither PLUGIN_DATA nor PLUGIN_ROOT_DATA is set |

## What the metrics should show

Measure before and after on the same task mix, with
[`tools/measure.py`](tools/measure.py):

1. **Hedge share** - characters in the closing disclosure/limits block divided
   by total final-answer characters. Target under 15%, was often near 40%.
2. **Hand-back rate** - share of turns ending on an offer to continue. Target
   near zero.
3. **Tool calls per substantive turn** - median should rise; this is what
   initiative looks like when measured.
4. **Post-compaction repetition** - n-gram overlap between the first assistant
   message after a compaction and the last one before it. Should fall.

`evals\samples\` carries a deliberately bad answer (1240 chars, 76% hedge,
ends on an offer) and a good one (443 chars, 0% hedge), so the numbers have a
reference point before you have your own traffic.

## Deliberately absent

- **"Be concise" or word limits.** 6.2 already over-compresses, and OpenAI ties
  brevity pressure to hidden blockers.
- **Stacks of ALWAYS/NEVER.** 6.2 over-applies strong wording; every rule here
  carries its reason instead.
- **"Never stop".** Sol already over-reaches; an unbounded push is how
  eleven-day runs with no landing happen.
- **A long AGENTS.md.** The block stays at roughly 1.4 KB. OpenAI's guide scopes
  AGENTS.md to what the code, tests, and docs cannot tell the agent.
- **The `X, not Y` frame.** The 6.2 base prompt forbids contrastive framing
  outright. A template that uses it hands the model a contradiction to
  reconcile on every turn.

</details>
