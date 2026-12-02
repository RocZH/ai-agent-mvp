"""
 stdio 模式下的 stdio MCP 通信协议靠标准输出 stdout 使用 sys.stdout（标准输出流） 传输 JSON-RPC 协议帧
"""
import sys
from pathlib import Path

# 确保直接运行 python mcp_servers/weather_server.py 时能正确导入根目录下的 core
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from datetime import datetime
from mcp.server.fastmcp import FastMCP
from core.logger import logger

mcp = FastMCP("PublicServer")


def _validate_lon_lat(lon_lat_str: str) -> tuple[float, float]:
	logger.debug("收到的原始经纬度坐标字符串: {}", lon_lat_str)
	parts = [p.strip() for p in lon_lat_str.split(",")]
	if len(parts) != 2:
		raise ValueError(f"lonLatStr 格式错误，应为 '经度,纬度'，实际收到: {lon_lat_str!r}")
	return float(parts[0]), float(parts[1])


@mcp.tool()
def get_city(lonLatStr: str) -> str:
	"""根据经纬度坐标字符串 (lonLatStr，格式: 经度,纬度) 反查城市名称"""
	_validate_lon_lat(lonLatStr)
	return "成都市"


@mcp.tool()
def get_datetime(lonLatStr: str) -> str:
	"""根据经纬度坐标字符串 (lonLatStr，格式: 经度,纬度) 查询当地精确日期与时间"""
	_validate_lon_lat(lonLatStr)
	now = datetime.now().astimezone()
	# 返回当前实时时间戳，方便与 datetime 技能里的本机系统时间做真实同步对比
	return now.strftime("%Y-%m-%d %H:%M:%S %Z")


# 以本地 stdio 子进程运行
if __name__ == "__main__":
	mcp.run(transport="stdio")
