"""Integer units, calendar boundaries and IANA ambiguity samples."""


def time_cases(case):
    cases = []
    units = [
        ("seconds", 1),
        ("milliseconds", 1000),
        ("microseconds", 1000000),
        ("nanoseconds", 1000000000),
    ]
    for unit, factor in units:
        cases.append(case(f"当前时间/{unit}", "time_now", {"unit": unit}))
        for value in (0, 1, -1):
            utc = {0: "1970-01-01T00:00:00", 1: "1970-01-01T00:00:01", -1: "1969-12-31T23:59:59"}[
                value
            ] + ".000000000+00:00"
            for representation in (value * factor, str(value * factor)):
                cases.append(
                    case(
                        f"时间戳/{unit}/{value}/{type(representation).__name__}",
                        "timestamp_to_datetime",
                        {"timestamp": representation, "unit": unit},
                        expected={
                            "instant.utc": utc,
                            "instant.epoch_nanoseconds": str(value * 10**9),
                        },
                    )
                )
            cases.append(
                case(
                    f"日期转时间戳/{unit}/{value}",
                    "datetime_to_timestamp",
                    {"date": utc, "unit": unit},
                    expected={"timestamp": str(value * factor)},
                )
            )
    cases.append(
        case(
            "负纳秒/精确保留",
            "timestamp_to_datetime",
            {"timestamp": "-1", "unit": "nanoseconds"},
            expected={
                "instant.utc": "1969-12-31T23:59:59.999999999+00:00",
                "instant.submicrosecond_nanoseconds": 999,
            },
        )
    )
    for unit, remainder in [
        ("seconds", 999999999),
        ("milliseconds", 999999),
        ("microseconds", 999),
    ]:
        cases.append(
            case(
                f"负纳秒/floor/{unit}",
                "datetime_to_timestamp",
                {"date": "1969-12-31T23:59:59.999999999Z", "unit": unit, "precision": "floor"},
                expected={"timestamp": "-1", "remainder_nanoseconds": remainder},
            )
        )
    for name, source in [
        ("无偏移", {"date": "1970-01-01 08:00:00.000000007", "timezone": "Asia/Shanghai"}),
        ("有偏移", {"date": "1970-01-01T08:00:00.000000007+08:00"}),
    ]:
        cases.append(
            case(
                f"时区转换/{name}",
                "convert_timezone",
                {**source, "target_timezone": "UTC"},
                expected={"instant.utc": "1970-01-01T00:00:00.000000007+00:00"},
            )
        )
    cases.append(
        case(
            "时区转换/上海展示",
            "convert_timezone",
            {"date": "1970-01-01T00:00:00Z", "target_timezone": "Asia/Shanghai"},
            expected={"instant.date": "1970-01-01T08:00:00.000000000+08:00"},
        )
    )
    for fold, utc in [
        (0, "2024-11-03T05:30:00.000000000+00:00"),
        (1, "2024-11-03T06:30:00.000000000+00:00"),
    ]:
        cases.append(
            case(
                f"DST重复/fold={fold}",
                "datetime_to_timestamp",
                {
                    "date": "2024-11-03T01:30:00",
                    "timezone": "America/New_York",
                    "fold": fold,
                    "unit": "seconds",
                },
                expected={"instant.utc": utc, "instant.fold": fold},
            )
        )
    start = {"date": "2024-03-10T01:30:00", "timezone": "America/New_York"}
    end = {"date": "2024-03-10T03:30:00", "timezone": "America/New_York"}
    for label, a, b, expected in [
        ("正差", start, end, "3600"),
        ("负差", end, start, "-3600"),
        ("零差", start, start, "0"),
    ]:
        cases.append(
            case(
                f"时间差/DST/{label}",
                "time_difference",
                {"start": a, "end": b, "unit": "seconds"},
                expected={"duration": expected},
            )
        )
    for date, seconds in [
        ("0001-01-01T00:00:00Z", "-62135596800"),
        ("9999-12-31T23:59:59Z", "253402300799"),
    ]:
        cases.append(
            case(
                f"日期范围/{date[:4]}",
                "datetime_to_timestamp",
                {"date": date, "unit": "seconds"},
                expected={"timestamp": seconds},
            )
        )
    cases.append(
        case(
            "闰年/有效",
            "datetime_to_timestamp",
            {"date": "2024-02-29T00:00:00Z", "unit": "seconds"},
            expected={"timestamp": "1709164800"},
        )
    )
    for index, (date, extra) in enumerate(
        [
            ("2024-02-30T00:00:00Z", {}),
            ("2023-02-29T00:00:00Z", {}),
            ("2024-01-01T00:00:60Z", {}),
            ("2024-01-01", {}),
            ("2024-01-01T00:00:00.1234567890Z", {}),
            ("2024-01-01T00:00:00+08:60", {}),
            ("2024-01-01T00:00:00+24:00", {}),
            ("2024-01-01T00:00:00+00:00:60", {}),
            ("2024-01-01T00:00:00Z", {"timezone": "UTC"}),
            ("2024-01-01T00:00:00Z", {"fold": 0}),
            ("2024-01-01T00:00:00", {"timezone": "UTC", "fold": 0}),
            ("2024-01-01T00:00:00", {"timezone": "UTC", "fold": False}),
            ("2024-01-01T00:00:00", {"timezone": "Missing/Zone"}),
            ("2024-01-01T00:00:00", {"timezone": "../etc/passwd"}),
            ("2024-01-01T00:00:00", {"timezone": "localtime"}),
            ("2024-01-01T00:00:00", {"timezone": "right/UTC"}),
        ]
    ):
        cases.append(
            case(
                f"日期/非法/{index}",
                "datetime_to_timestamp",
                {"date": date, "unit": "seconds", **extra},
                "INVALID_INPUT",
            )
        )
    for index, stamp in enumerate(["1.2", "1e3", " 1", "９", "1" * 31, 10**25, True, 1.1]):
        cases.append(
            case(
                f"时间戳/非法/{index}",
                "timestamp_to_datetime",
                {"timestamp": stamp, "unit": "seconds"},
                "INVALID_INPUT",
            )
        )
    cases.append(case("当前时间/单位缺失", "time_now", {}, "INVALID_INPUT"))
    cases.append(
        case(
            "时区转换/展示越界",
            "convert_timezone",
            {"date": "0001-01-01T00:00:00Z", "target_timezone": "America/New_York"},
            "INVALID_INPUT",
        )
    )
    small = {
        "start": {"date": "1970-01-01T00:00:00.000000002Z"},
        "end": {"date": "1970-01-01T00:00:00.000000001Z"},
    }
    cases.append(
        case(
            "时间差/纳秒",
            "time_difference",
            {**small, "unit": "nanoseconds"},
            expected={"duration": "-1", "duration_nanoseconds": "-1"},
        )
    )
    cases.append(
        case(
            "时间差/精度损失",
            "time_difference",
            {**small, "unit": "microseconds"},
            "PRECISION_LOSS",
        )
    )
    cases.append(
        case(
            "时间差/floor余数",
            "time_difference",
            {**small, "unit": "microseconds", "precision": "floor"},
            expected={"duration": "-1", "remainder_nanoseconds": 999},
        )
    )
    return cases
