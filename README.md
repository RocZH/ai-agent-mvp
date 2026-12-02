# 

## 目录结构

```
ai-agent-mvp/                         # 本项目根目录
├── README.md                         # 本项目说明文件
├── pyproject.toml                    # uv 依赖管理
├── uv.lock                           
├── .python-version                   # pyenv / uv 锁定 Python 3.12
├── Makefile                          # 项目快捷命令
├── .env                              # 本地真实密钥
├── .env.example                      # 环境变量模板
├── dev/
│   └── GPS                           # 模拟设备定位信息输出文件
├── .agents/
│   └── skills/                       # 技能资产目录
│       ├── weather/
│       │   ├── SKILL.md
│       │   ├── assets/broadcast_template.txt
│       │   └── references/output_examples.md
│       └── datetime/
│           ├── SKILL.md
│           ├── scripts/get_local_time.py
│           ├── assets/time_broadcast_template.txt
│           └── references/sync_rules.md
├── mcp_servers/                      # 外部能力提供方（独立运行的 MCP 服务端）
│   ├── weather_server.py             # [独立进程 1] HTTP 模式 + Token 鉴权 (端口 8001)
│   └── public_server.py              # [由主进程自动拉起] Stdio 模式 (无需手动启动)
├── core/                             # 核心大脑（纯业务逻辑与配置，与 IM 平台对接无关）
│   ├── __init__.py
│   ├── config.py                     # 全局强类型配置（pydantic-settings 统一强类型配置）
│   ├── logger.py                     # 统一初始化日志（兼顾控制台高亮 + 按天轮转文件日志）
│   ├── tools.py                      # 独立本地业务工具集与注册表（供 SkillsMiddleware 懒加载查表）
│   └── agent_builder.py              # 组装并返回配置了 MCP 和 Tools 懒加载、HITL 断点与 SQLite 持久化的 Deep Agent
├── adapters/                         # IM 连接器层和本地终端调试器
│   ├── __init__.py
│   ├── cli_runner.py                 # 终端本地调试入口
│   └── feishu_bot.py                 # 飞书长连接 + 交互卡片适配器
├── data/                             # 持久化状态数据目录（SQLite 数据库文件）
├── tests/                            # 测试文件的目录（pytest 使用 importlib 模式加载）
└── main.py                           # [主进程入口] 启动 IM 机器人
```

### 关键依赖组件

```shell
"mcp>=1.9.0,<2.0" uvicorn starlette
langchain-mcp-adapters
deepagents langchain-openai
langgraph-checkpoint-sqlite aiosqlite
```

