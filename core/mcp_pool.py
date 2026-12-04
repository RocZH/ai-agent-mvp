import sys

from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient

from core.config import settings
from core.logger import logger
from core.paths import ROOT_DIR


def describe_error(exc: BaseException) -> str:
	"""把 ExceptionGroup 展开成叶子异常的一行描述（MCP 连接失败时外层只是 ExceptionGroup，看不出原因）。"""
	leaves: list[BaseException] = []
	stack = [exc]
	while stack:
		e = stack.pop(0)
		children = getattr(e, "exceptions", None)
		if children:
			stack = list(children) + stack
		else:
			leaves.append(e)
	parts = []
	for e in leaves:
		lines = str(e).strip().splitlines()
		parts.append(f"{type(e).__name__}: {lines[0][:200]}" if lines else type(e).__name__)
	return "; ".join(parts)


class McpToolPool:
	"""MCP 工具池：连接 weather / public 两个 MCP 服务端，按服务分组保存工具（供懒加载查表）。

	各服务独立加载：某个服务不可用只会让它自己的工具缺席（tools_by_server[name] == []，原因记录在 errors），
	不会连带拖垮其他服务或整个启动。注意：工具列表在启动时一次性确定，服务事后恢复需要重启才会重新发现。
	"""

	def __init__(self, tools_by_server: dict[str, list[BaseTool]], errors: dict[str, str] | None = None) -> None:
		self.tools_by_server = tools_by_server
		self.errors = errors or {}

	@classmethod
	async def from_settings(cls) -> "McpToolPool":
		# 配置 MultiServerMCPClient 连接 Weather (HTTP + Bearer Token) 与 Public (Stdio) 两个 MCP 服务端，并提取工具列表
		# 并通过 tool_name_prefix=True 自动加前缀（如：weather_、public_）做命名空间隔离
		mcp_client = MultiServerMCPClient(
			{
				"weather": {
					"transport": "streamable_http",
					"url": settings.weather_mcp_url,
					"headers": {
						"Authorization": f"Bearer {settings.weather_mcp_token}"
					},
				},
				"public": {
					"transport": "stdio",
					"command": sys.executable,
					"args": [str(ROOT_DIR / "mcp_servers" / "public_server.py")],
				},
			},
			tool_name_prefix=True,
		)

		mcp_tools_by_server: dict[str, list[BaseTool]] = {}
		errors: dict[str, str] = {}
		for server_name in mcp_client.connections:
			try:
				mcp_tools_by_server[server_name] = await mcp_client.get_tools(server_name=server_name)
			except Exception as exc:  # MCP 连接失败多为 ExceptionGroup，同样属于 Exception
				reason = describe_error(exc)
				errors[server_name] = reason
				mcp_tools_by_server[server_name] = []
				logger.error("MCP 服务 {} 加载失败，已跳过（本次运行其工具不可用）| 原因: {}", server_name, reason)
		logger.info(
			"MCP 懒加载工具池注册完成（首轮零暴露）: {}",
			{k: [t.name for t in v] for k, v in mcp_tools_by_server.items()},
		)
		return cls(mcp_tools_by_server, errors)
