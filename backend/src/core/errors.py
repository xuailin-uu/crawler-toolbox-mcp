from typing import Literal

ErrorCode = Literal[
    "INVALID_INPUT",
    "UNSUPPORTED_INPUT",
    "DUPLICATE_KEY",
    "INPUT_LIMIT",
    "DEPTH_LIMIT",
    "NODE_LIMIT",
    "ITEM_LIMIT",
    "OUTPUT_LIMIT",
    "TIMEOUT",
    "BUSY",
    "RESOURCE_LIMIT",
    "INTERNAL_ERROR",
    "AMBIGUOUS_TIME",
    "NONEXISTENT_TIME",
    "PRECISION_LOSS",
    "AUTHENTICATION_FAILED",
]


class ToolboxError(Exception):
    """A safe error: never include user text, credential values or parser exceptions."""

    def __init__(self, code: ErrorCode, message: str):
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")
