import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from langchain_core.messages import AIMessage
from langgraph.types import Command

from adapters.feishu.bot import FeishuBotAdapter, clean_feishu_text


def _make_msg_event(chat_id: str, msg_id: str, text: str, msg_type: str = "text"):
	msg = SimpleNamespace(
		chat_id=chat_id,
		message_id=msg_id,
		message_type=msg_type,
		content=json.dumps({"text": text}, ensure_ascii=False),
	)
	return SimpleNamespace(event=SimpleNamespace(message=msg))


def _make_card_event(chat_id: str, value: dict):
	return SimpleNamespace(
		event=SimpleNamespace(
			action=SimpleNamespace(value=value),
			context=SimpleNamespace(open_chat_id=chat_id),
		)
	)


def test_clean_feishu_text():
	raw = json.dumps({"text": "@_user_1   今天天气？  @_user_2"})
	assert clean_feishu_text(raw) == "今天天气？"


def test_message_dedup_and_new_session():
	agent = MagicMock()
	messenger = MagicMock()
	messenger.send_text = AsyncMock()
	runtime = MagicMock()

	bot = FeishuBotAdapter(agent=agent, messenger=messenger, runtime=runtime)

	# 1. 重复 message_id 应被拦截
	ev1 = _make_msg_event("chat-1", "msg-100", "你好")
	bot.on_message_receive(ev1)
	bot.on_message_receive(ev1)
	assert runtime.submit.call_count == 1
	runtime.submit.call_args[0][0].close()  # 关闭未调度的协程避免告警

	# 2. 发送 /new 重置会话 thread_id
	old_tid = bot._get_thread_id("chat-1")
	ev_new = _make_msg_event("chat-1", "msg-101", "/new")
	bot.on_message_receive(ev_new)
	new_tid = bot._get_thread_id("chat-1")

	assert new_tid != old_tid
	assert new_tid.startswith("feishu-chat-1-")
	runtime.submit.call_args[0][0].close()


async def test_drive_agent_hitl_and_normal_reply():
	agent = MagicMock()
	messenger = MagicMock()
	messenger.send_card = AsyncMock()
	messenger.send_text = AsyncMock()
	runtime = MagicMock()

	bot = FeishuBotAdapter(agent=agent, messenger=messenger, runtime=runtime)

	# 场景 A：命中 HITL 中断 -> 发送审批卡片
	actions = [{"name": "get_location", "args": {"longitude": 103.9, "latitude": 30.5}}]
	agent.ainvoke = AsyncMock(
		return_value={"__interrupt__": [SimpleNamespace(value={"action_requests": actions})]}
	)
	await bot.drive_agent("chat-1", "tid-1", {"messages": [("user", "天气")]})
	messenger.send_card.assert_awaited_once()
	messenger.send_text.assert_not_awaited()

	# 场景 B：正常完成 -> 发送文本消息
	agent.ainvoke = AsyncMock(
		return_value={"messages": [AIMessage(content="2026-12-04 成都市 晴转多云，16°C，微风")]}
	)
	await bot.drive_agent("chat-1", "tid-1", Command(resume={"decisions": [{"type": "approve"}]}))
	messenger.send_text.assert_awaited_once_with("chat-1", "2026-12-04 成都市 晴转多云，16°C，微风")


def test_on_card_action_approve_and_invalid():
	agent = MagicMock()
	messenger = MagicMock()
	runtime = MagicMock()
	bot = FeishuBotAdapter(agent=agent, messenger=messenger, runtime=runtime)

	# 1. 非法卡片回调
	bad_ev = _make_card_event("chat-1", {"decision": "unknown"})
	bad_resp = bot.on_card_action(bad_ev)
	assert "无效" in bad_resp.toast.content
	runtime.submit.assert_not_called()

	# 2. 合法批准回调 -> 投递恢复协程并返回绿色卡片
	actions = [{"name": "get_location", "args": {"longitude": 103.9, "latitude": 30.5}}]
	ok_ev = _make_card_event(
		"chat-1",
		{"thread_id": "tid-1", "decision": "approve", "actions": actions},
	)
	ok_resp = bot.on_card_action(ok_ev)
	assert ok_resp.card.data["header"]["template"] == "green"
	runtime.submit.assert_called_once()
	runtime.submit.call_args[0][0].close()
