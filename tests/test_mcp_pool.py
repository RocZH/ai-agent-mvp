import asyncio
from types import SimpleNamespace

from langchain_core.tools import tool

from core import mcp_pool
from core.mcp_pool import McpToolPool, describe_error

_TOOLS = {
	"weather": ["weather_get_weather"],
	"public": ["public_get_city", "public_get_datetime"],
}


def _t(name: str):
	@tool(name)
	def _f(x: str = "") -> str:
		"""fake mcp tool"""
		return x

	return _f


class _FakeClient:
	created: list = []
	fail: set = set()

	def __init__(self, connections, *, tool_name_prefix):
		self.connections = connections
		type(self).created.append((connections, tool_name_prefix))

	async def get_tools(self, *, server_name):
		if server_name in type(self).fail:
			raise ExceptionGroup("unhandled errors in a TaskGroup", [ConnectionError("All connection attempts failed")])
		return [_t(n) for n in _TOOLS[server_name]]


def _patch(monkeypatch, fail=()):
	_FakeClient.created.clear()
	_FakeClient.fail = set(fail)
	monkeypatch.setattr(mcp_pool, "MultiServerMCPClient", _FakeClient)
	monkeypatch.setattr(
		mcp_pool, "settings", SimpleNamespace(weather_mcp_url="http://127.0.0.1:8001/mcp", weather_mcp_token="tok")
	)


def test_loads_each_server_separately(monkeypatch):
	_patch(monkeypatch)
	pool = asyncio.run(McpToolPool.from_settings())

	assert [t.name for t in pool.tools_by_server["weather"]] == ["weather_get_weather"]
	assert [t.name for t in pool.tools_by_server["public"]] == ["public_get_city", "public_get_datetime"]
	assert pool.errors == {}

	connections, prefix = _FakeClient.created[0]
	assert prefix is True
	assert connections["weather"]["transport"] == "streamable_http"
	assert connections["weather"]["headers"] == {"Authorization": "Bearer tok"}
	assert connections["public"]["transport"] == "stdio"


def test_one_server_down_does_not_break_the_other(monkeypatch):
	_patch(monkeypatch, fail={"weather"})
	pool = asyncio.run(McpToolPool.from_settings())

	assert pool.tools_by_server["weather"] == []
	assert [t.name for t in pool.tools_by_server["public"]] == ["public_get_city", "public_get_datetime"]
	assert list(pool.errors) == ["weather"]
	assert "ConnectionError: All connection attempts failed" in pool.errors["weather"]


def test_all_servers_down_still_returns_pool(monkeypatch):
	_patch(monkeypatch, fail={"weather", "public"})
	pool = asyncio.run(McpToolPool.from_settings())
	assert pool.tools_by_server == {"weather": [], "public": []}
	assert set(pool.errors) == {"weather", "public"}


def test_describe_error_flattens_exception_groups():
	exc = ExceptionGroup("outer", [ValueError("a\nsecond line"), ExceptionGroup("inner", [ConnectionError("b")])])
	assert describe_error(exc) == "ValueError: a; ConnectionError: b"
	assert describe_error(RuntimeError()) == "RuntimeError"
