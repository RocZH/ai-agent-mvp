from collections import deque
from contextlib import AsyncExitStack
import json
from typing import Any
import uuid

from adapters.feishu.cards import (
	build_approval_card,
	build_card_callback_response,
)
from adapters.feishu.client import FeishuMessenger
from adapters.feishu.runtime import AsyncLoopRunner
from core.agent_builder import build_agent
from core.config import settings
from core.hitl import (
	approve_decision,
	build_resume_command,
	extract_action_requests,
	log_action_request,
	log_decision,
	reject_decision,
)
from core.logger import logger
import lark_oapi as lark
from lark_oapi.api.im.v1 import P2ImMessageReceiveV1
from lark_oapi.event.callback.model.p2_card_action_trigger import (
	P2CardActionTrigger,
	P2CardActionTriggerResponse,
)


def clean_feishu_text(raw_content: str) -> str:
	"""解析飞书文本消息 JSON，过滤群聊 @机器人 占位符并清洗异常代理字符。"""
	text = json.loads(raw_content).get("text", "").strip()
	cleaned = " ".join(
		part for part in text.split() if not part.startswith("@_user_")
	).strip()
	return cleaned.encode("utf-8", errors="ignore").decode("utf-8")


class FeishuBotAdapter:
	"""飞书长连接事件编排器（连接飞书回调线程与后台 Agent 异步运行时）。"""

	def __init__(
		self,
		agent: Any,
		messenger: FeishuMessenger,
		runtime: AsyncLoopRunner,
	) -> None:
		self.agent = agent
		self.messenger = messenger
		self.runtime = runtime
		self._chat_threads: dict[str, str] = {}
		self._seen_msg_ids: deque[str] = deque(maxlen=500)

	def _is_duplicate_message(self, message_id: str) -> bool:
		if message_id in self._seen_msg_ids:
			return True
		self._seen_msg_ids.append(message_id)
		return False

	def _get_thread_id(self, chat_id: str) -> str:
		if chat_id not in self._chat_threads:
			self._chat_threads[chat_id] = f"feishu-{chat_id}"
		return self._chat_threads[chat_id]

	async def drive_agent(self, chat_id: str, thread_id: str, payload: Any) -> None:
		"""在主异步事件循环中驱动 LangGraph Agent，处理正常执行与 HITL 断点。"""
		config = {"configurable": {"thread_id": thread_id}}
		try:
			result = await self.agent.ainvoke(payload, config=config)

			action_requests = extract_action_requests(result)
			if action_requests is not None:
				total = len(action_requests)
				for idx, action in enumerate(action_requests, start=1):
					log_action_request(idx, total, action["name"], action["args"])

				card = build_approval_card(thread_id, action_requests)
				await self.messenger.send_card(chat_id, card)
				return

			reply = result["messages"][-1].content
			await self.messenger.send_text(chat_id, reply)
		except Exception as exc:
			logger.exception("Agent 执行异常 | thread_id={}", thread_id)
			await self.messenger.send_text(chat_id, f"⚠️ 执行出错：{exc}")

	def on_message_receive(self, data: P2ImMessageReceiveV1) -> None:
		"""飞书长连接收到 IM 消息回调（同步回调线程 -> 桥接至主异步事件循环）。"""
		msg = data.event.message
		if msg.message_type != "text" or self._is_duplicate_message(msg.message_id):
			return

		chat_id = msg.chat_id
		clean_text = clean_feishu_text(msg.content)
		if not clean_text:
			return

		if clean_text.lower() == "/new":
			new_tid = f"feishu-{chat_id}-{uuid.uuid4().hex[:6]}"
			self._chat_threads[chat_id] = new_tid
			self.runtime.submit(
				self.messenger.send_text(chat_id, f"🔄 已开启全新会话上下文 (thread_id={new_tid})")
			)
			return

		thread_id = self._get_thread_id(chat_id)
		logger.info("收到飞书消息 | chat_id={} | thread_id={} | 内容={}", chat_id, thread_id, clean_text)
		self.runtime.submit(
			self.drive_agent(chat_id, thread_id, {"messages": [("user", clean_text)]})
		)

	def on_card_action(self, data: P2CardActionTrigger) -> P2CardActionTriggerResponse:
		"""飞书长连接收到卡片按钮点击回调，构造恢复指令。"""
		action_val = data.event.action.value or {}
		thread_id = action_val.get("thread_id")
		choice = action_val.get("decision")
		action_requests = action_val.get("actions") or []

		if not thread_id or choice not in {"approve", "reject"}:
			logger.warning("收到无效的卡片回调数据: {}", action_val)
			return P2CardActionTriggerResponse(
				{"toast": {"type": "warning", "content": "无效的操作请求"}}
			)

		chat_id = data.event.context.open_chat_id
		total = len(action_requests)
		decisions: list[dict[str, Any]] = []

		for idx, action in enumerate(action_requests, start=1):
			tool_name = action.get("name", "unknown")
			decision = approve_decision() if choice == "approve" else reject_decision(tool_name)
			log_decision(idx, total, tool_name, decision)
			decisions.append(decision)

		resume_cmd = build_resume_command(action_requests, decisions)
		self.runtime.submit(self.drive_agent(chat_id, thread_id, resume_cmd))
		return build_card_callback_response(choice)


def start_feishu_bot() -> None:
	"""初始化后台异步运行时与 Agent，并在主线程阻塞监听飞书 WebSocket 长连接。"""
	if not settings.feishu_app_id or not settings.feishu_app_secret:
		raise RuntimeError("未检测到 FEISHU_APP_ID 或 FEISHU_APP_SECRET，请先在 .env 中配置！")

	runtime = AsyncLoopRunner(thread_name="AgentAsyncLoop")
	messenger = FeishuMessenger(settings.feishu_app_id, settings.feishu_app_secret)
	bot_holder: dict[str, FeishuBotAdapter] = {}

	async def _bootstrap(exit_stack: AsyncExitStack) -> None:
		agent = await build_agent(exit_stack)
		bot_holder["bot"] = FeishuBotAdapter(agent=agent, messenger=messenger, runtime=runtime)

	runtime.start(_bootstrap, timeout=60.0)
	bot = bot_holder["bot"]

	handler = (
		lark.EventDispatcherHandler.builder("", "")
		.register_p2_im_message_receive_v1(bot.on_message_receive)
		.register_p2_card_action_trigger(bot.on_card_action)
		.build()
	)

	logger.info("飞书 WebSocket 长连接客户端启动中...")
	ws_client = lark.ws.Client(
		settings.feishu_app_id,
		settings.feishu_app_secret,
		event_handler=handler,
		log_level=lark.LogLevel.INFO,
	)
	ws_client.start()
