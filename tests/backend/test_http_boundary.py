import asyncio

import httpx
import pytest

from backend.src.api.http import HttpLimits, LocalHttpBoundary, load_http_limits


def test_http_config_validation_does_not_echo_values(monkeypatch):
    monkeypatch.setenv("TOOLBOX_HTTP_MAX_BODY_BYTES", "2048")
    assert load_http_limits().max_body_bytes == 2048
    monkeypatch.setenv("TOOLBOX_HTTP_MAX_BODY_BYTES", "private-config-marker")
    with pytest.raises(ValueError) as error:
        load_http_limits()
    assert "private-config-marker" not in str(error.value)
    assert HttpLimits().max_connections == 32


def test_http_boundary_rejects_duplicate_host_and_origin():
    async def exercise():
        async def app(scope, receive, send):
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"ok"})

        transport = httpx.ASGITransport(app=LocalHttpBoundary(app, port=8081))
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1:8081"
        ) as client:
            assert (await client.get("/")).status_code == 200
            assert (
                await client.get("/", headers={"Origin": "http://localhost:8081"})
            ).status_code == 200
            assert (
                await client.get("/", headers=[("Host", "127.0.0.1:8081"), ("Host", "evil.test")])
            ).status_code == 421
            assert (
                await client.get(
                    "/",
                    headers=[("Origin", "http://localhost:8081"), ("Origin", "http://evil.test")],
                )
            ).status_code == 403

    asyncio.run(exercise())
