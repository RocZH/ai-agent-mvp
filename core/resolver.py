from typing import Any, Sequence

from langchain_core.tools import BaseTool
from langgraph.runtime import Runtime

from core.logger import logger


class SkillToolResolver:
	"""按需解析本地工具与 MCP 工具组，供 SkillsMiddleware(tools=...) 使用。

	SkillsMiddleware 读取已读过的 SKILL.md 的 metadata.include_tools（空格分隔），
	对其中每个名字回调本对象：
	- 本地工具名 -> 从本地注册表返回对应工具
	- "server:<name>" -> 返回该 MCP 服务的全部工具（按名称排序）
	- 其他 -> 返回空列表
	"""

	def __init__(
		self,
		local_registry: dict[str, BaseTool],
		mcp_tools_by_server: dict[str, list[BaseTool]],
	) -> None:
		self._local_registry = local_registry
		self._mcp_tools_by_server = mcp_tools_by_server
		self._warned_empty: set[str] = set()

	def can_resolve(self, name: str) -> bool:
		"""判断 include_tools 中的一个名字是否有效（无日志，供启动自检使用）。

		本地工具需已注册；server:<name> 只要该 MCP 服务已配置即视为有效——
		服务暂时不可用（工具为空）是运行状态问题，不是技能配置写错。
		"""
		if name in self._local_registry:
			return True
		if name.startswith("server:"):
			return name.removeprefix("server:") in self._mcp_tools_by_server
		return False

	def __call__(self, name: str, runtime: Runtime[Any]) -> Sequence[BaseTool]:
		if name in self._local_registry:
			logger.info("懒加载触发 | 解锁本地工具: [{}]", name)
			return [self._local_registry[name]]
		if name.startswith("server:"):
			server_name = name.removeprefix("server:")
			tools = sorted(self._mcp_tools_by_server.get(server_name, []), key=lambda t: t.name)
			logger.info("懒加载触发 | 解锁 MCP 组: {} -> {}", server_name, [t.name for t in tools])
			if not tools and server_name not in self._warned_empty:
				self._warned_empty.add(server_name)
				logger.warning("MCP 服务 {} 当前没有可用工具（启动时加载失败或未配置），依赖它的技能步骤将无法执行", server_name)
			return tools
		return []
