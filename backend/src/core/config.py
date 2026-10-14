import os

from pydantic import BaseModel, ConfigDict, Field


class Limits(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    max_input_bytes: int = Field(default=131072, ge=1, le=1048576)
    max_output_bytes: int = Field(default=1048576, ge=1, le=8388608)
    max_depth: int = Field(default=64, ge=1, le=100)
    max_nodes: int = Field(default=10000, ge=1, le=100000)
    max_items: int = Field(default=1000, ge=1, le=10000)
    timeout_seconds: float = Field(default=5, gt=0, le=60)
    max_concurrency: int = Field(default=2, ge=1, le=16)
    memory_mb: int = Field(default=256, ge=128, le=1024)
    regex_timeout_seconds: float = Field(default=0.5, gt=0, le=10)
    aes_max_keys: int = Field(default=1024, ge=1, le=10000)
    aes_max_calls: int = Field(default=1048576, ge=1, le=1048576)
    aes_key_ttl_seconds: int = Field(default=86400, ge=1, le=86400)


def load_limits() -> Limits:
    values = {}
    for name in Limits.model_fields:
        value = os.environ.get(f"TOOLBOX_{name.upper()}")
        if value is not None:
            values[name] = value
    try:
        return Limits.model_validate(values)
    except ValueError:
        # Validation details can contain environment values; keep diagnostics bounded and safe.
        raise ValueError("Invalid TOOLBOX resource configuration") from None
