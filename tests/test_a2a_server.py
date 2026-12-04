from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
import uuid

import httpx
from langchain_core.messages import AIMessage
from langgraph.types import Command

from adapters.a2a.server import BearerAuthASGIMiddleware, build_a2a_app


def _make_authed_client(mock_agent, token: str = "test-a2a-token") -> httpx.AsyncClient:
	app = build_a2a_app(agent=mock_agent)
	authed_app = BearerAuthASGIMiddleware(app, token=token)
	transport = httpx.ASGITransport(app=authed_app)
	return httpx.AsyncClient(transport=transport, base_url="http://testserver")


def _rpc_send_message(text: str, task_id: str | None = None, context_id: str | None = None) -> dict:
	message: dict = {
		"messageId": f"msg-{uuid.uuid4().hex[:8]}",
		"role": "ROLE_USER",
		"parts": [{"text": text}],
	}
	if task_id:
		message["taskId"] = task_id
	if context_id:
		message["contextId"] = context_id

	return {
		"jsonrpc": "2.0",
		"id": 1,
		"method": "SendMessage",
		"params": {"message": message},
	}


async def test_a2a_bearer_auth_rejection():
	mock_agent = MagicMock()
	async with _make_authed_client(mock_agent, token="secret-token") as client:
		# 1. 无 Token 请求应被拦截返回 401
		resp_no_auth = await client.get("/.well-known/agent-card.json")
		assert resp_no_auth.status_code == 401

		# 2. 错误 Token 请求应被拦截返回 401
		resp_bad_auth = await client.get(
			"/.well-known/agent-card.json",
			headers={"Authorization": "Bearer wrong-token"},
		)
		assert resp_bad_auth.status_code == 401


async def test_a2a_agent_card_discovery():
	mock_agent = MagicMock()
	headers = {"Authorization": "Bearer test-a2a-token"}

	async with _make_authed_client(mock_agent) as client:
		resp = await client.get("/.well-known/agent-card.json", headers=headers)
		assert resp.status_code == 200

		card_data = resp.json()
		assert card_data["name"] == "AI Agent MVP"
		skill_ids = {s["id"] for s in card_data["skills"]}
		assert {"weather", "datetime"}.issubset(skill_ids)


async def test_a2a_hitl_interrupt_and_resume_flow():
	mock_agent = MagicMock()
	headers = {
		"Authorization": "Bearer test-a2a-token",
		"A2A-Version": "1.0",
	}

	async with _make_authed_client(mock_agent) as client:
		# 阶段 1：首次发送查询请求 -> 触发 HITL 位置审批断点 -> 返回 INPUT_REQUIRED
		actions = [{"name": "get_location", "args": {"longitude": 103.9237, "latitude": 30.5744}}]
		mock_agent.ainvoke = AsyncMock(
			return_value={"__interrupt__": [SimpleNamespace(value={"action_requests": actions})]}
		)

		resp1 = await client.post("/", json=_rpc_send_message("今天天气？"), headers=headers)
		assert resp1.status_code == 200
		body1 = resp1.json()
		assert "result" in body1, f"RPC 返回错误: {body1}"
		task1 = body1["result"].get("task", body1["result"])
		assert task1["status"]["state"] == "TASK_STATE_INPUT_REQUIRED"

		task_id = task1["id"]
		context_id = task1["contextId"]

		# 阶段 2：上游携带同一 taskId 回复 approve -> 恢复图执行 -> 返回 COMPLETED 与播报结果
		mock_agent.ainvoke = AsyncMock(
			return_value={"messages": [AIMessage(content="2026-12-04 成都市 晴转多云，16°C，微风")]}
		)

		resp2 = await client.post(
			"/",
			json=_rpc_send_message("approve", task_id=task_id, context_id=context_id),
			headers=headers,
		)
		assert resp2.status_code == 200
		body2 = resp2.json()
		assert "result" in body2, f"RPC 返回错误: {body2}"
		task2 = body2["result"].get("task", body2["result"])
		assert task2["status"]["state"] == "TASK_STATE_COMPLETED"

		# 验证调用了 Command(resume=...) 且最终产物包含天气播报文本
		resume_payload = mock_agent.ainvoke.call_args.args[0]
		assert isinstance(resume_payload, Command)
		assert resume_payload.resume == {"decisions": [{"type": "approve"}]}

		artifact_text = task2["artifacts"][0]["parts"][0]["text"]
		assert artifact_text == "2026-12-04 成都市 晴转多云，16°C，微风"
