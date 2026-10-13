import subprocess
import sys
import warnings

from authlib.deprecate import AuthlibDeprecationWarning

from backend.src.api.sdk import sdk_import_warnings


def test_only_known_sdk_import_warnings_are_filtered():
    jose = (
        "authlib.jose module is deprecated, please use joserfc instead."
        "\nIt will be compatible before version 2.0.0."
    )
    httpx = "The httpx module is deprecated; please use httpx2 instead."
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        before = warnings.filters.copy()
        with sdk_import_warnings():
            for message, module in [
                (jose, "fastmcp.server.auth.providers.jwt"),
                (httpx, "authlib.integrations.httpx_client.assertion_client"),
                ("new auth deprecation", "fastmcp.server.auth.providers.jwt"),
                (jose, "another.module"),
            ]:
                warnings.warn_explicit(
                    message,
                    AuthlibDeprecationWarning,
                    filename="fixture.py",
                    lineno=1,
                    module=module,
                )
            warnings.warn_explicit(
                "unrelated runtime warning",
                RuntimeWarning,
                filename="fixture.py",
                lineno=1,
                module="fastmcp.server.auth.providers.jwt",
            )
        assert warnings.filters == before
        warnings.warn_explicit(
            jose,
            AuthlibDeprecationWarning,
            filename="fixture.py",
            lineno=1,
            module="fastmcp.server.auth.providers.jwt",
        )
    assert [str(item.message) for item in seen] == [
        "new auth deprecation",
        jose,
        "unrelated runtime warning",
        jose,
    ]


def test_fresh_server_import_does_not_emit_authlib_warnings():
    result = subprocess.run(
        [sys.executable, "-c", "import backend.src.api.server"],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    assert result.stdout == ""
    assert "AuthlibDeprecationWarning" not in result.stderr
