"""FastMCP imports with narrowly scoped compatibility warning handling."""

import warnings
from contextlib import contextmanager

from authlib.deprecate import AuthlibDeprecationWarning


@contextmanager
def sdk_import_warnings():
    # FastMCP 2.14.7 eagerly imports Authlib's legacy auth adapters even for offline stdio.
    # Keep this local to imports: unrelated messages, modules and runtime warnings stay visible.
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message=r"^authlib\.jose module is deprecated, please use joserfc instead\."
            r"\nIt will be compatible before version 2\.0\.0\.$",
            category=AuthlibDeprecationWarning,
            module=r"^fastmcp\.server\.auth\.providers\.jwt$",
        )
        warnings.filterwarnings(
            "ignore",
            message=r"^The httpx module is deprecated; please use httpx2 instead\.$",
            category=AuthlibDeprecationWarning,
            module=r"^authlib\.integrations\.httpx_client\.assertion_client$",
        )
        yield


with sdk_import_warnings():
    from fastmcp import FastMCP as FastMCP
    from fastmcp.exceptions import ToolError as ToolError
    from fastmcp.server.middleware import Middleware as Middleware
