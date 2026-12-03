from adapters.feishu_bot import start_feishu_bot
from core.logger import logger


def main() -> None:
	logger.info("正在启动 AI Agent MVP（飞书长连接 IM 机器人模式）...")
	start_feishu_bot()


if __name__ == "__main__":
	main()
