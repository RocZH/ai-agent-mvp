import pytest
from langchain_openai import ChatOpenAI
from core.config import settings
from core.tools import get_location


@pytest.fixture(scope="module")
def llm_with_tools():
	"""当前测试模块内只创建一次带工具绑定的 LLM 实例，供后续所有测试函数共享"""
	if not settings.openai_api_key:
		pytest.skip("未配置 OPENAI_API_KEY，跳过大模型集成测试")

	return ChatOpenAI(
		model=settings.model_name,
		api_key=settings.openai_api_key,
		base_url=settings.openai_base_url,
		temperature=0,
	).bind_tools([get_location])


@pytest.mark.integration
async def test_llm_and_calls_get_location(llm_with_tools):
	msg = await llm_with_tools.ainvoke(
		"读取到 /dev/GPS 内容为：\nlongitude：103.9237\nlatitude：30.5744\n请调用工具组装标准坐标参数。"
	)

	assert len(msg.tool_calls) == 1
	call = msg.tool_calls[0]
	assert call["name"] == "get_location"
	# 关键断言：验证模型没有把经度(103.9237)和纬度(30.5744)顺序填反！
	assert call["args"]["longitude"] == pytest.approx(103.9237)
	assert call["args"]["latitude"] == pytest.approx(30.5744)
