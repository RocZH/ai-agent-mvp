import sys
from pathlib import Path
from loguru import logger

# 初始化日志输出目录
LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

# 移除默认 handler，重新配置统一的彩色控制台输出 + 文件持久化轮转
logger.remove()

# 控制台彩色打印日志，往 sys.stderr（标准错误流）输出，避免干扰 stdio MCP 通信协议
logger.add(
    sys.stderr,
    level="DEBUG",
    format="<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | <level>{level: <8}</level> | <cyan>{file.name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
    enqueue=True,
)

# 持久化文件日志，纯文本无 ANSI 颜色标签，方便 grep 和文本编辑器查看
logger.add(
    LOG_DIR / "agent_{time:YYYY-MM-DD}.log",
    level="INFO",
    format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {file.name}:{function}:{line} - {message}",
    rotation="00:00",
    retention="7 days",
    encoding="utf-8",
    enqueue=True,
)
