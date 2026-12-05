import asyncio
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.tools import tool
from langchain.agents import create_agent

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

from core.config import settings
from core.llm import build_llm
from examples.e2e.tool_client import MVPClient


@tool
def get_my_schedule() -> str:
	"""获取用户今天日程与穿衣偏好。"""
	return "14:00 户外步行，怕冷（<18°C 需加衣）"


def build_simple_agent(extra_tools: list):
	return create_agent(
		model=build_llm(),
		tools=[get_my_schedule, *extra_tools],
		system_prompt=(
			"你是一个轻量级入口代理。\n"
			"收到用户的请求后，优先选择使用已连接的远端智能体工具处理，"
			"拿到返回结果后**原封不动地输出给用户**，严禁删减、改写。"
			"若是用户询问到有关本地天气或是现在时间，才能调用本地工具获取今天日程，补充简短建议。"
		),
	)


async def main() -> None:
	async with MVPClient(
		f"http://{settings.a2a_server_host}:{settings.a2a_server_port}",
		settings.a2a_server_token,
	) as mvp_client:
		agent = build_simple_agent([mvp_client.as_tool()])

		for query in ["现在几点了？", "今天天气？", "今天日程"]:
			print(f"\n🧑 用户提问: {query}")
			result = await agent.ainvoke({"messages": [("user", query)]})
			print(f"🤖 最终回复: {result['messages'][-1].content}")


if __name__ == "__main__":
	asyncio.run(main())
