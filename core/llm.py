from langchain_openai import ChatOpenAI

from core.config import settings


def build_llm() -> ChatOpenAI:
	"""初始化大模型 ChatOpenAI"""
	return ChatOpenAI(
		model=settings.model_name,
		api_key=settings.openai_api_key,
		base_url=settings.openai_base_url,
		temperature=0,
		max_tokens=131072,  # 对齐非思考模式下的 max_completion_tokens 上调
		extra_body={
			"enable_thinking": False,  # <-- 关闭思考模式
			"prompt_cache_options": {"mode": "implicit"},  # <-- 开启自动缓存
		},
	)
