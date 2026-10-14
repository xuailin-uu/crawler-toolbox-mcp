"""批量验证已启动的本机 HTTP MCP；不负责启动、停止或重启服务。"""

import argparse
import asyncio
import json
from collections import Counter
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator

from backend.src.api.sdk import sdk_import_warnings
from scripts.call_cases import build_cases
from scripts.crypto_cases import prepare_sample

with sdk_import_warnings():
    from fastmcp import Client


class CheckFailure(Exception):
    """Only controlled diagnostics are allowed in the public batch report."""


def _value(data, path):
    for key in path.split("."):
        data = data[int(key)] if isinstance(data, list) else data[key]
    return data


def _check(case, result, output_validator):
    if case.error:
        if not result.isError:
            raise CheckFailure(f"预期工具错误 {case.error}，实际成功")
        detail = "\n".join(item.text for item in result.content if item.type == "text")
        if case.error + ":" not in detail:
            raise CheckFailure(f"工具错误分类与预期 {case.error} 不一致")
        if "private-" in detail:
            raise CheckFailure("错误正文回显了敏感测试标记")
        return
    if result.isError:
        raise CheckFailure("预期成功，实际工具执行失败")
    data = result.structuredContent
    output_validator.validate(data)
    if json.loads(result.content[0].text) != data:
        raise CheckFailure("content 与 structuredContent 不一致")
    for path, expected in case.expected.items():
        if _value(data, path) != expected:
            raise CheckFailure(f"结果字段 {path} 与预期不一致")
    for fragment in case.contains:
        if fragment not in data["text"]:
            raise CheckFailure("格式化输出未保留预期片段")
    if case.tool == "time_now":
        factors = {"seconds": 10**9, "milliseconds": 10**6, "microseconds": 1000, "nanoseconds": 1}
        value = int(data["timestamp"]) * factors[data["unit"]] + data["remainder_nanoseconds"]
        if value != int(data["instant"]["epoch_nanoseconds"]):
            raise CheckFailure("当前时间整数值与余数不一致")
    if case.tool == "regex_templates":
        if len(data["templates"]) != 10 or len({item["id"] for item in data["templates"]}) != 10:
            raise CheckFailure("模板数量或唯一性不一致")


async def run_suite(client, cases=None, *, verbose=True, show_results=False, call_timeout=15):
    cases = build_cases() if cases is None else cases
    tools = {tool.name: tool for tool in await client.list_tools()}
    passed, failures = 0, []
    validators = {}
    if verbose:
        print(f"发现 {len(tools)} 个工具，准备执行 {len(cases)} 个用例。")
    for index, case in enumerate(cases, 1):
        try:
            if case.tool not in tools:
                raise CheckFailure("服务缺少该工具；请确认运行的是更新后的服务")
            tool = tools[case.tool]
            if case.tool not in validators:
                Draft202012Validator.check_schema(tool.inputSchema)
                Draft202012Validator.check_schema(tool.outputSchema)
                validators[case.tool] = (
                    Draft202012Validator(tool.inputSchema),
                    Draft202012Validator(tool.outputSchema),
                )
            input_validator, output_validator = validators[case.tool]
            arguments = case.arguments if case.arguments is not None else {"request": case.request}
            if not case.error:
                input_validator.validate(arguments)
            async with asyncio.timeout(call_timeout):
                if case.tool == "aes_gcm_encrypt" and not case.error:
                    arguments = {
                        "request": await prepare_sample(
                            client.call_tool_mcp, case.tool, case.request
                        )
                    }
                result = await client.call_tool_mcp(case.tool, arguments)
            _check(case, result, output_validator)
            passed += 1
            if verbose:
                kind = f"预期错误 {case.error}" if case.error else "成功"
                print(f"[{index}/{len(cases)}] PASS {case.name} ({kind})", flush=True)
                if show_results:
                    data = (
                        {"expected_error": case.error} if case.error else result.structuredContent
                    )
                    if case.tool == "generate_key" and not case.error:
                        data = {**data, "key": "[redacted]"}
                    preview = json.dumps(data, ensure_ascii=False)
                    print(preview[:1500] + ("… [预览截断]" if len(preview) > 1500 else ""))
        except Exception as error:
            # SDK/network/schema errors may contain values; expose only controlled assertion text.
            reason = str(error) if isinstance(error, CheckFailure) else type(error).__name__
            failures.append({"case": case.name, "tool": case.tool, "reason": reason})
            if verbose:
                print(f"[{index}/{len(cases)}] FAIL {case.name}: {reason}", flush=True)
    summary = {
        "total": len(cases),
        "passed": passed,
        "failed": len(failures),
        "success_cases": sum(case.error is None for case in cases),
        "expected_error_cases": sum(case.error is not None for case in cases),
        "failures": failures,
    }
    if verbose:
        print("汇总：" + json.dumps(summary, ensure_ascii=False))
    return summary


def _local_url(value):
    try:
        parsed = urlsplit(value)
        valid = parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost", "::1")
        valid = valid and not (
            parsed.username or parsed.password or parsed.query or parsed.fragment
        )
        valid = valid and (parsed.port is None or 1 <= parsed.port <= 65535)
    except ValueError:
        valid = False
    if not valid:
        raise argparse.ArgumentTypeError("仅接受无凭据的本机 HTTP MCP 地址。")
    return value


def options():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", type=_local_url, default="http://127.0.0.1:8081/streamable")
    parser.add_argument(
        "--tool", action="append", choices=sorted({case.tool for case in build_cases()})
    )
    parser.add_argument(
        "--group", choices=["formatting", "time", "regex", "requests", "codecs", "crypto"]
    )
    parser.add_argument("--list", action="store_true", help="仅列出用例，不连接服务。")
    parser.add_argument(
        "--show-results", action="store_true", help="打印公开样本结果预览，最多1500字符。"
    )
    return parser.parse_args()


async def main():
    args = options()
    cases = [
        case
        for case in build_cases()
        if (not args.tool or case.tool in args.tool)
        and (not args.group or case.group == args.group)
    ]
    if not cases:
        print("筛选后没有用例。")
        return 2
    if args.list:
        for case in cases:
            print(f"{case.tool}: {case.name} ({case.error or '成功'})")
        print(f"共 {len(cases)} 项；分组：{dict(Counter(case.group for case in cases))}")
        return 0
    try:
        async with asyncio.timeout(300), Client(args.url) as client:
            summary = await run_suite(client, cases, show_results=args.show_results)
    except Exception as error:
        print(f"客户端连接或批量执行失败：{type(error).__name__}。请确认本机服务已启动。")
        return 1
    return 1 if summary["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
