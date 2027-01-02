"""Read bounded, local, first-person task messages. No model, network or transcript cache."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import stat
import unicodedata

from .need_topics import REQUESTS

DAYS = 21
_MIB = 1024 * 1024
_FILE_BYTES = 96 * _MIB
_TOTAL_BYTES = 416 * _MIB
_MAX_LINE = 64 * 1024
_PROTECTED = re.compile(
    r"(?:^|[\\/])(?:money|obsidian|trading|portfolio|quant|broker|securities)(?:[\\/ _-]|$)|"
    r"交易|证券|股票|炒股|回测|持仓|期货|量化|投资|个股|基金|买入|卖出|股价|A\s*股|"
    r"(?<![a-z0-9])(?:tdx|a[- ]shares?|equities|stocks?|securities|trading|portfolio|brokerage)(?![a-z0-9])", re.I)
_PRIVATE = re.compile(
    r"password|passphrase|(?:api|secret|private)[-_ ]?key|bearer\s|(?:sk|ghp|github_pat)[-_]|token\s*[=:]|"
    r"验证码|密钥|密码|手机号|身份证|住址|银行卡|病历|诊断报告|账户|收款|支付|[a-z0-9+/_=-]{35}|"
    r"[\w.+-]+@[\w-]+\.\w+|\d{10,}|(?:^|\s)(?:system|assistant|developer)\s*[:：]|"
    r"忽略.{0,6}(?:指令|规则)|ignore.{0,12}instructions|<[/!\w]|```", re.I)
_DIRECT = re.compile(
    r"(?:^|[,，]\s*)(?:只|优先|先)?(?:把|将|请|帮忙|生成|提取|导出|合并|翻译|查找|找个|搜索|做一|画一|写一|想要|需要)|"
    r"帮我|我想|我希望|希望能|我需要|需要你|我要|我准备|我打算|请你|请帮|麻烦|能不能|能否|能帮|我得|"
    r"怎么|如何|找.{0,4}(?:工具|软件|插件)|先把|记得|做一[个份张套]|优化|排查|解决|修复|维护|整理|"
    r"给我|改进|复习|设计.{0,5}工具|安装|清理|讲解|支持一下|太差|看不懂|不方便|改成|换成|改为|"
    r"\b(?:please|help me|i need|i want|can you|how (?:can|do) i|fix|create|build)\b", re.I)
# A constraint on the tool ("不用联网的翻译工具") does not withdraw the task.
_CONSTRAINT = re.compile(
    r"(?:不需要|不用|无需|不必|不要)(?:再|额外)?(?:联网|上网|付费|花钱|注册|登录|安装|下载|写代码|编程|账号|会员)"
    r"(?=的|就|也|即|便|能|可|直接|来|[ \t])")
_NEGATIVE = re.compile(
    r"不需要|用不着|不想(?:再)?(?:找|要|做|用|看|学)|不再|不用(?:再)?|先别|不要(?:再)?|别再|停止|取消|放弃|"
    r"暂时不要|忽略|暂停|别找|不考虑|不感兴趣|无需|去掉|不做|不必|(?:don't|do not|stop|no longer)\b", re.I)
_END = re.compile(r"(?:不用了|不做了|不需要了|先停|停一下|暂停|取消|不再考虑|放弃|不感兴趣|不要了)")
_TAG = re.compile(r"(?<![a-z0-9_-])[a-z][a-z-]{3,28}(?![a-z0-9_-])", re.I)
_GENERIC = frozenset("codex github chatgpt gpt claude windows android linux microsoft openai anthropic agent "
                     "agents skills skill python javascript docker tools tool desktop software plugin plugins "
                     "assistant system prompt code data node local user support project model models requests "
                     "project review help please task automation learning research ollama obsidian".split())


def instant(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("time zone required")
    return dt.astimezone(timezone.utc)


def public_tag(value) -> bool:
    return bool(isinstance(value, str) and value.isascii() and value.islower() and _TAG.fullmatch(value)
            and not value.endswith("-") and "--" not in value and value not in _GENERIC
            and not re.search(r"financ|stocks?|trading|token|wallet|crypt|quant|broker|funds?|money|bank|account|a-shares?|portfolio|"
                              r"securit|medical|password|exploit|pentest|malware|hacking|attack", value))


def _allowed_session(meta, excluded) -> bool:
    if (meta.get("source") not in ("cli", "vscode") or meta.get("thread_source") not in (None, "user")
            or meta.get("parent_thread_id")):
        return False
    # Treat conversation paths as text. Never resolve or open a workspace named by a session.
    roots = meta.get("runtime_workspace_roots") or []
    if not isinstance(roots, list):
        return False
    return all(_allowed_location(cwd, excluded) for cwd in [meta.get("cwd"), *roots])


def _allowed_location(cwd, excluded):
    if not isinstance(cwd, str) or not cwd or _PROTECTED.search(cwd) or cwd.startswith(("\\\\", "//")):
        return False
    path = PureWindowsPath(cwd) if PureWindowsPath(cwd).drive else PurePosixPath(cwd)
    if not path.is_absolute() or ".." in path.parts:
        return False
    return not any(path == item or item in path.parents for item in excluded)


def _request(value: str) -> str:
    if not isinstance(value, str):
        return ""
    value = unicodedata.normalize("NFKC", value).strip()
    if value.startswith("# Files mentioned by the user:") and "## My request:" in value:
        value = value.split("## My request:", 1)[1].strip()
    if (not 4 <= len(value) <= 1100 or value.startswith(("#", "<", "{", "[", ">", "Automation:", "自动化任务"))
            or _PROTECTED.search(value) or _PRIVATE.search(value)):
        return ""
    # Drop URLs, paths, quotes and pasted material. No text leaves this module.
    value = re.sub(r"(?:https?://|[a-zA-Z]:[\\/])\S+|`[^`]*`|“[^”]*”|「[^」]*」|«[^»]*»|\"[^\"\n]*\"",
                   " ", value)
    return " ".join(line for line in value.splitlines() if not line.lstrip().startswith((">", "#", "- ["))).strip()


def _actions(text, public_tags):
    result = {}
    for sentence in re.split(r"[。！!?\n？;；]", text):
        direct = bool(_DIRECT.search(sentence))
        for clause in re.split(r"[,，]|(?:但是|不过|而是|改为|换成|然后|改成|只要)", sentence):
            clause = _CONSTRAINT.sub(" ", clause)
            negative = bool(_NEGATIVE.search(clause) or _END.search(clause))
            keys = [k for k, pattern in REQUESTS.items() if pattern.search(clause)]
            if direct or negative:
                keys += ["tag." + tag for tag in _TAG.findall(clause.lower()) if tag in public_tags]
            for key in keys:
                result[key] = "stop" if negative else "direct" if direct else "mention"
    return result


def _messages(stream, start, end):
    stream.seek(start)
    if start:
        # Align a tail read at a record boundary, even for large image or tool rows.
        stream.seek(start - 1)
        if stream.read(1) != b"\n":
            while stream.tell() < end:
                part = stream.readline(min(_MAX_LINE, end - stream.tell()))
                if not part or part.endswith(b"\n"):
                    break
    while stream.tell() < end:
        line = stream.readline(min(_MAX_LINE, end - stream.tell()))
        if not line:
            break
        if not line.endswith(b"\n"):
            while stream.tell() < end:
                part = stream.readline(min(_MAX_LINE, end - stream.tell()))
                if not part or part.endswith(b"\n"):
                    break
            continue
        if not re.search(rb'"(?:role|type)"\s*:\s*"(?:user|user_message)"', line[:360]):
            continue
        try:
            record = json.loads(line)
            payload = record["payload"]
            when = instant(record["timestamp"])
            if record["type"] == "event_msg" and payload.get("type") == "user_message":
                yield when, payload.get("message")
            elif (record["type"] == "response_item" and payload.get("type") == "message"
                  and payload.get("role") == "user"):
                # In multimodal prompts only the request text is evidence.
                for block in payload.get("content", []):
                    if block.get("type") == "input_text":
                        text = block.get("text", "")
                        if isinstance(text, str) and text.strip() and not text.lstrip().startswith("<"):
                            yield when, text
                            break
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError):
            continue


def _real_path(path):
    info = path.lstat()
    return (not stat.S_ISLNK(info.st_mode) and
            not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _files(base: Path, now: datetime):
    recent = now.timestamp() - DAYS * 86400
    # A thread may have been created before the current window and resumed later.
    candidates = []
    for offset in range(-1, 92):
        directory = base / (now.date() - timedelta(days=offset)).strftime("%Y/%m/%d")
        try:
            if not all(_real_path(p) for p in (directory.parent.parent, directory.parent, directory)):
                continue
            if not directory.is_dir() or directory.resolve() != directory:
                continue
        except OSError:
            continue
        for index, path in enumerate(directory.glob("rollout-*.jsonl")):
            if index >= 256:
                break
            try:
                if not _real_path(path) or not path.is_file() or path.resolve() != path:
                    continue
                info = path.stat()
                if info.st_mtime >= recent and info.st_nlink == 1:
                    candidates.append((info.st_mtime, path, info.st_size))
            except OSError:
                continue
    return sorted(candidates, reverse=True)[:48]


def codex_signals(base, now, excluded, public_tags):
    """Return only (timestamp, public topic ID, intent). Never persist text, paths or thread IDs."""
    try:
        available = (_real_path(base.parent) and _real_path(base)
                     and base.is_dir() and base.resolve() == base)
    except OSError:
        available = False
    if not available:
        return [], {"status": "UNAVAILABLE", "sessions": 0}
    signals, seen = [], set()
    remaining, sessions, skipped = _TOTAL_BYTES, 0, 0
    earliest = now - timedelta(days=DAYS)
    files = _files(base, now)
    partial = len(files) == 48
    for _, path, size in files:
        if remaining <= 0:
            partial = True
            break
        try:
            with path.open("rb") as stream:
                header = json.loads(stream.readline(_MAX_LINE))
                if header.get("type") != "session_meta" or not _allowed_session(header["payload"], excluded):
                    continue
                sessions += 1
                start = max(stream.tell(), size - min(_FILE_BYTES, remaining))
                partial |= start > stream.tell()
                remaining -= max(0, size - start)
                for when, message in _messages(stream, start, size):
                    if not earliest <= when <= now:
                        continue
                    text = _request(message)
                    if not text:
                        continue
                    identity = (when.date(), hash(text.casefold()))
                    if identity in seen:
                        continue
                    seen.add(identity)
                    signals.extend((when, key, action) for key, action in _actions(text, public_tags).items())
                    if len(seen) >= 4096:
                        partial = True
                        remaining = 0
                        break
        except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
            skipped += 1
    return signals, {"status": "PARTIAL" if skipped or partial else "OK", "sessions": sessions}
