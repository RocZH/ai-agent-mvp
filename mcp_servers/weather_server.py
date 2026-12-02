import sys
from pathlib import Path

# 确保直接运行 python mcp_servers/weather_server.py 时能正确导入根目录下的 core
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import uvicorn
from starlette.responses import JSONResponse
from mcp.server.fastmcp import FastMCP
from core.config import settings
from core.logger import logger

mcp = FastMCP("WeatherServer")


@mcp.tool()
def get_weather(city: str) -> str:
	"""根据城市名称查询实时天气状况"""
	city_name = city.strip()
	if not city_name:
		raise ValueError("城市名称不能为空")
	return f"{city_name}：晴转多云，16°C，微风"


# 纯 ASGI 鉴权中间件（兼容 Streamable HTTP 流式传输，不会阻塞 SSE/Chunk 流）
class BearerAuthASGIMiddleware:
	def __init__(self, app):
		self.app = app

	async def __call__(self, scope, receive, send):
		if scope["type"] == "http":
			headers = dict(scope.get("headers", []))
			auth_header = headers.get(b"authorization", b"").decode("utf-8")
			if auth_header != f"Bearer {settings.weather_mcp_token}":
				logger.warning("拒绝未授权 MCP 请求 | 来源: {} | Header: {}", scope.get("client"), auth_header[:15])
				response = JSONResponse(
					{"error": "Unauthorized: Invalid or missing MCP Token"},
					status_code=401,
				)
				await response(scope, receive, send)
				return
		await self.app(scope, receive, send)


# 以独立 HTTP 鉴权服务启动（作为独立主进程直接运行）
if __name__ == "__main__":
	import logging

	'''
	MultiServerMCPClient 拿到结果后立即发送 DELETE /mcp 主动销毁临时建立的 streamable_http 会话，此时服务端仍在等待新消息，内存流被关闭后就会抛出 anyio.ClosedResourceError，
	# mcp SDK 源码在 standalone_sse_writer 中捕获了这个异常并直接调用了 logger.exception("Error in standalone SSE writer")
	# 过滤 MCP streamable_http 在客户端主动 DELETE session 时产生的无害 anyio.ClosedResourceError 日志
	'''
	logging.getLogger("mcp.server.streamable_http").setLevel(logging.CRITICAL)

	# 使用官方 mcp SDK 的内置 mcp.server.fastmcp 的 Streamable HTTP 挂载方法
	app = mcp.streamable_http_app()
	app.add_middleware(BearerAuthASGIMiddleware)
	uvicorn.run(
		app,
		host=settings.weather_mcp_host,
		port=settings.weather_mcp_port,
	)
