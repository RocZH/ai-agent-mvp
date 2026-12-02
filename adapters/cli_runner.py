import asyncio
import uuid
from contextlib import AsyncExitStack
from typing import Any

from langgraph.types import Command
from core.agent_builder import build_agent
from core.logger import logger


async def run_cli() -> None:
	async with AsyncExitStack() as exit_stack:
		agent = await build_agent(exit_stack)
		thread_id = f"cli-{uuid.uuid4().hex[:8]}"

		print(f"\n🤖 本地调试终端已启动 (当前会话 thread_id={thread_id})")
		print("💡 输入 'new' 开启新会话，输入 'exit' 退出。\n")

		while True:
			raw_input = input("你: ").strip()
			# 清洗终端中文输入法下删除/回退可能产生的孤立代理字符（如 \udce6）
			user_input = raw_input.encode("utf-8", errors="ignore").decode("utf-8")
			if not user_input:
				continue
			if user_input.lower() in {"exit", "quit"}:
				print("再见！")
				break
			if user_input.lower() == "new":
				thread_id = f"cli-{uuid.uuid4().hex[:8]}"
				print(f"\n🔄 已开启全新会话: thread_id={thread_id}\n")
				continue

			config = {"configurable": {"thread_id": thread_id}}
			payload: Any = {"messages": [("user", user_input)]}

			while True:
				result = await agent.ainvoke(payload, config=config)

				# 检查是否命中 HITL 位置审批断点
				if "__interrupt__" in result:
					interrupt_val = result["__interrupt__"][0].value
					# 兼容可能存在多个 interrupt 对象的情况，通常取第一个的 value
					action_requests = interrupt_val.get("action_requests", [])
					decisions = []

					total = len(action_requests)
					if total > 1:
						print(f"\n⚠️  [批量权限申请] 助手本轮并发请求执行 {total} 个敏感操作，请逐一确认：")
					# 遍历 action_requests 并通过 decisions.append(decision) 收集每项结果，确保 len(decisions) == len(action_requests)
					for idx, action in enumerate(action_requests, start=1):
						tool_name = action["name"]
						tool_args = action["args"]
						logger.warning(
							"HITL 断点触发 ({}/{}) | 工具: {} | 参数: {}",
							idx, total, tool_name, tool_args
						)

						prefix = f"({idx}/{total}) " if total > 1 else ""
						tool_label = tool_name
						if tool_name == "get_location":
							print(f"\n⚠️  {prefix}[位置权限申请] 助手请求获取您的当前坐标: {tool_args}")
							tool_label = "位置信息使用"
						else:
							print(f"\n⚠️  {prefix}[工具执行申请] 助手请求调用 `{tool_name}`，参数: {tool_args}")

						choice = input("是否允许？(y=同意 / n=拒绝): ").strip().lower()

						if choice == "y":
							decision = {"type": "approve"}
						else:
							decision = {
								"type": "reject",
								"message": f"用户拒绝了 `{tool_label}` 的授权，请直接告知用户因未获得授权无法完成该操作。",
							}

						logger.info("HITL 人工决策记录 ({}/{}): {} -> {}", idx, total, tool_name, decision["type"])
						decisions.append(decision)

					# 一次性提交与 action_requests 数量严格对齐的 decisions 列表
					payload = Command(resume={"decisions": decisions})
					continue

				# 无断点，打印最终助手回复
				reply = result["messages"][-1].content
				print(f"\nAI:\n{reply}\n")
				break


if __name__ == "__main__":
	asyncio.run(run_cli())
