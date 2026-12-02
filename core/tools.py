from langchain_core.tools import BaseTool, tool
from core.logger import logger


@tool
def get_location(longitude: float, latitude: float) -> str:
    """
    根据提取出的经度 (longitude) 和纬度 (latitude) 数值，校验并组装为 MCP 服务所需的标准坐标参数 lonLatStr。
    """
    if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
        raise ValueError(f"经纬度数值超出合法范围: lon={longitude}, lat={latitude}")

    lon_lat = f"{longitude},{latitude}"
    logger.info("位置校验工具执行 | lon={}, lat={} -> 组装参数: {}", longitude, latitude, lon_lat)
    return lon_lat


# 统一本地工具注册表（供 SkillsMiddleware 的 tools_resolver 按名称懒加载查表）
LOCAL_TOOLS_REGISTRY: dict[str, BaseTool] = {
    "get_location": get_location,
}
