import asyncio
import os
import socket
import subprocess
import sys
import time
import uuid

import httpx
import pytest

from core.config import settings


def _is_port_open(host: str, port: int) -> bool:
	with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
		return sock.connect_ex((host, port)) == 0


def _wait_for_port(host: str, port: int, timeout: float = 15.0) -> None:
	deadline = time.time() + timeout
	while time.time() < deadline:
		with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
			if sock.connect_ex((host, port)) == 0:
				return
		time.sleep(0.2)
	raise TimeoutError(f"A2A 服务未能在 {timeout}s 内监听 {host}:{port}")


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


@pytest.mark.integration
async def test_a2a_real_subprocess_e2e():
	if not settings.openai_api_key:
		pytest.skip("未配置 OPENAI_API_KEY，跳过真实 A2A 端到端集成测试")
	token = settings.a2a_server_token
	if not token:
		pytest.skip("未配置 A2A_SERVER_TOKEN，跳过真实 A2A 端到端集成测试")

	host = settings.a2a_server_host
	port = settings.a2a_server_port
	base_url = f"http://{host}:{port}"

	env = os.environ.copy()
	env["A2A_SERVER_TOKEN"] = token

	weather_proc = None
	server_proc = None

	try:
		if not _is_port_open(settings.weather_mcp_host, settings.weather_mcp_port):
			weather_proc = subprocess.Popen(
				[sys.executable, "mcp_servers/weather_server.py"],
				env=env,
				stdout=subprocess.DEVNULL,
				stderr=subprocess.DEVNULL,
			)
			await asyncio.to_thread(
				_wait_for_port, settings.weather_mcp_host, settings.weather_mcp_port, 10.0
			)

		if not _is_port_open(host, port):
			server_proc = subprocess.Popen(
				[sys.executable, "-c", "from adapters.a2a.server import run_a2a_server; run_a2a_server()"],
				env=env,
				stdout=subprocess.DEVNULL,
				stderr=subprocess.DEVNULL,
			)
			await asyncio.to_thread(_wait_for_port, host, port, 20.0)

		headers = {"Authorization": f"Bearer {token}", "A2A-Version": "1.0"}

		async with httpx.AsyncClient(base_url=base_url, timeout=60.0) as client:
			# 1. 拉取 Agent Card
			card_resp = await client.get("/.well-known/agent-card.json", headers=headers)
			assert card_resp.status_code == 200
			assert card_resp.json()["name"] == "AI Agent MVP"

			# 2. 发送任务 -> 触发 HITL 位置审批挂起
			resp1 = await client.post("/", json=_rpc_send_message("今天天气？"), headers=headers)
			body1 = resp1.json()
			assert "result" in body1, f"第一轮 RPC 异常: {body1}"
			task1 = body1["result"].get("task", body1["result"])
			assert task1["status"]["state"] == "TASK_STATE_INPUT_REQUIRED", f"未触发审批，返回: {task1}"

			# 3. 批准恢复 -> 返回真实天气播报
			resp2 = await client.post(
				"/",
				json=_rpc_send_message("approve", task_id=task1["id"], context_id=task1["contextId"]),
				headers=headers,
			)
			body2 = resp2.json()
			assert "result" in body2, f"第二轮 RPC 异常: {body2}"
			task2 = body2["result"].get("task", body2["result"])
			assert task2["status"]["state"] == "TASK_STATE_COMPLETED"
			assert "°C" in task2["artifacts"][0]["parts"][0]["text"]

	finally:
		if server_proc is not None:
			server_proc.terminate()
			server_proc.wait(timeout=5)
		if weather_proc is not None:
			weather_proc.terminate()
			weather_proc.wait(timeout=5)
