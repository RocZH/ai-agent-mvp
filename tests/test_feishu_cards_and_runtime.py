import asyncio
import pytest

from adapters.feishu.cards import build_approval_card, build_card_callback_response
from adapters.feishu.runtime import AsyncLoopRunner


def test_build_approval_card():
	actions = [{"name": "get_location", "args": {"longitude": 103.9237, "latitude": 30.5744}}]
	card = build_approval_card("feishu-chat-1", actions)

	assert card["header"]["template"] == "orange"
	assert "get_location" in card["elements"][0]["content"]

	buttons = card["elements"][1]["actions"]
	assert len(buttons) == 2
	assert buttons[0]["value"] == {
		"thread_id": "feishu-chat-1",
		"decision": "approve",
		"actions": actions,
	}
	assert buttons[1]["value"]["decision"] == "reject"


def test_build_card_callback_response():
	approve_resp = build_card_callback_response("approve")
	assert approve_resp.card.data["header"]["template"] == "green"
	assert "已允许" in approve_resp.card.data["elements"][0]["content"]

	reject_resp = build_card_callback_response("reject")
	assert reject_resp.card.data["header"]["template"] == "red"
	assert "已拒绝" in reject_resp.card.data["elements"][0]["content"]


def test_async_loop_runner_submit():
	runner = AsyncLoopRunner(thread_name="TestAsyncLoop")
	started = False

	async def _bootstrap(_exit_stack):
		nonlocal started
		started = True

	runner.start(_bootstrap, timeout=5.0)
	assert started is True

	async def _add(a: int, b: int) -> int:
		await asyncio.sleep(0.01)
		return a + b

	fut = runner.submit(_add(2, 3))
	assert fut.result(timeout=5.0) == 5


def test_async_loop_runner_startup_error():
	runner = AsyncLoopRunner(thread_name="TestFailLoop")

	async def _broken_bootstrap(_exit_stack):
		raise ValueError("初始化异常")

	with pytest.raises(RuntimeError, match="后台异步运行时初始化失败"):
		runner.start(_broken_bootstrap, timeout=5.0)
