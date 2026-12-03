import asyncio
import json
import threading
import uuid
from contextlib import AsyncExitStack
from typing import Any

import lark_oapi as lark
from lark_oapi.api.im.v1 import (
	CreateMessageRequest,
	CreateMessageRequestBody,
	P2ImMessageReceiveV1,
)
from lark_oapi.event.callback.model.p2_card_action_trigger import (
	P2CardActionTrigger,
	P2CardActionTriggerResponse,
)
from langgraph.types import Command

from core.agent_builder import build_agent
from core.config import settings
from core.logger import logger


class FeishuBotAdapter:
	def __init__(self, agent: Any, loop: asyncio.AbstractEventLoop) -> None:
		# 验证凭证
		if not settings.feishu_app_id or not settings.feishu_app_secret:
			raise RuntimeError("未检测到 FEISHU_APP_ID 或 FEISHU_APP_SECRET，请先在 .env 中配置！")

		self.agent = agent
		self.loop = loop
		# 初始化飞书客户端
		self.client = (
			lark.Client.builder()
			.app_id(settings.feishu_app_id)
			.app_secret(settings.feishu_app_secret)
			.build()
		)
		# 在内存字典里记录每个聊天会话当前的活跃 thread_id（支持 /new 命令重置上下文）
		self.chat_threads: dict[str, str] = {}

	def _get_thread_id(self, chat_id: str) -> str:
		if chat_id not in self.chat_threads:
			self.chat_threads[chat_id] = f"feishu-{chat_id}"
		return self.chat_threads[chat_id]

	async def send_text(self, chat_id: str, text: str) -> None:
		"""发送普通文本消息"""
		req = (
			CreateMessageRequest.builder()
			.receive_id_type("chat_id")
			.request_body(
				CreateMessageRequestBody.builder()
				.receive_id(chat_id)
				.msg_type("text")
				.content(json.dumps({"text": text}, ensure_ascii=False))
				.build()
			)
			.build()
		)
		resp = await self.client.im.v1.message.acreate(req)
		if not resp.success():
			logger.error("飞书文本发送失败 | code={} | msg={}", resp.code, resp.msg)

	async def send_location_approval_card(
		self, chat_id: str, thread_id: str, action_requests: list[dict[str, Any]]
	) -> None:
		"""发送带有【允许 / 拒绝】按钮的交互式审批卡片"""
		details = "\n".join(
			f"- **{act['name']}**: `{json.dumps(act['args'], ensure_ascii=False)}`"
			for act in action_requests
		)
		count = len(action_requests)

		card_content = {
			"config": {"wide_screen_mode": True},
			"header": {
				"title": {"tag": "plain_text", "content": "📍 位置信息获取授权申请"},
				"template": "orange",
			},
			"elements": [
				{
					"tag": "markdown",
					"content": f"助手正在执行任务，请求执行以下敏感操作（共 {count} 项）：\n{details}",
				},
				{
					"tag": "action",
					"actions": [
						{
							"tag": "button",
							"text": {"tag": "plain_text", "content": "✅ 允许获取"},
							"type": "primary",
							"value": {
								"thread_id": thread_id,
								"decision": "approve",
								"count": count,
							},
						},
						{
							"tag": "button",
							"text": {"tag": "plain_text", "content": "❌ 拒绝"},
							"type": "danger",
							"value": {
								"thread_id": thread_id,
								"decision": "reject",
								"count": count,
							},
						},
					],
				},
			],
		}

		req = (
			CreateMessageRequest.builder()
			.receive_id_type("chat_id")
			.request_body(
				CreateMessageRequestBody.builder()
				.receive_id(chat_id)
				.msg_type("interactive")
				.content(json.dumps(card_content, ensure_ascii=False))
				.build()
			)
			.build()
		)
		resp = await self.client.im.v1.message.acreate(req)
		if not resp.success():
			logger.error("飞书审批卡片发送失败 | code={} | msg={}", resp.code, resp.msg)

	async def drive_agent(self, chat_id: str, thread_id: str, payload: Any) -> None:
		"""在主异步事件循环中驱动 LangGraph Agent，处理正常执行与 HITL（人工审批）断点"""
		config = {"configurable": {"thread_id": thread_id}}
		try:
			result = await self.agent.ainvoke(payload, config=config)

			# 情况 A：命中 HITL 断点，挂起并发送交互式审批卡片
			if "__interrupt__" in result:
				interrupt_val = result["__interrupt__"][0].value
				action_requests = interrupt_val.get("action_requests", [])
				logger.warning(
					"飞书 HITL 断点触发 | thread_id={} | 待审批数={}",
					thread_id,
					len(action_requests),
				)
				await self.send_location_approval_card(chat_id, thread_id, action_requests)
				return

			# 情况 B：正常执行完成，回发最终回复文本消息
			reply = result["messages"][-1].content
			await self.send_text(chat_id, reply)
		except Exception as exc:
			logger.exception("Agent 执行异常 | thread_id={}", thread_id)
			await self.send_text(chat_id, f"⚠️ 执行出错：{exc}")

	def on_message_receive(self, data: P2ImMessageReceiveV1) -> None:
		"""飞书长连接收到 IM 消息回调（同步回调线程 -> 桥接至主异步事件循环）"""
		msg = data.event.message
		if msg.message_type != "text":
			return

		chat_id = msg.chat_id
		raw_text = json.loads(msg.content).get("text", "").strip()
		# 去掉群聊 @机器人 的占位符（如 @_user_1）并清洗异常代理字符
		clean_text = " ".join(
			part for part in raw_text.split() if not part.startswith("@_user_")
		).strip()
		clean_text = clean_text.encode("utf-8", errors="ignore").decode("utf-8")
		if not clean_text:
			return

		if clean_text.lower() == "/new":
			new_tid = f"feishu-{chat_id}-{uuid.uuid4().hex[:6]}"
			self.chat_threads[chat_id] = new_tid
			asyncio.run_coroutine_threadsafe(
				self.send_text(chat_id, f"🔄 已开启全新会话上下文 (thread_id={new_tid})"),
				self.loop,
			)
			return
		# 每收到一条消息，在主异步事件循环中安全驱动 LangGraph Agent 正常执行
		thread_id = self._get_thread_id(chat_id)
		logger.info("收到飞书消息 | chat_id={} | thread_id={} | 内容={}", chat_id, thread_id, clean_text)
		asyncio.run_coroutine_threadsafe(
			self.drive_agent(chat_id, thread_id, {"messages": [("user", clean_text)]}),
			self.loop,
		)

	def on_card_action(self, data: P2CardActionTrigger) -> P2CardActionTriggerResponse:
		"""飞书长连接收到卡片按钮点击回调"""
		# 从飞书卡片回传数据中获取 thread_id、decision、count
		action_val = data.event.action.value or {}
		thread_id = action_val.get("thread_id")
		choice = action_val.get("decision")
		if not thread_id or choice not in {"approve", "reject"}:
			logger.warning("收到无效的卡片回调数据: {}", action_val)
			return P2CardActionTriggerResponse({"toast": {"type": "warning", "content": "无效的操作请求"}})
		count = int(action_val.get("count", 1))

		chat_id = data.event.context.open_chat_id

		if choice == "approve":
			decisions = [{"type": "approve"} for _ in range(count)]
			toast_msg = "已授权，正在为您查询..."
			status_text = "✅ **已允许获取位置信息**，助手正在继续处理..."
		else:
			decisions = [
				{
					"type": "reject",
					"message": "用户拒绝了位置授权，请直接告知用户因未获得位置授权无法查询。",
				}
				for _ in range(count)
			]
			toast_msg = "已拒绝授权"
			status_text = "❌ **已拒绝位置授权**"

		# 每点击一次卡片按钮，在主异步事件循环中安全驱动 LangGraph Agent 是否恢复 HITL 中断，
		logger.info("飞书卡片按钮点击 | thread_id={} | 决策={}", thread_id, choice)
		asyncio.run_coroutine_threadsafe(
			self.drive_agent(chat_id, thread_id, Command(resume={"decisions": decisions})),
			self.loop,
		)
		# 并立即更新卡片 UI，移除按钮防止重复点击
		return P2CardActionTriggerResponse(
			{
				"toast": {"type": "info", "content": toast_msg},
				"card": {
					"type": "raw",
					"data": {
						"header": {
							"title": {"tag": "plain_text", "content": "📍 位置信息获取授权申请"},
							"template": "green" if choice == "approve" else "red",
						},
						"elements": [{"tag": "markdown", "content": status_text}],
					},
				},
			}
		)


def start_feishu_bot() -> None:
	"""在后台守护线程中运行主异步事件循环负责初始化异步 Agent，并在主线程阻塞监听飞书 WebSocket 长连接负责接收事件"""
	main_loop = asyncio.new_event_loop()
	ready_event = threading.Event()
	bot_holder: dict[str, FeishuBotAdapter] = {}
	startup_error = {}

	async def _bootstrap() -> None:
		try:
			# 由 AsyncExitStack 托管 Agent 和 MCP stdio 的生命周期
			async with AsyncExitStack() as exit_stack:
				agent = await build_agent(exit_stack)
				bot_holder["bot"] = FeishuBotAdapter(agent=agent, loop=main_loop)
				ready_event.set()
				# 保持异步上下文持续存活，维持 SQLite 数据库连接池与 MCP stdio 子进程在线
				await asyncio.Future()
		except Exception as exc:
			startup_error["error"] = exc
			ready_event.set()
			raise

	def _run_loop() -> None:
		asyncio.set_event_loop(main_loop)
		main_loop.run_until_complete(_bootstrap())

	threading.Thread(target=_run_loop, daemon=True, name="AgentAsyncLoop").start()
	if not ready_event.wait(timeout=60):
		raise TimeoutError("Agent 初始化超时")

	if "error" in startup_error:
		raise RuntimeError("Agent 初始化失败") from startup_error["error"]

	# 处理飞书长连接 IM 消息回调（on_message_receive）和卡片按钮点击回调（on_card_action），根据用户决策恢复图执行并更新卡片 UI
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
