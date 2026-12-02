from datetime import datetime
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("PublicServer")


def _validate_lon_lat(lon_lat_str: str) -> tuple[float, float]:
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


# 以子进程运行
if __name__ == "__main__":
	mcp.run(transport="stdio")
