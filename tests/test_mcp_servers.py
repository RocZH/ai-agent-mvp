import socket
import subprocess
import sys
import time
from pathlib import Path
import httpx
import pytest
from langchain_mcp_adapters.client import MultiServerMCPClient
from core.config import settings

ROOT_DIR = Path(__file__).resolve().parent.parent


def _wait_for_port(host: str, port: int, timeout: float = 10.0) -> None:
	# 轮询等待本地端口就绪
	deadline = time.time() + timeout
	while time.time() < deadline:
		with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
			sock.settimeout(0.5)
			if sock.connect_ex((host, port)) == 0:
				return
		time.sleep(0.2)
	raise TimeoutError(f"Service on {host}:{port} did not start within {timeout}s")


@pytest.fixture(scope="module")
def weather_server_process():
	# 自动在后台拉起 weather_server.py 并于测试后清理
	proc = subprocess.Popen(
		[sys.executable, str(ROOT_DIR / "mcp_servers" / "weather_server.py")],
		cwd=str(ROOT_DIR),
		stdout=subprocess.PIPE,
		stderr=subprocess.PIPE,
	)
	try:
		_wait_for_port(settings.weather_mcp_host, settings.weather_mcp_port)
		yield proc
	finally:
		proc.terminate()
		try:
			proc.wait(timeout=5)
		except subprocess.TimeoutExpired:
			proc.kill()


async def test_weather_mcp_unauthorized(weather_server_process):
	# 测试未携带或携带错误 Token 访问 Weather MCP 是否返回 401
	async with httpx.AsyncClient() as client:
		resp_no_token = await client.post(settings.weather_mcp_url, json={})
		assert resp_no_token.status_code == 401

		resp_wrong_token = await client.post(
			settings.weather_mcp_url,
			headers={"Authorization": "Bearer wrong-token-123"},
			json={},
		)
		assert resp_wrong_token.status_code == 401


async def test_public_mcp_stdio():
	# 测试 Stdio 模式的 Public MCP Server 工具发现与真实调用
	mcp_client = MultiServerMCPClient(
		{
			"public": {
				"transport": "stdio",
				"command": sys.executable,
				"args": [str(ROOT_DIR / "mcp_servers" / "public_server.py")],
			}
		},
		tool_name_prefix=True,
	)

	tools = await mcp_client.get_tools()
	tool_map = {t.name: t for t in tools}

	assert "public_get_city" in tool_map
	assert "public_get_datetime" in tool_map

	city_res = await tool_map["public_get_city"].ainvoke({"lonLatStr": "103.9237,30.5744"})
	assert "成都" in str(city_res)

	dt_res = await tool_map["public_get_datetime"].ainvoke({"lonLatStr": "103.9237,30.5744"})
	assert len(str(dt_res)) > 0


async def test_both_mcp_servers_with_valid_token(weather_server_process):
	# 测试同时连接 Weather (HTTP+Token) 与 Public (Stdio) 两个 MCP Server 的端到端联动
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

	tools = await mcp_client.get_tools()
	tool_map = {t.name: t for t in tools}

	assert set(tool_map.keys()) == {
		"weather_get_weather",
		"public_get_city",
		"public_get_datetime",
	}

	city = await tool_map["public_get_city"].ainvoke({"lonLatStr": "103.9237,30.5744"})
	weather = await tool_map["weather_get_weather"].ainvoke({"city": str(city)})
	assert "成都" in str(weather)
	assert "°C" in str(weather)
