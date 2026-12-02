from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
	model_config = SettingsConfigDict(
		env_file=".env",
		env_file_encoding="utf-8",
		extra="ignore",
	)

	# LLM 配置
	openai_api_key: str = ""
	openai_base_url: str = "http://192.168.10.2:11434"
	model_name: str = "qwen3.5:4b"

	# Weather MCP 服务端/客户端共用配置
	weather_mcp_host: str = "127.0.0.1"
	weather_mcp_port: int = 8001
	weather_mcp_token: str = "weather-secret-token-2026"

	# 飞书机器人配置
	feishu_app_id: str = ""
	feishu_app_secret: str = ""

	@property
	def weather_mcp_url(self) -> str:
		return f"http://{self.weather_mcp_host}:{self.weather_mcp_port}/mcp"


settings = Settings()
