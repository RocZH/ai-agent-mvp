from contextlib import AsyncExitStack

from deepagents import create_deep_agent
from deepagents.backends import LocalShellBackend
from deepagents.middleware.skills import SkillsMiddleware

from core.config import settings
from core.hitl import HITL_RULES
from core.llm import build_llm
from core.mcp_pool import McpToolPool
from core.paths import ROOT_DIR, SKILLS_DIR
from core.persistence import build_checkpointer
from core.prompts import SYSTEM_PROMPT
from core.resolver import SkillToolResolver
from core.skill_check import check_skills
from core.tools import LOCAL_TOOLS_REGISTRY


async def build_agent(exit_stack: AsyncExitStack):
	"""组装并返回配置好 MCP 懒加载、HITL 断点与 SQLite 持久化的 Deep Agent"""
	if not settings.openai_api_key:
		raise RuntimeError("未检测到 OPENAI_API_KEY，请先在 .env 文件中配置！")

	# 1. SQLite 异步持久化 Checkpointer
	checkpointer = await build_checkpointer(exit_stack)

	# 2. MCP 工具池（Weather: HTTP + Bearer Token；Public: Stdio），按服务分组，首轮零暴露
	mcp_pool = await McpToolPool.from_settings()

	# 3. 技能工具解析器（本地工具 + MCP 工具组），由 SkillsMiddleware 按 SKILL.md 的 include_tools 回调
	tools_resolver = SkillToolResolver(LOCAL_TOOLS_REGISTRY, mcp_pool.tools_by_server)

	# 3.1 启动自检：SKILL.md 的 include_tools 必须都能解析成工具，否则在启动阶段就失败（运行时写错名字只会静默失效）
	check_skills(SKILLS_DIR, tools_resolver.can_resolve)

	# 4. 大模型与提供 read_file + execute 命令执行工具的本地后端 LocalShellBackend
	llm = build_llm()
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
		interrupt_on=HITL_RULES,
		checkpointer=checkpointer,
	)
	return agent
