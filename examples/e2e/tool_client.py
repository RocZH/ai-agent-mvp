import httpx

from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.helpers import new_text_message
from a2a.types import Role, SendMessageRequest, Task, TaskState
from langchain_core.tools import StructuredTool

from core.logger import logger


class MVPClient:
	"""A2A 客户端封装（服务发现 + 任务委托 + 工具导出）。"""

	def __init__(
		self,
		base_url: str | None = None,
		token: str | None = None,
	) -> None:
		self.base_url = base_url
		self.token = token

		self._httpx_client: httpx.AsyncClient | None = None
		self._a2a_client = None
		self.card = None

	async def __aenter__(self) -> "MVPClient":
		if not self.token:
			raise RuntimeError("未配置 A2A_SERVER_TOKEN，无法连接远端 A2A 服务！")

		self._httpx_client = httpx.AsyncClient(
			headers={"Authorization": f"Bearer {self.token}"},
			timeout=60.0,
		)
		resolver = A2ACardResolver(httpx_client=self._httpx_client, base_url=self.base_url)
		self.card = await resolver.get_agent_card()
		self._a2a_client = ClientFactory(ClientConfig(httpx_client=self._httpx_client)).create(self.card)
		logger.info("MVPClient 已连接并发现远端智能体: {}", self.card.name)
		return self

	async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
		if self._httpx_client is not None:
			await self._httpx_client.aclose()

	async def _send_and_get_task(self, message) -> Task:
		"""消费 a2a-sdk v1.4+ send_message 返回的异步生成器，提取最终 Task 对象。"""
		task: Task | None = None
		async for event in self._a2a_client.send_message(SendMessageRequest(message=message)):
			# a2a-sdk v1.x 流式事件通常为 (Task, UpdateEvent) 元组或直接包含 task 属性的对象
			if isinstance(event, tuple):
				task = event[0]
			elif hasattr(event, "task") and event.task is not None:
				task = event.task
			elif isinstance(event, Task):
				task = event

		if task is None:
			raise RuntimeError("A2A 服务端未返回有效的 Task 对象")
		return task

	async def send_task(self, query: str, auto_approve: bool = False) -> str:
		"""发送自然语言任务至远端智能体；遇到 HITL 挂起时默认交由人工确认。"""
		if self._a2a_client is None:
			raise RuntimeError("MVPClient 尚未初始化，请通过 `async with MVPClient() as client:` 使用")

		task = await self._send_and_get_task(
			new_text_message(query, role=Role.ROLE_USER)
		)

		# 远端触发敏感操作审批挂起（INPUT_REQUIRED）
		if task.status.state == TaskState.TASK_STATE_INPUT_REQUIRED:
			if auto_approve:
				decision = "approve"
			else:
				# 真实交由当前宿主终端的人类用户决策
				prompt_msg = task.status.message.parts[0].text if (
					task.status.message and task.status.message.parts) else "远端请求敏感位置授权"
				print(f"\n⚠️  [远端 A2A 权限审批] {prompt_msg}")
				ans = input("是否允许远端智能体获取位置信息？(y/n): ").strip().lower()
				decision = "approve" if ans in {"y", "yes", "approve"} else "reject"

			resume_msg = new_text_message(
				decision,
				role=Role.ROLE_USER,
				context_id=task.context_id,
				task_id=task.id,
			)
			task = await self._send_and_get_task(resume_msg)

		if task.artifacts and task.artifacts[0].parts:
			return task.artifacts[0].parts[0].text
		return str(task.status)

	def as_tool(self) -> StructuredTool:
		"""将当前已发现的远端 A2A 智能体导出为 LangChain StructuredTool。"""
		if self.card is None:
			raise RuntimeError("尚未拉取 AgentCard，请在进入 async with 上下文后调用 as_tool()")

		skills_summary = "\n".join(f"- {s.name}: {s.description}" for s in self.card.skills)
		safe_tool_name = f"delegate_to_{self.card.name.lower().replace(' ', '_')}"
		description = (
			f"将专业任务委托给远端智能体【{self.card.name}】处理（{self.card.description}）。\n"
			f"通过 Agent Card 自动发现其具备以下技能：\n{skills_summary}"
		)

		return StructuredTool.from_function(
			coroutine=self.send_task,
			name=safe_tool_name,
			description=description,
		)
