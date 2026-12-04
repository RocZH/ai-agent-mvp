import asyncio
import threading
from collections.abc import Awaitable, Callable, Coroutine
from concurrent.futures import Future
from contextlib import AsyncExitStack
from typing import Any, TypeVar

T = TypeVar("T")


class AsyncLoopRunner:
	"""后台异步事件循环运行器。

	用于在独立守护线程中运行 asyncio 事件循环，托管需要跨请求保持存活的异步资源
	（如 SQLite 连接池、MCP stdio 子进程），并允许外部同步回调线程安全地向其中投递协程任务。
	"""

	def __init__(self, thread_name: str = "AgentAsyncLoop") -> None:
		self._loop = asyncio.new_event_loop()
		self._thread_name = thread_name
		self._ready_event = threading.Event()
		self._startup_error: Exception | None = None

	@property
	def loop(self) -> asyncio.AbstractEventLoop:
		return self._loop

	def start(self, bootstrap_coro_factory: Callable[[AsyncExitStack], Awaitable[None]], timeout: float = 60.0) -> None:
		"""启动后台事件循环线程，等待异步初始化完成后返回。"""

		async def _runner() -> None:
			try:
				async with AsyncExitStack() as exit_stack:
					await bootstrap_coro_factory(exit_stack)
					self._ready_event.set()
					# 持续挂起以保持 exit_stack 内的数据库连接池和 MCP 子进程存活
					await asyncio.Future()
			except Exception as exc:
				self._startup_error = exc
				self._ready_event.set()
			# raise		# 主线程的 start() 已经通过 self._startup_error 把它包装成 RuntimeError 正常抛出了

		def _thread_target() -> None:
			asyncio.set_event_loop(self._loop)
			self._loop.run_until_complete(_runner())

		thread = threading.Thread(target=_thread_target, daemon=True, name=self._thread_name)
		thread.start()

		if not self._ready_event.wait(timeout=timeout):
			raise TimeoutError(f"后台异步运行时初始化超时 ({timeout}s)")

		if self._startup_error is not None:
			raise RuntimeError("后台异步运行时初始化失败") from self._startup_error

	def submit(self, coro: Coroutine[Any, Any, T]) -> Future[T]:
		"""从外部同步线程向后台主事件循环线程安全地投递协程任务。"""
		return asyncio.run_coroutine_threadsafe(coro, self._loop)
