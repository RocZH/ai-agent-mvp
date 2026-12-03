from contextlib import AsyncExitStack

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from core.config import settings
from core.logger import logger
from core.paths import ROOT_DIR


async def build_checkpointer(exit_stack: AsyncExitStack) -> AsyncSqliteSaver:
	"""初始化 SQLite 异步持久化 Checkpointer（AsyncSqliteSaver），
	并由外部 AsyncExitStack 托管其生命周期，避免数据库连接的提前关闭或泄漏。"""
	db_path = ROOT_DIR / settings.checkpoint_db_path
	db_path.parent.mkdir(parents=True, exist_ok=True)
	checkpointer = await exit_stack.enter_async_context(
		AsyncSqliteSaver.from_conn_string(str(db_path))
	)
	logger.info("持久化状态库已就绪: {}", db_path)
	return checkpointer
