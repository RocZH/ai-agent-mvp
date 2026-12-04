from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
	model_config = SettingsConfigDict(
		env_file=".env",
		env_file_encoding="utf-8",
		extra="ignore",
	)

	# LLM 配置
	openai_api_key: str = "ollama"
	# ChatOpenAI 会自动在 OPENAI_BASE_URL 后面拼接 /chat/completions
	openai_base_url: str = "http://192.168.10.8:11434/v1"  # 注意 Ollama 的 OpenAI 兼容端点统一挂载在 /v1 路径下
	model_name: str = "qwen3:0.6b"

	# Weather MCP 服务端/客户端共用配置
	weather_mcp_host: str = "127.0.0.1"
	weather_mcp_port: int = 8001
	weather_mcp_token: str = ""

	# 飞书机器人配置
	feishu_app_id: str = ""
	feishu_app_secret: str = ""

	# A2A 服务端配置
	a2a_server_host: str = "127.0.0.1"
	a2a_server_port: int = 8002
	a2a_server_token: str = ""

	# LangGraph 持久化状态库路径
	checkpoint_db_path: str = "data/agent_checkpoints.db"

	@property
	def weather_mcp_url(self) -> str:
		return f"http://{self.weather_mcp_host}:{self.weather_mcp_port}/mcp"


settings = Settings()
