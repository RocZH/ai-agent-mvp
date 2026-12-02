import sys
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any, Sequence

from deepagents import create_deep_agent
from deepagents.backends import LocalShellBackend
from deepagents.middleware.skills import SkillsMiddleware
from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.runtime import Runtime

from core.config import settings
from core.logger import logger
from core.tools import LOCAL_TOOLS_REGISTRY

# 项目根目录将会作为 Backend 的虚拟根目录
ROOT_DIR = Path(__file__).resolve().parent.parent

# 配置系统提示词（SYSTEM_PROMPT），规范并发调用与技能输出模板
SYSTEM_PROMPT = """你是一个高效、严谨的智能助手。
工作准则：
1. 【严禁凭空捏造】你没有任何关于当前时间、日期、天气或用户地理位置的内置记忆。凡涉及此类实时信息，必须先调用 `read_file` 读取 `.agents/skills/` 下对应的 `SKILL.md`，并严格按手册步骤调用工具获取真实数据。
2. 当多个工具调用之间没有前后数据依赖时（例如同时读取多个技能文档、或同时查询日期与城市），请在同一轮推理中一次性并发调用所有独立工具，以减少等待时间。
3. 严格遵守已激活技能（SKILL.md）及其 references/、assets/ 中规定的输出模板，不要添加多余寒暄。
"""


async def build_agent(exit_stack: AsyncExitStack):
	"""组装并返回配置好 MCP 懒加载、HITL 断点与 SQLite 持久化的 Deep Agent"""
	if not settings.openai_api_key:
		raise RuntimeError("未检测到 OPENAI_API_KEY，请先在 .env 文件中配置！")

	# 1. 初始化 SQLite 异步持久化 Checkpointer（AsyncSqliteSaver，并由外部 AsyncExitStack 托管其的生命周期，避免数据库连接的提前关闭或泄漏）
	db_path = ROOT_DIR / settings.checkpoint_db_path
	db_path.parent.mkdir(parents=True, exist_ok=True)
	checkpointer = await exit_stack.enter_async_context(
		AsyncSqliteSaver.from_conn_string(str(db_path))
	)
	logger.info("持久化状态库已就绪: {}", db_path)

	# 2. 配置 MultiServerMCPClient 连接 Weather (HTTP + Bearer Token) 与 Public (Stdio) 两个 MCP 服务端，并提取工具列表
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

	all_mcp_tools = await mcp_client.get_tools()
	mcp_tools_by_server: dict[str, list[BaseTool]] = {
		"weather": [t for t in all_mcp_tools if t.name.startswith("weather_")],
		"public": [t for t in all_mcp_tools if t.name.startswith("public_")],
	}
	logger.info(
		"MCP 懒加载工具池注册完成（首轮零暴露）: {}",
		{k: [t.name for t in v] for k, v in mcp_tools_by_server.items()},
	)

	# 3. 定义解析器 tools_resolver 按需解析本地工具与 MCP 工具组。集成 SkillsMiddleware，
	# 在执行 read_file(".../SKILL.md") 调用动作时，或是在每次调用大模型前都会重新扫描当前会话历史里已读取过的 SKILL.md ，
	# 被动唤醒，自动从 metadata 里读取 include_tools 这一个字段并按空格拆分，并动态回调如下解锁本地或 MCP 工具
	def tools_resolver(name: str, runtime: Runtime[Any]) -> Sequence[BaseTool]:
		if name in LOCAL_TOOLS_REGISTRY:
			logger.info("懒加载触发 | 解锁本地工具: [{}]", name)
			return [LOCAL_TOOLS_REGISTRY[name]]
		if name.startswith("server:"):
			server_name = name.removeprefix("server:")
			tools = sorted(mcp_tools_by_server.get(server_name, []), key=lambda t: t.name)
			logger.info("懒加载触发 | 解锁 MCP 组: {} -> {}", server_name, [t.name for t in tools])
			return tools
		return []

	# 4. 初始化大模型 ChatOpenAI 与提供 read_file + 向模型暴露 execute 命令执行工具的本地后端 LocalShellBackend
	llm = ChatOpenAI(
		model=settings.model_name,
		api_key=settings.openai_api_key,
		base_url=settings.openai_base_url,
		temperature=0,
		max_tokens=131072,  # 对齐非思考模式下的 max_completion_tokens 上调
		extra_body={
			"enable_thinking": False,  # <-- 关闭思考模式
			"prompt_cache_options": {"mode": "implicit"},  # <-- 开启自动缓存
		},
	)
	backend = LocalShellBackend(root_dir=str(ROOT_DIR), virtual_mode=True)

	# 5. 组装 Deep Agent（全局 tools=[] 实现首轮零暴露，所有业务工具按需懒加载），集成 SkillsMiddleware（绑定 tools_resolver）
	# ，配置工具 get_location 位置 HITL 断点以及持久化 checkpointer。
	agent = create_deep_agent(
		model=llm,
		tools=[],
		system_prompt=SYSTEM_PROMPT,
		backend=backend,
		middleware=[
			SkillsMiddleware(
				backend=backend,
				sources=[".agents/skills/"],
				tools=tools_resolver,
			)
		],
		interrupt_on={
			"get_location": {
				"allowed_decisions": ["approve", "edit", "reject"],
			}
		},
		checkpointer=checkpointer,
	)
	return agent
