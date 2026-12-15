"""Chinese reminder parsing and meeting fallback summaries.

The parser intentionally uses only the Python standard library so the Yuan_Note
backend can run on a normal laptop without installing extra packages.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date as date_type
from datetime import datetime, time, timedelta, timezone
from typing import Any, Iterable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


DEFAULT_TIMEZONE = "Asia/Shanghai"
DEFAULT_RELATIVE_MINUTES = 30
DEFAULT_BRIEF_RELATIVE_MINUTES = 30
DEFAULT_URGENT_RELATIVE_MINUTES = 10

_CN_DIGITS = {
    "零": 0,
    "〇": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}
_NUM = r"(?:[0-9]{1,4}|[零〇一二两三四五六七八九十]{1,3})"
_CLOCK_HOUR = r"(?:[0-9]{1,2}|[零〇一二两三四五六七八九十]{1,3})"
_CLOCK_RE = re.compile(
    rf"(?P<colon>(?<!\d)(?P<chour>[01]?\d|2[0-3])\s*[:：]\s*(?P<cminute>[0-5]\d)(?!\d))"
    rf"|(?P<cn>(?<!\d)(?P<hour>{_CLOCK_HOUR})\s*[点點]\s*"
    rf"(?:(?P<half>半)|(?P<quarter>一刻|三刻)|"
    rf"(?P<minute>{_CLOCK_HOUR})\s*分?)?\s*(?:钟|鐘)?)"
)
_PERIOD_RE = re.compile(
    r"凌晨|清晨|早上|早晨|上午|中午|下午|傍晚|晚上|夜里|夜晚|今晚|明早|明晚"
)
_FULL_DATE_RE = re.compile(
    rf"(?:(?P<year_rel>明年|今年)\s*)?"
    rf"(?:(?P<year>{_NUM})\s*年)?\s*"
    rf"(?P<month>{_NUM})\s*月\s*(?P<day>{_NUM})\s*[日号]"
)
_MONTH_DAY_RE = re.compile(
    rf"(?:(?P<year_rel>明年|今年)\s*)?"
    rf"(?P<month>{_NUM})\s*月\s*(?P<day>{_NUM})\s*[日号]"
)
_NAMED_DAY_RE = re.compile(r"大后天|后天|明天|明日|明早|明晚|今天|今日|今晚|次日")
_WEEKDAY_RE = re.compile(
    r"(?P<prefix>下下|下|本|这)?(?:个)?"
    r"(?:周|星期|礼拜)(?P<weekday>[一二三四五六日天1-7])"
)
_RELATIVE_DURATION_RE = re.compile(
    rf"(?P<duration>"
    rf"(?:半|{_NUM})\s*个?\s*半?\s*(?:小时|钟头)"
    rf"|{_NUM}\s*分钟"
    rf"|{_NUM}\s*秒钟?"
    rf")\s*(?:以后|之后|后)"
)
_RELATIVE_VAGUE_RE = re.compile(r"等一会儿|等会儿|等会|待会儿|待会|过一会儿|过一会|稍后|一会儿|等下|马上")
_WAKE_WORDS_RE = re.compile(
    r"^\s*(?:你好[，,、\s]*)?(?:小元小元|小元|启元机器人|启元)[，,、：:\s]*"
)
_REQUEST_PREFIX_RE = re.compile(
    r"^(?:(?:请|麻烦|麻烦你|请你)\s*)?"
    r"(?:(?:在|到|于)\s*)?"
    r"(?:(?:到时候|到点|到时间|空闲时|合适的时候)\s*)?"
    r"(?:提醒一下我|提醒我一下|提醒我|提醒下我|提醒|叫我|通知我|"
    r"帮我记一下|帮我记录一下|帮我记|帮我记录|记一下|记录一下|"
    r"记个备忘|备忘一下|备忘|别忘了|不要忘记|别忘记|记得)\s*[，,：:\s]*"
)
_TRAILING_FILLER_RE = re.compile(
    r"\s*[，,。.!！?？、；;]*(?:谢谢|好吗|可以吗|吧|呀|啊|哦|呢)?\s*$"
)
_HIGH_PRIORITY_RE = re.compile(r"重要|紧急|尽快|马上|立刻|务必|一定要|别忘")
_TAG_RULES = (
    ("京东", "购物"),
    ("淘宝", "购物"),
    ("天猫", "购物"),
    ("拼多多", "购物"),
    ("美团", "购物"),
    ("饿了么", "购物"),
    ("微信", "沟通"),
    ("钉钉", "办公"),
    ("飞书", "办公"),
    ("办公", "办公"),
    ("工作", "办公"),
    ("学习", "学习"),
    ("作业", "学习"),
    ("会议", "会议"),
    ("健身", "健康"),
    ("医院", "健康"),
    ("吃药", "健康"),
    ("买菜", "家庭"),
    ("快递", "家庭"),
)
_WEEKDAY_MAP = {
    "一": 0,
    "二": 1,
    "三": 2,
    "四": 3,
    "五": 4,
    "六": 5,
    "日": 6,
    "天": 6,
    "1": 0,
    "2": 1,
    "3": 2,
    "4": 3,
    "5": 4,
    "6": 5,
    "7": 6,
}


class ParseError(ValueError):
    """Raised when input cannot be parsed into an actionable note."""


@dataclass(frozen=True)
class DayContext:
    base_date: date_type | None
    span: tuple[int, int] | None
    explicit: bool
    default_hour: int = 9
    default_minute: int = 0


@dataclass(frozen=True)
class TimeResolution:
    due_at: datetime | None
    spans: tuple[tuple[int, int], ...]
    explicit_past_allowed: bool = False


def get_timezone(name: str | None = None) -> timezone | ZoneInfo:
    candidate = name or DEFAULT_TIMEZONE
    try:
        return ZoneInfo(candidate)
    except (ZoneInfoNotFoundError, ValueError):
        # The product targets China. Keep a deterministic fallback if a minimal
        # runtime image does not ship the IANA timezone database.
        return timezone(timedelta(hours=8), name="UTC+08:00")


def now_in_timezone(name: str | None = None, now: datetime | None = None) -> datetime:
    tz = get_timezone(name)
    if now is None:
        return datetime.now(tz)
    if now.tzinfo is None:
        return now.replace(tzinfo=tz)
    return now.astimezone(tz)


def parse_iso_datetime(value: str, default_timezone: str | None = None) -> datetime:
    """Parse an ISO 8601 string and always return an aware datetime."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("时间不能为空")
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    parsed = datetime.fromisoformat(raw)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=get_timezone(default_timezone))
    return parsed


def iso_utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def _cn_to_int(token: str) -> int:
    token = token.strip()
    if not token:
        raise ValueError("empty number")
    if token.isdigit():
        return int(token)
    if "十" in token:
        left, _, right = token.partition("十")
        tens = 1 if not left else _CN_DIGITS.get(left, -999)
        ones = 0 if not right else _CN_DIGITS.get(right, -999)
        if tens < 0 or ones < 0:
            raise ValueError(f"unsupported Chinese number: {token}")
        return tens * 10 + ones
    if all(char in _CN_DIGITS for char in token):
        value = 0
        for char in token:
            value = value * 10 + _CN_DIGITS[char]
        return value
    raise ValueError(f"unsupported number: {token}")


def _clean_spoken_text(text: str) -> str:
    cleaned = text.translate(
        str.maketrans(
            {
                "，": ",",
                "。": ".",
                "！": "!",
                "？": "?",
                "；": ";",
                "：": ":",
                "　": " ",
            }
        )
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    while True:
        updated = _WAKE_WORDS_RE.sub("", cleaned, count=1).strip()
        if updated == cleaned:
            break
        cleaned = updated
    return cleaned


def _merge_spans(spans: Iterable[tuple[int, int]]) -> list[tuple[int, int]]:
    ordered = sorted((start, end) for start, end in spans if end > start)
    merged: list[tuple[int, int]] = []
    for start, end in ordered:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _remove_spans(text: str, spans: Iterable[tuple[int, int]]) -> str:
    parts: list[str] = []
    cursor = 0
    for start, end in _merge_spans(spans):
        parts.append(text[cursor:start])
        cursor = end
    parts.append(text[cursor:])
    return "".join(parts)


def _find_day_context(text: str, now: datetime) -> DayContext:
    today = now.date()

    full_match = _FULL_DATE_RE.search(text)
    if full_match:
        try:
            month = _cn_to_int(full_match.group("month"))
            day = _cn_to_int(full_match.group("day"))
            year_value = full_match.group("year")
            year_rel = full_match.group("year_rel")
            if year_value:
                year = _cn_to_int(year_value)
                if year < 100:
                    year += 2000
            elif year_rel == "明年":
                year = today.year + 1
            else:
                year = today.year
            base = date_type(year, month, day)
            if not year_value and year_rel != "今年" and base < today:
                base = date_type(year + 1, month, day)
            return DayContext(base, full_match.span(), True)
        except ValueError:
            pass

    month_match = _MONTH_DAY_RE.search(text)
    if month_match:
        try:
            month = _cn_to_int(month_match.group("month"))
            day = _cn_to_int(month_match.group("day"))
            year_rel = month_match.group("year_rel")
            year = today.year + 1 if year_rel == "明年" else today.year
            base = date_type(year, month, day)
            if year_rel != "今年" and base < today:
                base = date_type(year + 1, month, day)
            return DayContext(base, month_match.span(), True)
        except ValueError:
            pass

    weekday_match = _WEEKDAY_RE.search(text)
    if weekday_match:
        target = _WEEKDAY_MAP[weekday_match.group("weekday")]
        prefix = weekday_match.group("prefix") or ""
        monday = today - timedelta(days=today.weekday())
        if prefix == "下下":
            base = monday + timedelta(days=14 + target)
        elif prefix == "下":
            base = monday + timedelta(days=7 + target)
        elif prefix in ("本", "这"):
            base = monday + timedelta(days=target)
            if base < today:
                base += timedelta(days=7)
        else:
            delta = (target - today.weekday()) % 7
            base = today + timedelta(days=delta)
        return DayContext(base, weekday_match.span(), True)

    named_match = _NAMED_DAY_RE.search(text)
    if named_match:
        word = named_match.group(0)
        offsets = {
            "今天": 0,
            "今日": 0,
            "今晚": 0,
            "明天": 1,
            "明日": 1,
            "明早": 1,
            "明晚": 1,
            "后天": 2,
            "大后天": 3,
            "次日": 1,
        }
        default_clock = (9, 0)
        if word in ("今晚", "明晚"):
            default_clock = (20, 0)
        elif word == "明早":
            default_clock = (8, 0)
        return DayContext(
            today + timedelta(days=offsets[word]),
            named_match.span(),
            True,
            default_clock[0],
            default_clock[1],
        )

    return DayContext(None, None, False)


def _period_for_clock(text: str, start: int) -> tuple[str | None, tuple[int, int] | None]:
    best: tuple[int, str, tuple[int, int]] | None = None
    window_start = max(0, start - 8)
    for match in _PERIOD_RE.finditer(text, window_start, start):
        gap = text[match.end() : start]
        # A period modifier should be adjacent to its clock expression, with at
        # most a short filler such as "大约" in between.
        if len(gap) <= 4 and not re.search(r"[，,。.!！?？;；]", gap):
            best = (match.end(), match.group(0), match.span())
    if best is None:
        return None, None
    return best[1], best[2]


def _find_clock(text: str) -> tuple[int, int, int, str | None, tuple[int, int] | None] | None:
    match = _CLOCK_RE.search(text)
    if not match:
        return None
    if match.group("colon"):
        hour = int(match.group("chour"))
        minute = int(match.group("cminute"))
    else:
        try:
            hour = _cn_to_int(match.group("hour"))
        except ValueError:
            return None
        if match.group("half"):
            minute = 30
        elif match.group("quarter"):
            minute = 15 if match.group("quarter") == "一刻" else 45
        elif match.group("minute"):
            try:
                minute = _cn_to_int(match.group("minute"))
            except ValueError:
                return None
        else:
            minute = 0
    if not (0 <= hour <= 24 and 0 <= minute <= 59):
        return None
    period, period_span = _period_for_clock(text, match.start())
    return hour, minute, match.start(), period, period_span


def _adjusted_clock(
    hour: int, minute: int, period: str | None
) -> tuple[int, int, int]:
    """Return hour, minute, and an extra day offset."""
    day_offset = 0
    if hour == 24:
        hour = 0
        day_offset = 1

    if period in ("下午", "傍晚", "晚上", "夜里", "夜晚", "今晚", "明晚"):
        if hour < 12:
            hour += 12
        elif hour == 12:
            hour = 0
            day_offset += 1
    elif period == "中午":
        if 1 <= hour <= 5:
            hour += 12
    elif period == "凌晨":
        if hour == 12:
            hour = 0
    elif period in ("清晨", "早上", "早晨", "上午", "明早"):
        # Keep 8..12 as spoken. "上午十二点" is interpreted as noon.
        pass
    else:
        # Without an explicit period, 1–7 o'clock is treated as afternoon,
        # which matches common reminder usage such as "三点去健身".
        if 1 <= hour <= 7:
            hour += 12
    return hour, minute, day_offset


def _find_relative(text: str, now: datetime) -> tuple[datetime, tuple[int, int], str] | None:
    match = _RELATIVE_DURATION_RE.search(text)
    if match:
        duration = match.group("duration").strip()
        delta: timedelta | None = None
        hour_match = re.match(
            rf"^(?P<amount>半|{_NUM})\s*个?\s*(?P<half>半)?\s*(?:小时|钟头)$",
            duration,
        )
        minute_match = re.match(rf"^(?P<amount>{_NUM})\s*分钟$", duration)
        second_match = re.match(rf"^(?P<amount>{_NUM})\s*秒钟?$", duration)
        try:
            if hour_match:
                amount_raw = hour_match.group("amount")
                hours = 0.5 if amount_raw == "半" else float(_cn_to_int(amount_raw))
                if hour_match.group("half"):
                    hours += 0.5
                delta = timedelta(minutes=round(hours * 60))
            elif minute_match:
                delta = timedelta(minutes=_cn_to_int(minute_match.group("amount")))
            elif second_match:
                delta = timedelta(seconds=_cn_to_int(second_match.group("amount")))
        except ValueError:
            delta = None
        if delta is not None and timedelta(0) < delta <= timedelta(days=30):
            result = (now + delta).replace(microsecond=0)
            return result, match.span(), duration

    vague = _RELATIVE_VAGUE_RE.search(text)
    if vague:
        word = vague.group(0)
        minutes = (
            DEFAULT_URGENT_RELATIVE_MINUTES
            if word == "马上"
            else DEFAULT_BRIEF_RELATIVE_MINUTES
        )
        result = (now + timedelta(minutes=minutes)).replace(microsecond=0)
        return result, vague.span(), word
    return None


def _resolve_time(text: str, now: datetime) -> TimeResolution:
    day_context = _find_day_context(text, now)
    clock = _find_clock(text)
    spans: list[tuple[int, int]] = []
    if day_context.span:
        spans.append(day_context.span)

    if clock is not None and (day_context.explicit or day_context.base_date is None):
        hour, minute, extra_day = _adjusted_clock(clock[0], clock[1], clock[3])
        clock_span = _CLOCK_RE.search(text, clock[2])
        if clock_span:
            spans.append(clock_span.span())
        if clock[4]:
            spans.append(clock[4])

        try:
            resolved_time = time(hour, minute)
        except ValueError:
            return TimeResolution(None, tuple(spans), False)

        if day_context.base_date is not None:
            candidate_date = day_context.base_date + timedelta(days=extra_day)
            candidate = datetime.combine(candidate_date, resolved_time, now.tzinfo)
        else:
            candidate_date = now.date() + timedelta(days=extra_day)
            candidate = datetime.combine(candidate_date, resolved_time, now.tzinfo)
            if candidate <= now:
                candidate += timedelta(days=1)
        return TimeResolution(candidate, tuple(spans), day_context.explicit)

    relative = _find_relative(text, now)
    if relative is not None:
        if relative[1]:
            spans.append(relative[1])
        # If both a vague relative phrase and a specific duration were present,
        # remove the vague phrase as well so it does not leak into the task.
        if relative[2] != "马上":
            for vague in _RELATIVE_VAGUE_RE.finditer(text):
                spans.append(vague.span())
        return TimeResolution(relative[0], tuple(spans), False)

    if day_context.explicit and day_context.base_date is not None:
        candidate = datetime.combine(
            day_context.base_date,
            time(day_context.default_hour, day_context.default_minute),
            now.tzinfo,
        )
        return TimeResolution(candidate, tuple(spans), True)

    return TimeResolution(None, tuple(spans), False)


def _clean_task(text: str, remove_spans: Iterable[tuple[int, int]]) -> str:
    task = _remove_spans(text, remove_spans).strip()
    task = re.sub(r"^[，,。.!！?？、；;:\-\s]+", "", task)
    for _ in range(3):
        updated = _REQUEST_PREFIX_RE.sub("", task, count=1).strip()
        updated = re.sub(
            r"^(?:请|麻烦)?(?:你)?(?:在|到|于)?(?:的时候|时|的时候提醒我)\s*",
            "",
            updated,
        ).strip()
        if updated == task:
            break
        task = updated
    # Remove a stray connector left behind when the time phrase was at the end
    # or in the middle of the sentence.
    task = re.sub(r"^[，,、；;:\-\s]+", "", task)
    task = re.sub(r"(?:的时候|时)$", "", task).strip()
    task = _TRAILING_FILLER_RE.sub("", task).strip()
    task = re.sub(r"\s+", " ", task)
    return task


def _tags_for(text: str) -> list[str]:
    tags: list[str] = []
    for keyword, tag in _TAG_RULES:
        if keyword in text and tag not in tags:
            tags.append(tag)
    return tags[:6]


def display_datetime(
    value: datetime,
    now: datetime | None = None,
    timezone_name: str | None = DEFAULT_TIMEZONE,
) -> str:
    tz = get_timezone(timezone_name)
    local_now = now_in_timezone(timezone_name, now)
    local_value = value.astimezone(tz)
    delta_days = (local_value.date() - local_now.date()).days
    labels = {0: "今天", 1: "明天", 2: "后天", -1: "昨天"}
    if delta_days in labels:
        day_label = labels[delta_days]
    elif local_value.year == local_now.year:
        day_label = f"{local_value.month}月{local_value.day}日"
    else:
        day_label = f"{local_value.year}年{local_value.month}月{local_value.day}日"
    return f"{day_label} {local_value.strftime('%H:%M')}"


def parse_note(
    text: str,
    now: datetime | None = None,
    timezone_name: str | None = DEFAULT_TIMEZONE,
) -> dict[str, Any]:
    """Parse one Chinese spoken note into a structured reminder/checklist item."""
    if not isinstance(text, str):
        raise ParseError("语音文本必须是字符串")
    original_text = text.strip()
    if not original_text:
        raise ParseError("没有收到可记录的内容")
    if len(original_text) > 2000:
        raise ParseError("单条语音文本不能超过 2000 个字符")

    local_now = now_in_timezone(timezone_name, now)
    normalized = _clean_spoken_text(original_text)
    if not normalized:
        raise ParseError("没有识别到具体事项")

    resolution = _resolve_time(normalized, local_now)
    task = _clean_task(normalized, resolution.spans)
    if not task:
        raise ParseError("请说明需要提醒的具体事项，例如“下午三点去健身”")

    due_at = resolution.due_at
    return {
        "task": task,
        "original_text": original_text,
        "due_at": due_at.isoformat(timespec="seconds") if due_at else None,
        "due_display": (
            display_datetime(due_at, local_now, timezone_name) if due_at else "未设置时间"
        ),
        "priority": "high" if _HIGH_PRIORITY_RE.search(normalized) else "normal",
        "tags": _tags_for(original_text),
        "kind": "reminder" if due_at else "checklist",
        "parser": "rules",
    }


def normalize_llm_note(
    raw_text: str,
    candidate: dict[str, Any],
    now: datetime,
    timezone_name: str | None = DEFAULT_TIMEZONE,
) -> dict[str, Any]:
    """Validate an LLM result and fill presentation fields consistently."""
    if not isinstance(candidate, dict):
        raise ParseError("模型返回格式不正确")
    task = str(candidate.get("task") or "").strip()
    if not task or len(task) > 500:
        raise ParseError("模型没有返回有效事项")

    due_value = candidate.get("due_at")
    due_at: datetime | None = None
    if isinstance(due_value, str) and due_value.strip() and due_value.strip().lower() not in (
        "null",
        "none",
    ):
        try:
            due_at = parse_iso_datetime(due_value, timezone_name)
        except ValueError as error:
            raise ParseError("模型返回的提醒时间无效") from error
        local_now = now_in_timezone(timezone_name, now)
        if due_at > local_now + timedelta(days=3660):
            raise ParseError("模型返回的提醒时间过远")
        if due_at < local_now - timedelta(days=366):
            raise ParseError("模型返回的提醒时间过早")

    priority = str(candidate.get("priority") or "normal").lower()
    if priority not in ("normal", "high"):
        priority = "normal"
    tags_raw = candidate.get("tags") or []
    tags = []
    if isinstance(tags_raw, list):
        for tag in tags_raw:
            clean_tag = str(tag).strip()[:16]
            if clean_tag and clean_tag not in tags:
                tags.append(clean_tag)
            if len(tags) >= 6:
                break

    return {
        "task": task,
        "original_text": raw_text.strip(),
        "due_at": due_at.isoformat(timespec="seconds") if due_at else None,
        "due_display": (
            display_datetime(due_at, now, timezone_name) if due_at else "未设置时间"
        ),
        "priority": priority,
        "tags": tags,
        "kind": "reminder" if due_at else "checklist",
        "parser": "llm",
    }


def _sentences_with_cue(lines: list[dict[str, str]], pattern: re.Pattern[str]) -> list[str]:
    results: list[str] = []
    for line in lines:
        text = line.get("text", "").strip()
        for sentence in re.split(r"[。！？!?；;\n]+", text):
            sentence = sentence.strip(" ，,：:")
            if sentence and pattern.search(sentence) and sentence not in results:
                results.append(sentence[:300])
    return results


def summarize_meeting_fallback(
    title: str,
    lines: list[dict[str, str]],
    now: datetime | None = None,
    timezone_name: str | None = DEFAULT_TIMEZONE,
) -> dict[str, Any]:
    """Create a truthful extractive summary without calling an LLM."""
    local_now = now_in_timezone(timezone_name, now)
    clean_lines = [
        {
            "speaker": str(line.get("speaker") or "").strip() or "未标注",
            "text": str(line.get("text") or "").strip(),
        }
        for line in lines
        if str(line.get("text") or "").strip()
    ]
    participants: list[str] = []
    for line in clean_lines:
        if line["speaker"] not in participants:
            participants.append(line["speaker"])

    excerpts = [line["text"].strip(" 。！？!?")[:80] for line in clean_lines]
    excerpt_text = "；".join(excerpts[:3])
    if len(excerpts) > 3:
        excerpt_text += f"；等另外 {len(excerpts) - 3} 段发言"
    summary = f"共记录 {len(clean_lines)} 段发言。内容摘录：{excerpt_text}。"

    decision_cues = re.compile(r"决定|确定|敲定|结论|最终选择|达成一致|同意(?:方案|安排)?")
    decisions = _sentences_with_cue(clean_lines, decision_cues)

    action_cues = re.compile(
        r"负责|我来|我会|我将|跟进|处理|完成|提交|联系|安排|准备|发给|发送|核对|预约"
    )
    action_items: list[dict[str, Any]] = []
    seen_tasks: set[str] = set()
    for line in clean_lines:
        text = line["text"].strip()
        if not action_cues.search(text):
            continue
        for sentence in re.split(r"[。！？!?；;\n]+", text):
            sentence = sentence.strip(" ，,：:")
            if not sentence or not action_cues.search(sentence) or sentence in seen_tasks:
                continue
            seen_tasks.add(sentence)
            owner = ""
            owner_match = re.search(
                r"(?:由|请|让)?([\u4e00-\u9fffA-Za-z]{1,8})(?:负责|来跟进|跟进|来处理|处理)",
                sentence,
            )
            if owner_match and owner_match.group(1) not in ("我", "我们", "大家", "请"):
                owner = owner_match.group(1)
            elif re.search(r"(?:^|[，,\s])我(?:来|会|将|负责|跟进|处理)", sentence):
                owner = "" if line["speaker"] == "未标注" else line["speaker"]
            elif line["speaker"] != "未标注":
                owner = line["speaker"]

            due_at: datetime | None = None
            due_display = "未设置时间"
            try:
                parsed_due = parse_note(sentence, local_now, timezone_name)
                if parsed_due["due_at"]:
                    due_at = parse_iso_datetime(parsed_due["due_at"], timezone_name)
                    due_display = display_datetime(due_at, local_now, timezone_name)
            except ParseError:
                pass

            action_items.append(
                {
                    "task": sentence[:300],
                    "owner": owner or "未指定",
                    "due_at": due_at.astimezone(timezone.utc).isoformat(timespec="seconds")
                    if due_at
                    else None,
                    "due_display": due_display,
                }
            )
            if len(action_items) >= 20:
                break
        if len(action_items) >= 20:
            break

    return {
        "title": title.strip() or f"会议记录 {local_now.strftime('%Y-%m-%d %H:%M')}",
        "summary": summary,
        "decisions": decisions[:20],
        "action_items": action_items,
        "participants": participants,
        "transcript": clean_lines,
        "parser": "rules",
    }


def normalize_llm_meeting(
    title: str,
    lines: list[dict[str, str]],
    candidate: dict[str, Any],
    now: datetime,
    timezone_name: str | None = DEFAULT_TIMEZONE,
) -> dict[str, Any]:
    """Validate LLM meeting output while preserving the original transcript."""
    if not isinstance(candidate, dict):
        raise ParseError("会议模型返回格式不正确")
    fallback = summarize_meeting_fallback(title, lines, now, timezone_name)
    summary = str(candidate.get("summary") or "").strip()
    if not summary:
        raise ParseError("会议模型没有返回摘要")

    decisions: list[str] = []
    raw_decisions = candidate.get("decisions") or []
    if isinstance(raw_decisions, list):
        for item in raw_decisions:
            clean = str(item).strip()
            if clean and clean not in decisions:
                decisions.append(clean[:500])
            if len(decisions) >= 20:
                break

    action_items: list[dict[str, Any]] = []
    raw_actions = candidate.get("action_items") or []
    if isinstance(raw_actions, list):
        for item in raw_actions:
            if isinstance(item, dict):
                task = str(item.get("task") or "").strip()
                owner = str(item.get("owner") or "").strip() or "未指定"
                due_raw = item.get("due_at")
                due_value: datetime | None = None
                due_display = "未设置时间"
                if isinstance(due_raw, str) and due_raw.strip():
                    try:
                        due_value = parse_iso_datetime(due_raw, timezone_name)
                        due_display = display_datetime(due_value, now, timezone_name)
                    except ValueError:
                        due_value = None
            elif isinstance(item, str):
                task = item.strip()
                owner = "未指定"
                due_value = None
                due_display = "未设置时间"
            else:
                continue
            if task:
                action_items.append(
                    {
                        "task": task[:500],
                        "owner": owner[:80],
                        "due_at": due_value.astimezone(timezone.utc).isoformat(timespec="seconds")
                        if due_value
                        else None,
                        "due_display": due_display,
                    }
                )
            if len(action_items) >= 20:
                break

    candidate_title = str(candidate.get("title") or "").strip()
    return {
        "title": (candidate_title or fallback["title"])[:120],
        "summary": summary[:4000],
        "decisions": decisions,
        "action_items": action_items,
        "participants": fallback["participants"],
        "transcript": fallback["transcript"],
        "parser": "llm",
    }


def format_note_feedback(note: dict[str, Any]) -> str:
    task = str(note.get("task") or "事项").rstrip("。")
    if note.get("due_at"):
        return f"已记录：{task}。我会在{note.get('due_display', '设定时间')} 提醒你。"
    return f"已加入清单：{task}。还没有设置提醒时间。"
