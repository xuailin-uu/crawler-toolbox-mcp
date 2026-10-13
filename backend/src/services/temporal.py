import re
import time
from datetime import UTC, datetime, timedelta
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from zoneinfo import TZPATH, ZoneInfo, ZoneInfoNotFoundError

from backend.src.core.errors import ToolboxError
from backend.src.schemas.temporal import DifferenceResult, Instant, TimeResult

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
FACTORS = {"seconds": 10**9, "milliseconds": 10**6, "microseconds": 1000, "nanoseconds": 1}
DATE = re.compile(
    r"([0-9]{4}-[0-9]{2}-[0-9]{2})[T ]([0-9]{2}:[0-9]{2}:[0-9]{2})"
    r"(?:\.([0-9]{1,9}))?(Z|[+-][0-9]{2}:[0-9]{2}(?::[0-9]{2})?)?"
)


def _zone(name):
    if (
        name in ("localtime", "posixrules")
        or name.startswith(("/", "posix/", "right/"))
        or any(part in ("", ".", "..") for part in name.split("/"))
    ):
        raise ToolboxError("INVALID_INPUT", "时区须为有效 IANA 名称。")
    try:
        zone = ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise ToolboxError("INVALID_INPUT", "时区不存在或运行环境缺少时区数据。") from None
    source = "system IANA tzdb"
    if not any((Path(path) / name).is_file() for path in TZPATH):
        try:
            source = "tzdata " + version("tzdata")
        except PackageNotFoundError:
            source = "zoneinfo provider (version unavailable)"
    return zone, source


def _epoch_ns(date, extra=0):
    delta = date.astimezone(UTC) - EPOCH
    return ((delta.days * 86400 + delta.seconds) * 10**6 + delta.microseconds) * 1000 + extra


def _iso(date, extra):
    # datetime stores microseconds; the remaining 0–999 nanoseconds stay separate.
    value = date.isoformat(timespec="microseconds")
    return value[:26] + f"{extra:03d}" + value[26:]


def _instant(ns, name):
    zone, source = _zone(name)
    microseconds, extra = divmod(ns, 1000)
    try:
        utc = EPOCH + timedelta(microseconds=microseconds)
        local = utc.astimezone(zone)
    except (ValueError, OverflowError):
        raise ToolboxError(
            "INVALID_INPUT", "时间点或时区展示超出 datetime 年 1–9999 范围。"
        ) from None
    return Instant(
        date=_iso(local, extra),
        utc=_iso(utc, extra),
        timezone=name,
        timezone_source=source,
        fold=local.fold,
        epoch_nanoseconds=str(ns),
        submicrosecond_nanoseconds=extra,
    )


def _localize(date, name, fold):
    zone, _ = _zone(name)
    candidates = []
    try:
        for choice in (0, 1):
            aware = date.replace(tzinfo=zone, fold=choice)
            returned = aware.astimezone(UTC).astimezone(zone)
            if returned.replace(tzinfo=None) == date and returned.fold == choice:
                candidates.append(aware)
    except (ValueError, OverflowError):
        raise ToolboxError("INVALID_INPUT", "本地日期转换超出允许范围。") from None
    if not candidates:
        raise ToolboxError("NONEXISTENT_TIME", "本地时间因时区跳转而不存在。")
    if len(candidates) == 2:
        if fold is None:
            raise ToolboxError("AMBIGUOUS_TIME", "本地时间重复，须指定 fold 为 0 或 1。")
        return candidates[fold]
    if fold is not None:
        raise ToolboxError("INVALID_INPUT", "非重复本地时间禁止指定 fold。")
    return candidates[0]


def _parse(point):
    match = DATE.fullmatch(point.date)
    if match is None:
        raise ToolboxError("INVALID_INPUT", "日期须含日期及秒，最多9位小数，可带 Z 或 UTC 偏移。")
    day, clock, fraction, offset = match.groups()
    fraction = (fraction or "").ljust(9, "0")
    extra = int(fraction[6:])
    if offset and offset != "Z":
        parts = [int(part) for part in offset[1:].split(":")]
        if parts[0] > 23 or any(part > 59 for part in parts[1:]):
            raise ToolboxError("INVALID_INPUT", "UTC 偏移须小于24小时，分钟与秒为0–59。")
    try:
        date = datetime.fromisoformat(f"{day}T{clock}.{fraction[:6]}{offset or ''}")
    except ValueError:
        raise ToolboxError("INVALID_INPUT", "日期、时间或 UTC 偏移无效；不支持闰秒。") from None
    if offset:
        if point.timezone is not None or point.fold is not None:
            raise ToolboxError("INVALID_INPUT", "已有 UTC 偏移的日期禁止另设源时区或 fold。")
        name = "UTC"
    else:
        if point.timezone is None:
            raise ToolboxError("INVALID_INPUT", "无 UTC 偏移的日期须显式指定 IANA 时区。")
        name = point.timezone
        date = _localize(date, name, point.fold)
    try:
        return _epoch_ns(date, extra), name
    except (ValueError, OverflowError):
        raise ToolboxError("INVALID_INPUT", "时间点超出允许范围。") from None


def _quantize(ns, unit, precision):
    value, remainder = divmod(ns, FACTORS[unit])
    if remainder and precision == "reject":
        raise ToolboxError("PRECISION_LOSS", "目标单位无法无损表示；可显式选择 floor 并保留余数。")
    return str(value), remainder


def time_now(request, limits):
    ns = time.time_ns()
    value, remainder = _quantize(ns, request.unit, request.precision)
    return TimeResult(
        operation="time_now",
        instant=_instant(ns, request.timezone),
        timestamp=value,
        unit=request.unit,
        remainder_nanoseconds=remainder,
    )


def timestamp_to_datetime(request, limits):
    value = request.timestamp
    if isinstance(value, str):
        if re.fullmatch(r"[+-]?[0-9]{1,30}", value) is None:
            raise ToolboxError("INVALID_INPUT", "时间戳须为不超过30位的十进制整数。")
        value = int(value)
    if abs(value) >= 10**30:
        raise ToolboxError("INVALID_INPUT", "时间戳超过30位限制。")
    ns = value * FACTORS[request.unit]
    return TimeResult(
        operation="timestamp_to_datetime",
        instant=_instant(ns, request.timezone),
        timestamp=str(value),
        unit=request.unit,
    )


def datetime_to_timestamp(request, limits):
    ns, name = _parse(request)
    value, remainder = _quantize(ns, request.unit, request.precision)
    return TimeResult(
        operation="datetime_to_timestamp",
        instant=_instant(ns, name),
        timestamp=value,
        unit=request.unit,
        remainder_nanoseconds=remainder,
    )


def convert_timezone(request, limits):
    ns, _ = _parse(request)
    return TimeResult(operation="convert_timezone", instant=_instant(ns, request.target_timezone))


def time_difference(request, limits):
    start, start_zone = _parse(request.start)
    end, end_zone = _parse(request.end)
    value, remainder = _quantize(end - start, request.unit, request.precision)
    return DifferenceResult(
        start=_instant(start, start_zone),
        end=_instant(end, end_zone),
        duration=value,
        unit=request.unit,
        duration_nanoseconds=str(end - start),
        remainder_nanoseconds=remainder,
    )
