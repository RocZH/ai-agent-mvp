from contextlib import AsyncExitStack, asynccontextmanager

from a2a.helpers import new_task_from_user_message, new_text_message
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater
from a2a.types import Part, TaskState
from starlette.applications import Starlette
from starlette.responses import JSONResponse
import uvicorn

from adapters.a2a.card import build_agent_card
from core.agent_builder import build_agent
from core.config import settings
from core.hitl import (
	approve_decision,
	build_resume_command,
	extract_action_requests,
	reject_decision,
)
from core.logger import logger
from core.paths import SKILLS_DIR


class BearerAuthASGIMiddleware:
	"""纯 ASGI Bearer Token 鉴权中间件"""

	def __init__(self, app, token: str) -> None:
		self.app = app
		self.token = token

	async def __call__(self, scope, receive, send) -> None:
		if scope["type"] == "http":
			headers = dict(scope.get("headers", []))
			auth = headers.get(b"authorization", b"").decode("utf-8")
			if auth != f"Bearer {self.token}":
				logger.warning("拒绝未授权 A2A 请求 | path={}", scope.get("path"))
				resp = JSONResponse({"error": "Unauthorized: Invalid A2A Token"}, status_code=401)
				await resp(scope, receive, send)
				return
		await self.app(scope, receive, send)


class DeepAgentA2AExecutor(AgentExecutor):
	def __init__(self, agent=None) -> None:
		self.agent = agent

	async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
		task = context.current_task
		if task is None and context.message is not None:
			task = new_task_from_user_message(context.message)
			await event_queue.enqueue_event(task)

		task_id = task.id if task else (context.task_id or "default")
		context_id = task.context_id if task else (context.context_id or "default")
		user_text = context.get_user_input().strip()
		updater = TaskUpdater(event_queue, task_id, context_id)
		config = {"configurable": {"thread_id": f"a2a-{task_id}"}}

		if (
			context.current_task
			and context.current_task.status.state == TaskState.TASK_STATE_INPUT_REQUIRED
		):
			is_approve = user_text.lower() in {"y", "yes", "approve", "同意", "允许"}
			decision = approve_decision() if is_approve else reject_decision("get_location")
			payload = build_resume_command([{}], [decision])
		else:
			payload = {"messages": [("user", user_text)]}

		result = await self.agent.ainvoke(payload, config=config)

		actions = extract_action_requests(result)
		if actions is not None:
			msg = new_text_message(
				f"需要位置授权才能继续执行：{actions}。请回复 approve 或 reject。",
				context_id=context_id,
				task_id=task_id,
			)
			await updater.update_status(TaskState.TASK_STATE_INPUT_REQUIRED, message=msg)
			return

		reply = result["messages"][-1].content
		await updater.add_artifact([Part(text=reply)], name="result")
		await updater.complete()

	async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
		updater = TaskUpdater(event_queue, context.task_id or "", context.context_id or "")
		await updater.cancel()


def build_a2a_app(agent=None, lifespan=None) -> Starlette:
	"""构建标准 Starlette A2A 应用（便于在测试中直接挂载或由 uvicorn 启动）"""
	card = build_agent_card(SKILLS_DIR)
	executor = DeepAgentA2AExecutor(agent=agent)
	handler = DefaultRequestHandler(
		agent_executor=executor,
		task_store=InMemoryTaskStore(),
		agent_card=card,
	)
	routes = [
		*create_agent_card_routes(agent_card=card),
		*create_jsonrpc_routes(request_handler=handler, rpc_url="/"),
	]
	app = Starlette(routes=routes, lifespan=lifespan)
	app.state.executor = executor
	return app


def run_a2a_server() -> None:
	if not settings.a2a_server_token:
		raise RuntimeError("未配置 A2A_SERVER_TOKEN，请先在 .env 中设置！")

	@asynccontextmanager
	async def lifespan(starlette_app: Starlette):
		async with AsyncExitStack() as exit_stack:
			starlette_app.state.executor.agent = await build_agent(exit_stack)
			logger.info(
				"A2A 服务端就绪 | Agent Card: http://{}:{}/.well-known/agent-card.json",
				settings.a2a_server_host,
				settings.a2a_server_port,
			)
			yield

	app = build_a2a_app(agent=None, lifespan=lifespan)
	authed_app = BearerAuthASGIMiddleware(app, settings.a2a_server_token)
	uvicorn.run(authed_app, host=settings.a2a_server_host, port=settings.a2a_server_port)
