.PHONY: init-token weather_mcp cli bot test integration-test

# 0. 自动生成新 Token 并替换 .env 里的配置行：
init-token:
	@uv run python -c 'import secrets, pathlib; p = pathlib.Path(".env"); text = p.read_text() if p.exists() else ""; token = secrets.token_hex(32); lines = [l for l in text.splitlines() if not l.startswith("WEATHER_MCP_TOKEN=")]; lines.append(f"WEATHER_MCP_TOKEN={token}"); p.write_text("\n".join(lines) + "\n"); print(f"已写入新 Token 到 .env: WEATHER_MCP_TOKEN={token[:8]}...")'

# 1. 启动带 Token 鉴权的天气 MCP 服务（终端 1）
weather_mcp:
	uv run python mcp_servers/weather_server.py

# 2. 本地终端交互式测试（终端 2）
cli:
	uv run python -m adapters.cli_runner

# 3. 启动飞书长连接机器人（终端 2）
bot:
	uv run python main.py

# 4. 运行单元测试
test:
	uv run pytest -v

integration-test:
	uv run pytest -o addopts="" -m integration -v
