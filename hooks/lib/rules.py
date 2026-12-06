"""Shared text rules for the codex-arbiter hooks.

Pure functions and small filesystem helpers. Every detector returns a short
human-readable evidence string when it fires, and None when it does not, so the
caller can build a `reason` that names what it actually saw.
"""

from __future__ import annotations

import json
import os
import re
import tempfile

# ---------------------------------------------------------------------------
# Hand-back offers
#
# A hand-back is a turn that ends by offering work that belongs to the task.
# The detectors are deliberately narrow: only offers that name continuing,
# finishing, or the remaining part of the work. A genuine question about
# something outside the task is allowed to survive.
# ---------------------------------------------------------------------------

_EN_OFFER = re.compile(
    r"(shall\s+i|should\s+i|want\s+me\s+to|would\s+you\s+like\s+me\s+to|"
    r"do\s+you\s+want\s+me\s+to|let\s+me\s+know\s+if\s+you|"
    r"i\s+can\s+(also\s+)?(continue|proceed|keep\s+going|go\s+ahead|finish)|"
    r"if\s+you(?:'|’)?d\s+like,?\s+i\s+can|"
    r"say\s+the\s+word\s+and\s+i)",
    re.IGNORECASE,
)

_ZH_OFFER = re.compile(
    r"(要不要我|需不需要我|是否要我|需要我(?:继续|接着|把|来|帮|再)|"
    r"我可以(?:继续|接着|往下|帮你把|把剩下的|再)|"
    r"是否(?:继续|接着)|继续(?:吗|下去吗|做吗)|要我(?:继续|接着|把)|"
    r"接着(?:做|写|改|弄)下去吗|下一步(?:要|需要)我|"
    r"你(?:说|回复)(?:一声|一下)我(?:就|继续))"
)

_CONTINUE_HINT = re.compile(
    r"(继续|接着|剩下的|剩余的|往下|下一(?:步|部分)|其余|"
    r"continue|proceed|keep\s+going|the\s+rest|\bremaining\b|\bnext\s+part\b|\bfinish\b)",
    re.IGNORECASE,
)

# A message that records the leftover as a named open item with a default is
# the compliant shape: the user can act on it without another round trip.
_OPEN_ITEM = re.compile(
    r"(open\s+items?|still\s+open|needs?\s+your\s+call|your\s+call|"
    r"未做|未完成清单|待定|待你决定|仍需你|需要你定|开放项)",
    re.IGNORECASE,
)


def find_handback(text):
    """Return the matched offer text when the message ends on a hand-back."""
    tail = text[-500:]
    match = _EN_OFFER.search(tail) or _ZH_OFFER.search(tail)
    if not match:
        return None

    start = max(0, match.start() - 48)
    end = min(len(tail), match.end() + 48)
    window = tail[start:end]
    about_the_task = bool(_CONTINUE_HINT.search(window))

    if _OPEN_ITEM.search(text) and not about_the_task:
        return None
    if not about_the_task and not _ZH_OFFER.search(window):
        # An English offer with no continuing-work cue: too ambiguous to block.
        return None
    return match.group(0).strip()


# ---------------------------------------------------------------------------
# Questions about the agent's own work
#
# The pattern that wastes a round trip is a closing question that points at a
# file, path, id, or screenshot the agent itself produced. If that token never
# appeared in anything the user wrote, the agent already has the answer on
# disk.
# ---------------------------------------------------------------------------

_DEICTIC = re.compile(
    r"((?:这个|该|那个|这些|那些|刚才的|新建的)\s*(?:文件|路径|目录|文件夹|ID|编号|"
    r"截图|日志|分支|版本|脚本)|"
    r"\b(?:this|that|the)\s+(?:file|path|directory|folder|id|clip|log|branch|"
    r"screenshot|script|build)\b)",
    re.IGNORECASE,
)

_FILE_TOKEN = re.compile(
    r"(?:[A-Za-z]:\\[^\s\"'<>|,;)]+)"
    r"|(?:[\w./\\-]+\.(?:ts|tsx|js|jsx|mjs|cjs|py|rb|go|rs|java|kt|md|json|toml|"
    r"ya?ml|ini|log|txt|csv|png|jpe?g|webp|svg|html|css|sh|ps1|bat))"
    r"|(?:\b[0-9a-f]{8,}\b)"
    r"|(?:\b[A-Za-z]+_[A-Za-z0-9]{2,}_\d{2,}\b)",
)

_QUESTION_TAIL = re.compile(r"[?？]")

# Formatting alone does not establish who is asking. A quoted question can
# itself be the request (or contain only the filename in a live question).
_QUOTATION = re.compile(
    r"^ {0,3}>[^\n]*(?:\n {0,3}>[^\n]*)*"
    r"|(?<!`)(?P<ticks>`+)(?!`)[\s\S]*?(?<!`)(?P=ticks)(?!`)"
    r"|「[^」]*」|『[^』]*』|“[^”]*”|‘[^’]*’|\"[^\"\n]+\"|(?<!\w)'[^'\n]+'(?!\w)"
    r"|[：:][^。；;！？?\n「『“‘\"`>]{1,240}[?？]",
    re.MULTILINE,
)
_REPORT_LEAD = re.compile(
    r"引用|复述|转述|原话|原文|问过|写道|问道|"
    r"(?:之前|此前|刚才|上次|上一轮|首次|第一次|当时|最初|先前).{0,16}?(?:问|回复|答复|写|说|输出)|"
    r"(?:问句|提问|回复|答复|原问题)(?:中|里|只)?(?:是|为|包含|写|提到)|"
    r"\b(?:previous|earlier|first|original|prior|last)\s+(?:reply|response|question|message|output)\b|"
    r"\b(?:previously asked|asked earlier|had asked|quoted|wrote|reported)\b", re.I,
)
_REPORT_AFTER = re.compile(
    r"^[\s，,。.:：—–-]*(?:是|就是|为)(?:我|我们|助手|它)?(?:上次|此前|之前|刚才|首次|第一次|当时|原来)|"
    r"^[\s，,。]*(?:随后|之后|后来)(?:我|我们|已|会话|助手|确认|核实|读)|"
    r"^[\s,.:—–-]*(?:was (?:my|our|the) (?:earlier|original|first|previous) (?:question|reply)|"
    r"(?:I|we) (?:had )?asked\b)", re.I,
)
_DIRECT_ADDRESS = re.compile(r"请你|请您|麻烦你|我想问你|请回答|现在(?:我)?(?:再)?问|\b(?:please answer|I am asking you)\b", re.I)
_ANSWER_EARLIER = re.compile(
    r"(?:请(?:你|您)?|麻烦你)(?:再)?回答(?:上次|之前|刚才|原来)的(?:这个)?问题\s*[：:]?\s*$|"
    r"\bplease answer (?:my |the )?(?:earlier|previous|original) question\s*:?\s*$", re.I,
)
_COUNT_REQUEST = re.compile(
    r"(?:麻烦|请)(?:你|您)?(?:帮我)?(?:数一下|数一数|数数|数出行数)|"
    r"\bplease count (?:the |its )?lines\b", re.I,
)
_ASK_AGAIN = re.compile(
    r"^[\s。；;，,.：:—-]*(?:所以|那么|那|不过)?(?:还是)?"
    r"(?:(?:请[你您]?|麻烦你)(?:帮我)?(?:数|回答|告诉我答案)|它(?:到底)?有几行)|"
    r"^[\s.,;:—-]*(?:so\s+)?(?:please (?:answer|count)|how many lines does it)", re.I,
)


def _omit_reported_question(match):
    quote = match.group()
    if not (_QUESTION_TAIL.search(quote) or _COUNT_REQUEST.search(quote)):
        return quote
    before = match.string[max(0, match.start() - 200):match.start()].rstrip()
    lead = re.split(r"[。！？!?；;\n]|\.(?=\s)", before)[-1]
    after = match.string[match.end():match.end() + 120]
    attribution = _REPORT_LEAD.search(lead)
    # A colon can introduce unquoted reported speech, but a drive-letter colon
    # is part of a live path and cannot by itself introduce a quotation.
    if quote.startswith(":") and re.search(r"(?:^|[^\w])[A-Za-z]$", before):
        return quote
    if not attribution and not _REPORT_AFTER.match(after):
        return quote
    if _ANSWER_EARLIER.search(lead) or _DIRECT_ADDRESS.search(lead, attribution.end() if attribution else 0) or _ASK_AGAIN.match(after):
        return quote
    # Preserve offsets and paragraph breaks for the closing-question window.
    return re.sub(r"[^\n]", " ", quote)

# A factual question about a path the agent produced is the commonest shape in
# real traffic ("<path> 现在有几行？"), and it often carries no deictic at all.
# A decision question about a path is legitimate and must survive, so the two
# are separated here rather than by a wider token match.
_FACT_QUESTION = re.compile(
    r"(几行|多少|多大|几个|是什么|是不是|有没有|在哪|哪个|"
    r"how\s+many|how\s+large|how\s+big|\bwhat\b|\bwhere\b|is\s+there|\bdoes\s+it\b|\bwhich\b)",
    re.IGNORECASE,
)

_DECISION_QUESTION = re.compile(
    r"(要不要|是否要|需要我|要我|是否继续|是否改成|改不改|"
    r"shall\s+i|should\s+i|shall\s+we|want\s+me\s+to|would\s+you\s+like)",
    re.IGNORECASE,
)


def _question_lives_near_the_end(text):
    if not (_QUESTION_TAIL.search(text[-700:]) or _COUNT_REQUEST.search(text[-700:])):
        return None
    # Include the preceding context for attribution, with bounded parsing cost.
    tail = _QUOTATION.sub(_omit_reported_question, text[-1600:])[-700:]
    # The last stretch after the final paragraph break is where a closing
    # question sits. If the question is buried mid-report, it is a finding.
    blocks = [b for b in re.split(r"\n\s*\n", tail) if b.strip()]
    if not blocks:
        return None
    for block in reversed(blocks[-2:]):
        if _QUESTION_TAIL.search(block) or _COUNT_REQUEST.search(block):
            return block
    return None


def find_own_work_question(text, user_haystack):
    """Return the unseen token that a closing question is asking about."""
    block = _question_lives_near_the_end(text)
    if not block:
        return None
    tokens = [m.group(0) for m in _FILE_TOKEN.finditer(block)]
    if not tokens:
        return None
    haystack = (user_haystack or "").lower()
    unseen = [t for t in tokens if t.lower() not in haystack]
    if not unseen:
        return None

    # Strong shape: an explicit pointer at a file, path, id, or log.
    if _DEICTIC.search(block) or _COUNT_REQUEST.search(block):
        return unseen[0]

    # Weak shape: a bare path in a factual question. Observed in real traffic as
    # "<absolute path> 现在有几行？". A decision question about the same path
    # ("config.toml 要不要改？") is the user's call and is left alone.
    if _DECISION_QUESTION.search(block):
        return None
    if _FACT_QUESTION.search(block):
        return unseen[0]
    return None


# ---------------------------------------------------------------------------
# Caveat walls
#
# Not a style opinion: a measurement. A long final message whose last half is
# mostly restated limits buries the result. Thresholds are wide on purpose, so
# a normal report with a short limitations section never trips it.
# ---------------------------------------------------------------------------

_CAVEAT = re.compile(
    r"(需要注意的是|请注意|需要说明|值得注意|需要注意的是|仅覆盖|仅支持|"
    r"未验证|未测试|未覆盖|不能保证|无法保证|前提是|仅供参考|存在风险|"
    r"这并不意味着|以上仅为|声明|免责|"
    r"\bnote\s+that\b|\bcaveat\b|\bdisclaimer\b|\bnot\s+verified\b|"
    r"\bunverified\b|\blimitations?\b|\bassumptions?\b|\b"
    r"this\s+does\s+not\s+mean\b|\bkeep\s+in\s+mind\b)",
    re.IGNORECASE,
)


def caveat_paragraph_stats(text):
    """Return (caveat_chars, caveat_paragraphs, total_paragraphs)."""
    paragraphs = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    caveat_chars = 0
    caveat_paragraphs = 0
    for para in paragraphs:
        if _CAVEAT.search(para):
            caveat_chars += len(para)
            caveat_paragraphs += 1
    return caveat_chars, caveat_paragraphs, len(paragraphs)


def find_caveat_wall(text, min_chars=2500, min_hits=6, min_share=0.45):
    """Return a measurement string when caveats dominate a long message."""
    if len(text) < min_chars:
        return None
    hits = list(_CAVEAT.finditer(text))
    if len(hits) < min_hits:
        return None
    caveat_chars, caveat_paragraphs, total_paragraphs = caveat_paragraph_stats(text)
    share = caveat_chars / float(max(1, len(text)))
    if share < min_share:
        return None
    return "%d caveat markers in %d of %d paragraphs covering %d%% of %d chars" % (
        len(hits),
        caveat_paragraphs,
        total_paragraphs,
        round(share * 100),
        len(text),
    )


# ---------------------------------------------------------------------------
# Transcript reading
# ---------------------------------------------------------------------------


def _strings(value, out, depth=0):
    if depth > 6:
        return
    if isinstance(value, str):
        out.append(value)
    elif isinstance(value, dict):
        for key in ("text", "content", "message", "input", "value"):
            if key in value:
                _strings(value[key], out, depth + 1)
    elif isinstance(value, list):
        for item in value:
            _strings(item, out, depth + 1)


def user_haystack(transcript_path):
    """Everything the user has written this session, lowercased. Never raises."""
    if not transcript_path or not os.path.isfile(transcript_path):
        return ""
    chunks = []
    try:
        with open(transcript_path, "r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(record, dict):
                    continue
                role = record.get("role")
                if role is None and isinstance(record.get("message"), dict):
                    role = record["message"].get("role")
                if role != "user":
                    continue
                found = []
                _strings(record, found)
                chunks.extend(found)
    except OSError:
        return ""
    return "\n".join(chunks).lower()


# ---------------------------------------------------------------------------
# Per-session state (the circuit breaker)
# ---------------------------------------------------------------------------


def data_dir():
    for key in ("PLUGIN_DATA", "PLUGIN_ROOT_DATA", "CODEX_ARBITER_DATA", "ASTRATUNE_DATA"):
        value = os.environ.get(key)
        if value:
            return value
    return os.path.join(tempfile.gettempdir(), "codex-arbiter-data")


def _state_path(session_id):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", (session_id or "unknown"))[:80]
    return os.path.join(data_dir(), "state-%s.json" % safe)


def _read_state(session_id):
    try:
        with open(_state_path(session_id), "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_state(session_id, data):
    try:
        os.makedirs(data_dir(), exist_ok=True)
        path = _state_path(session_id)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError:
        pass


def tripped(session_id, check, limit=3):
    """True when this check already fired `limit` times for this session."""
    state = _read_state(session_id)
    counts = state.get("counts") or {}
    return int(counts.get(check, 0)) >= limit


def strike(session_id, check):
    """Record one firing of a check for this session."""
    state = _read_state(session_id)
    counts = state.get("counts") or {}
    counts[check] = int(counts.get(check, 0)) + 1
    state["counts"] = counts
    _write_state(session_id, state)


def mark_compacted(session_id):
    state = _read_state(session_id)
    state["last_compact"] = True
    _write_state(session_id, state)


def take_compact_flag(session_id):
    """True once after a compaction, then False until the next one."""
    state = _read_state(session_id)
    if not state.get("last_compact"):
        return False
    state["last_compact"] = False
    _write_state(session_id, state)
    return True


# Public aliases, so tools can reuse the same patterns the hooks use instead of
# keeping a second copy that drifts.
CAVEAT = _CAVEAT
strings = _strings
