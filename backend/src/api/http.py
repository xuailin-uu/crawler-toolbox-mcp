"""Loopback-only HTTP transport boundaries; no business parsing in this layer."""

import os

from mcp.server.transport_security import RequestBodyLimitMiddleware
from pydantic import BaseModel, Field
from starlette.datastructures import Headers
from starlette.middleware import Middleware
from starlette.responses import PlainTextResponse


class HttpLimits(BaseModel):
    max_body_bytes: int = Field(default=1048576, ge=1024, le=8388608)
    max_connections: int = Field(default=32, ge=4, le=128)


def load_http_limits() -> HttpLimits:
    values = {}
    for field in HttpLimits.model_fields:
        value = os.environ.get(f"TOOLBOX_HTTP_{field.upper()}")
        if value is not None:
            values[field] = value
    try:
        return HttpLimits.model_validate(values)
    except ValueError:
        raise ValueError("Invalid TOOLBOX HTTP configuration") from None


class LocalHttpBoundary:
    def __init__(self, app, port: int):
        self.app = app
        self.hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        self.origins = {f"http://{host}" for host in self.hosts}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        if headers.getlist("host") not in [[host] for host in self.hosts]:
            return await PlainTextResponse("Invalid Host", status_code=421)(scope, receive, send)
        origins = headers.getlist("origin")
        if origins and (len(origins) != 1 or origins[0] not in self.origins):
            return await PlainTextResponse("Invalid Origin", status_code=403)(scope, receive, send)
        # No CORS permission for other sites and no credentials/query content in diagnostics.
        return await self.app(scope, receive, send)


def http_middleware(port: int, limits: HttpLimits) -> list[Middleware]:
    return [
        Middleware(LocalHttpBoundary, port=port),
        Middleware(RequestBodyLimitMiddleware, max_body_size=limits.max_body_bytes),
    ]
