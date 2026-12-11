from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Unit = Literal["seconds", "milliseconds", "microseconds", "nanoseconds"]


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class TimeOptions(StrictInput):
    timezone: str = Field(default="UTC", min_length=1, max_length=128)
    unit: Unit = Field(description="显式时间单位；不按位数猜测。")
    precision: Literal["reject", "floor"] = Field(
        default="reject", description="不能整除目标单位时拒绝，或向负无穷取整并返回纳秒余数。"
    )


class NowInput(TimeOptions):
    precision: Literal["reject", "floor"] = Field(
        default="floor", description="默认向负无穷取整，返回余数和完整纳秒时间点。"
    )


class TimestampInput(StrictInput):
    timestamp: int | str = Field(description="整数或十进制整数字符串；不接受浮点数。")
    unit: Unit
    timezone: str = Field(default="UTC", min_length=1, max_length=128)

    @field_validator("timestamp")
    @classmethod
    def bound_timestamp(cls, value):
        if isinstance(value, int) and abs(value) >= 10**30:
            raise ValueError("Integer timestamp exceeds 30 digits")
        return value


class DatePoint(StrictInput):
    date: str = Field(
        min_length=1,
        max_length=64,
        description="YYYY-MM-DD[T或空格]HH:MM:SS，最多9位小数，可带 Z 或 ±HH:MM[:SS]。",
    )
    timezone: str | None = Field(default=None, min_length=1, max_length=128)
    fold: Literal[0, 1] | None = Field(
        default=None, description="仅重复的本地时间选择 fold 0/1；其他时间禁止设置。"
    )

    @field_validator("fold", mode="before")
    @classmethod
    def strict_fold(cls, value):
        if value is not None and type(value) is not int:
            raise ValueError("fold must be an integer")
        return value


class DateTimestampInput(DatePoint):
    unit: Unit
    precision: Literal["reject", "floor"] = "reject"


class TimezoneInput(DatePoint):
    target_timezone: str = Field(min_length=1, max_length=128)


class DifferenceInput(StrictInput):
    start: DatePoint
    end: DatePoint
    unit: Unit
    precision: Literal["reject", "floor"] = "reject"


class Instant(BaseModel):
    date: str
    utc: str
    timezone: str
    timezone_source: str
    fold: int
    epoch_nanoseconds: str
    submicrosecond_nanoseconds: int


class TimeResult(BaseModel):
    operation: str
    instant: Instant
    timestamp: str | None = None
    unit: Unit | None = None
    remainder_nanoseconds: int = 0


class DifferenceResult(BaseModel):
    operation: Literal["time_difference"] = "time_difference"
    start: Instant
    end: Instant
    duration: str
    unit: Unit
    duration_nanoseconds: str
    remainder_nanoseconds: int
