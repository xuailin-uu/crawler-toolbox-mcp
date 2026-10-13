"""连接已启动的本机 HTTP MCP，不负责启动或关闭服务。"""

import asyncio

from backend.src.api.sdk import sdk_import_warnings

with sdk_import_warnings():
    from fastmcp import Client


async def main():
    async with asyncio.timeout(30), Client("http://127.0.0.1:8081/streamable") as client:
        print("可用工具：", [tool.name for tool in await client.list_tools()])
        request = {"text": '{"name":"中文","items":[1,2]}', "indent": 2}
        result = await client.call_tool_mcp("format_json", {"request": request})
        if result.isError:
            raise RuntimeError(result.content[0].text)
        print("调用结果：\n" + result.structuredContent["text"])


if __name__ == "__main__":
    asyncio.run(main())
