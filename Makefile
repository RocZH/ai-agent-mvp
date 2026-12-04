.PHONY: init-token weather_mcp cli bot a2a test integration-test test-one t

# 0. 自动生成新 Token 并替换 .env 里的配置行：
init-token:
	@uv run python -c 'import secrets, pathlib; p = pathlib.Path(".env"); text = p.read_text() if p.exists() else ""; token = secrets.token_hex(32); lines = [l for l in text.splitlines() if not l.startswith("WEATHER_MCP_TOKEN=")]; lines.append(f"WEATHER_MCP_TOKEN={token}"); p.write_text("\n".join(lines) + "\n"); print(f"已写入新 Token 到 .env: WEATHER_MCP_TOKEN={token[:8]}...")'
	@uv run python -c 'import secrets, pathlib; p = pathlib.Path(".env"); text = p.read_text() if p.exists() else ""; token = secrets.token_hex(32); lines = [l for l in text.splitlines() if not l.startswith("A2A_SERVER_TOKEN=")]; lines.append(f"A2A_SERVER_TOKEN={token}"); p.write_text("\n".join(lines) + "\n"); print(f"已写入新 Token 到 .env: A2A_SERVER_TOKEN={token[:8]}...")'

# 1. 启动带 Token 鉴权的天气 MCP 服务端（终端 1）
weather_mcp:
	uv run python mcp_servers/weather_server.py

# 2. 本地终端交互式测试（终端 2）
cli:
	uv run python -m adapters.cli_runner

# 3. 启动飞书长连接机器人（终端 2）
bot:
	uv run python main.py

# 4. 启用带 Token 鉴权的 A2A 服务端
#curl http://127.0.0.1:8002/.well-known/agent-card.json -H "Authorization: Bearer $$A2A_SERVER_TOKEN"
a2a:
	uv run python -c "from adapters.a2a.server import run_a2a_server; run_a2a_server()"

# 5. 运行单元测试
test:
	uv run pytest -v

integration-test:
	uv run pytest -o addopts="" -m integration -v

# 把简写解析为测试文件路径，比如：resolver / test_resolver -> tests/test_resolver.py；
# 已含路径或 .py（含 ::用例 写法）的原样保留
_resolve = $(if $(or $(findstring /,$(1)),$(findstring .py,$(1))),$(1),tests/test_$(patsubst test_%,%,$(1)).py)

# 只运行指定的一个或几个测试模块（T 必填，多个用空格分隔；K 可选，按关键字过滤用例），比如：
#    make test-one T=resolver
#    make test-one T=test_resolver
#    make test-one T="resolver tools"
#    make test-one T=tests/test_resolver.py
#    make test-one T=tests/test_resolver.py::test_unknown_names_return_empty
#    make test-one T=resolver K=unknown
test-one:
	@test -n "$(T)" || { echo '用法: make test-one T=<模块简写|路径> [K=<关键字>]，例: make test-one T="resolver tools"'; exit 1; }
	uv run pytest -v $(foreach t,$(T),$(call _resolve,$(t))) $(if $(K),-k "$(K)")

# test-one 的别名，比如：make t T=test_resolver
t: test-one
