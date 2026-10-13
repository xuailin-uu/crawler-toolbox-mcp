import time

import pytest
from pydantic import ValidationError

from backend.src.core.config import Limits
from backend.src.core.errors import ToolboxError
from backend.src.schemas.registry import INPUT_MODELS
from backend.src.services.processing import process_offline


def call(name, **kwargs):
    return process_offline(name, INPUT_MODELS[name](**kwargs), Limits())


@pytest.mark.parametrize(
    "unit,value",
    [
        ("seconds", "1"),
        ("milliseconds", "1000"),
        ("microseconds", "1000000"),
        ("nanoseconds", "1000000000"),
    ],
)
def test_epoch_units(unit, value):
    result = call("timestamp_to_datetime", timestamp=value, unit=unit)
    assert result.instant.utc == "1970-01-01T00:00:01.000000000+00:00"
    reverse = call("datetime_to_timestamp", date=result.instant.utc, unit=unit)
    assert reverse.timestamp == value


@pytest.mark.parametrize("stamp", [-1, "-1"])
def test_negative_nanosecond_is_preserved(stamp):
    result = call("timestamp_to_datetime", timestamp=stamp, unit="nanoseconds")
    assert result.instant.utc == "1969-12-31T23:59:59.999999999+00:00"
    assert result.instant.submicrosecond_nanoseconds == 999
    assert (
        call("datetime_to_timestamp", date=result.instant.utc, unit="nanoseconds").timestamp == "-1"
    )


def test_precision_reject_and_floor_for_negative_timestamp():
    date = "1969-12-31T23:59:59.999999999Z"
    with pytest.raises(ToolboxError, match="PRECISION_LOSS"):
        call("datetime_to_timestamp", date=date, unit="seconds")
    result = call("datetime_to_timestamp", date=date, unit="seconds", precision="floor")
    assert result.timestamp == "-1"
    assert result.remainder_nanoseconds == 999999999
    assert result.instant.epoch_nanoseconds == "-1"


def test_now_uses_integer_clock_and_preserves_remainder(monkeypatch):
    monkeypatch.setattr(time, "time_ns", lambda: 1234567890)
    result = call("time_now", unit="milliseconds", timezone="Asia/Shanghai")
    assert result.timestamp == "1234"
    assert result.remainder_nanoseconds == 567890
    assert result.instant.date == "1970-01-01T08:00:01.234567890+08:00"
    assert result.instant.timezone_source


def test_timezone_conversion_and_offset_input():
    result = call(
        "convert_timezone",
        date="1970-01-01 08:00:00.000000007",
        timezone="Asia/Shanghai",
        target_timezone="UTC",
    )
    assert result.instant.epoch_nanoseconds == "7"
    offset = call(
        "convert_timezone", date="1970-01-01T08:00:00+08:00", target_timezone="Asia/Shanghai"
    )
    assert offset.instant.epoch_nanoseconds == "0"


def test_historical_second_offset_can_roundtrip():
    result = call(
        "datetime_to_timestamp",
        date="1900-01-01T00:00:00.000000007",
        timezone="Asia/Shanghai",
        unit="nanoseconds",
    )
    assert result.instant.date.endswith("+08:05:43")
    assert (
        call("datetime_to_timestamp", date=result.instant.date, unit="nanoseconds").timestamp
        == result.timestamp
    )


def test_dst_repeat_requires_fold():
    args = dict(date="2024-11-03T01:30:00", timezone="America/New_York", unit="seconds")
    with pytest.raises(ToolboxError, match="AMBIGUOUS_TIME"):
        call("datetime_to_timestamp", **args)
    early = call("datetime_to_timestamp", **args, fold=0)
    late = call("datetime_to_timestamp", **args, fold=1)
    assert early.instant.fold == 0 and late.instant.fold == 1
    assert int(late.timestamp) - int(early.timestamp) == 3600


def test_dst_gap_is_rejected():
    with pytest.raises(ToolboxError, match="NONEXISTENT_TIME"):
        call(
            "datetime_to_timestamp",
            date="2024-03-10T02:30:00",
            timezone="America/New_York",
            unit="seconds",
        )


def test_difference_is_elapsed_time_across_dst_and_can_be_negative():
    start = {"date": "2024-03-10T01:30:00", "timezone": "America/New_York"}
    end = {"date": "2024-03-10T03:30:00", "timezone": "America/New_York"}
    assert call("time_difference", start=start, end=end, unit="seconds").duration == "3600"
    assert call("time_difference", start=end, end=start, unit="seconds").duration == "-3600"


def test_difference_submicroseconds_and_loss():
    args = dict(
        start={"date": "1970-01-01T00:00:00.000000002Z"},
        end={"date": "1970-01-01T00:00:00.000000001Z"},
    )
    assert call("time_difference", **args, unit="nanoseconds").duration == "-1"
    with pytest.raises(ToolboxError, match="PRECISION_LOSS"):
        call("time_difference", **args, unit="microseconds")
    result = call("time_difference", **args, unit="microseconds", precision="floor")
    assert result.duration == "-1" and result.remainder_nanoseconds == 999


@pytest.mark.parametrize(
    "date,extra",
    [
        ("2024-02-30T00:00:00Z", {}),
        ("2024-01-01T00:00:60Z", {}),
        ("2024-01-01", {}),
        ("2024-01-01T00:00:00.1234567890Z", {}),
        ("2024-01-01T00:00:00+08:60", {}),
        ("2024-01-01T00:00:00+24:00", {}),
        ("2024-01-01T00:00:00+00:00:60", {}),
        ("2024-01-01T00:00:00", {}),
        ("2024-01-01T00:00:00Z", {"timezone": "UTC"}),
        ("2024-01-01T00:00:00Z", {"fold": 0}),
        ("2024-01-01T00:00:00", {"timezone": "UTC", "fold": 0}),
        ("2024-01-01T00:00:00", {"timezone": "Missing/Zone"}),
        ("2024-01-01T00:00:00", {"timezone": "../etc/passwd"}),
        ("2024-01-01T00:00:00", {"timezone": "localtime"}),
        ("2024-01-01T00:00:00", {"timezone": "right/UTC"}),
    ],
)
def test_invalid_dates_and_ambiguous_contracts(date, extra):
    with pytest.raises(ToolboxError, match="INVALID_INPUT"):
        call("datetime_to_timestamp", date=date, unit="seconds", **extra)


@pytest.mark.parametrize("value", ["1.2", "1e3", " 1", "９", "1" * 31, 10**25])
def test_invalid_or_out_of_range_timestamps(value):
    with pytest.raises(ToolboxError, match="INVALID_INPUT"):
        call("timestamp_to_datetime", timestamp=value, unit="seconds")


@pytest.mark.parametrize("unit", ["seconds", "nanoseconds"])
def test_calendar_extremes(unit):
    for date in ("0001-01-01T00:00:00Z", "9999-12-31T23:59:59Z"):
        result = call("datetime_to_timestamp", date=date, unit=unit)
        inverse = call("timestamp_to_datetime", timestamp=result.timestamp, unit=unit)
        assert inverse.instant.utc == result.instant.utc
    with pytest.raises(ToolboxError, match="INVALID_INPUT"):
        call("convert_timezone", date="0001-01-01T00:00:00Z", target_timezone="America/New_York")


@pytest.mark.parametrize(
    "name,args",
    [
        ("time_now", {}),
        ("time_now", {"unit": "auto"}),
        ("timestamp_to_datetime", {"timestamp": True, "unit": "seconds"}),
        ("timestamp_to_datetime", {"timestamp": 1.1, "unit": "seconds"}),
        ("timestamp_to_datetime", {"timestamp": 10**31, "unit": "seconds"}),
        ("datetime_to_timestamp", {"date": "x", "unit": "seconds", "fold": False}),
    ],
)
def test_schema_rejects_invalid_types_and_missing_unit(name, args):
    with pytest.raises(ValidationError):
        INPUT_MODELS[name](**args)


def test_complete_time_input_and_output_limits():
    request = INPUT_MODELS["time_difference"](
        start={"date": "1970-01-01T00:00:00Z"}, end={"date": "1970-01-01T00:00:01Z"}, unit="seconds"
    )
    with pytest.raises(ToolboxError, match="INPUT_LIMIT"):
        process_offline("time_difference", request, Limits(max_input_bytes=40))
    with pytest.raises(ToolboxError, match="OUTPUT_LIMIT"):
        process_offline("time_difference", request, Limits(max_output_bytes=100))
