# AI Agent MVP — 基于 Agent Skills 与 MCP 的轻量级智能体参考架构

本项目是一个遵循 **Agent Skills 开放规范** 与 **Model Context Protocol (MCP)** 标准的轻量智能体（MVP）实现。

它依托 Deep Agents 的 `SkillsMiddleware` 与自定义 `tools_resolver`，首轮对话上下文不暴露任何业务工具与 MCP Schema，仅当大模型读取对应技能的 `SKILL.md` 后，才动态解锁对应的本地工具及 MCP 服务工具组。

敏感操作人机协同（HITL）依托 `interrupt_on` 拦截目标工具，挂起 LangGraph 图执行并推送审批请求，并通过飞书 WebSocket 长连接主动出站建连，支持交互式审批卡片（点击按钮即时更新卡片状态并恢复图执行）。

---

## 工程目录结构

```text
ai-agent-mvp/                         # 本项目根目录
├── README.md                         # 本项目说明文件
├── pyproject.toml                    # uv 依赖与 pytest 配置管理
├── uv.lock                           # 锁定依赖版本树
├── .python-version                   # pyenv / uv 锁定 Python 3.12
├── Makefile                          # 项目快捷命令入口
├── .env                              # 本地真实密钥（已在 .gitignore 中忽略）
├── .env.example                      # 环境变量配置模板
├── dev/
│   └── GPS                           # 模拟设备定位信息输出文件
├── .agents/
│   └── skills/                       # 技能资产目录（与业务代码解耦）
│       ├── weather/
│       │   ├── SKILL.md              # 天气查询与播报操作规范
│       │   ├── assets/
│       │   │   └── broadcast_template.txt
│       │   └── references/
│       │       └── output_examples.md
│       └── datetime/
│           ├── SKILL.md              # 时间查询与系统同步巡检规范
│           ├── scripts/
│           │   └── get_local_time.py # 获取本机实时系统时间与时区
│           ├── assets/
│           │   └── time_broadcast_template.txt
│           └── references/
│               └── sync_rules.md
├── mcp_servers/                      # 外部能力提供方（MCP 服务端）
│   ├── weather_server.py             # [独立进程 1] HTTP 模式 + Token 鉴权 (端口 8001)
│   └── public_server.py              # [由主进程自动拉起] Stdio 模式 (无需手动启动)
├── core/                             # 核心大脑（纯业务逻辑与配置，与 IM 平台解耦）
│   ├── __init__.py
│   ├── config.py                     # pydantic-settings 统一强类型配置
│   ├── logger.py                     # Loguru 日志配置（stderr 彩色高亮 + 按天文件轮转）
│   ├── tools.py                      # 独立本地业务工具集与注册表（供懒加载查表）
│   └── agent_builder.py              # 组装 Deep Agent + SkillsMiddleware + HITL + SQLite 持久化
├── adapters/                         # 渠道连接器层与本地调试器
│   ├── __init__.py
│   ├── cli_runner.py                 # 终端本地交互调试入口
│   └── feishu_bot.py                 # 飞书长连接 + 交互卡片适配器
├── data/                             # 运行时生成的 SQLite 持久化状态数据目录
├── logs/                             # 运行时生成的按天轮转日志文件目录
├── tests/                            # 自动化测试套件（pytest importlib 模式加载）
│   ├── test_mcp_servers.py           # 双 MCP 服务连通性与 401 Token 鉴权测试
│   ├── test_skills_assets.py         # 技能 Frontmatter、模板占位符与脚本执行测试
│   ├── test_tools.py                 # 本地工具参数范围校验单元测试
│   └── test_llm_bind_tools.py        # 大模型 Function Calling 集成测试
└── main.py                           # [主进程入口] 启动飞书 IM 机器人
```



## 运行时架构

---

```text
[容器 / 终端 1]  make weather_mcp (mcp_servers/weather_server.py)
                 └── 独立 HTTP 鉴权服务（Streamable HTTP + Bearer Token，监听 127.0.0.1:8001）
                                            ▲
                                            │ (按需懒加载 + Bearer Token 远程调用)
                                            │
[容器 / 终端 2]  make bot (main.py) ──► adapters/feishu_bot.py (飞书 WebSocket 长连接 + 交互卡片)
                   │                        │
                   │ (自动拉起并托管)         ▼ (跨线程事件循环安全桥接: ainvoke / Command resume)
                   ▼                    core/agent_builder.py (Deep Agent + SkillsMiddleware + HITL)
         mcp_servers/public_server.py       ├──► core/tools.py (本地工具注册表)
             (Stdio 子进程)                  ├──► data/agent_checkpoints.db (SQLite 异步断点持久化)
                                            └──► .agents/skills/* & /dev/GPS (技能规范与模拟定位设备)

```



## 端到端数据流（以飞书发送“今天有雨吗？”为例）

```text
  飞书用户                    adapters/feishu_bot.py            core/agent_builder.py             本地环境 & MCP 服务
     │                                 │                                  │                                 │
     ├── 1. 发送消息 "今天有雨吗？" ────►│                                  │                                 │
     │                                 ├── 2. 桥接至主循环 ainvoke ──────►│ (首轮零暴露任何业务工具)         │
     │                                 │                                  ├── 3. 并发 read_file(SKILL.md) ─►│
     │                                 │                                  │◄── 懒加载解锁 get_location & MCP ┤
     │                                 │                                  ├── 4. 并发读 /dev/GPS 与模板 ───►│
     │                                 │                                  │                                 │
     │                                 │                                  ├── 5. 准备调用 get_location ─────┤
     │                                 │                                  │    [⚠️ 命中 HITL 断点挂起]       │
     │                                 │                                  │    (状态存入 SQLite Checkpoints) │
     │                                 │◄── 6. 返回 __interrupt__ ────────┤                                 │
     │◄── 7. 推送橙色审批卡片 ─────────┤                                  │                                 │
     │      [✅ 允许获取] [❌ 拒绝]     │                                  │                                 │
     │                                 │                                  │                                 │
     ├── 8. 点击 [✅ 允许获取] ───────►│                                  │                                 │
     │◄── (卡片即时更新为绿色已授权) ──┤                                  │                                 │
     │                                 ├── 9. Command(resume=approve) ───►│                                 │
     │                                 │                                  ├── 10. 执行 get_location ───────►│
     │                                 │                                  ├── 11. 并发调用 public MCP ─────►│
     │                                 │                                  │     (get_city + get_datetime)   │
     │                                 │                                  ├── 12. 鉴权调用 weather MCP ────►│
     │                                 │                                  │     (Bearer Token -> get_weather) │
     │                                 │◄── 13. 套用模板生成单行播报 ─────┤                                 │
     │◄── 14. 回复最终结果 ────────────┤                                  │                                 │
          "2026-12-03 成都市 晴转多云，16°C，微风"

```



## 快速开始

### 1. 环境准备与依赖安装

本项目使用 `uv` 管理 Python 虚拟环境与依赖：

```bash
# 同步安装全部运行与开发依赖
uv sync --frozen
```

核心依赖组件清单：
* `pydantic-settings`、`loguru`
* `"mcp>=1.9.0,<2.0"`、`uvicorn`、`starlette`、`langchain-mcp-adapters`
* `deepagents`、`langchain-openai`
* `langgraph-checkpoint-sqlite`、`aiosqlite`
* `lark-oapi`

### 2. 配置环境变量

复制 `.env.example` 生成本地 `.env` 文件，并填入大模型与飞书等凭证：

```bash
cp .env.example .env
# 自动生成高强度随机 MCP 鉴权 Token 并写入 .env 配置行
make init-token
```

### 3. 启动运行

#### 第一步：启动鉴权 MCP 服务（终端 1）
```bash
make weather_mcp
```

#### 第二步：选择启动方式（终端 2）
* **方式 A：本地终端交互调试**
  
  ```bash
  make cli
  ```
  * 支持输入 `new` 重置当前会话上下文，输入 `exit` 退出。
* **方式 B：启动飞书长连接机器人**
  
  ```bash
  make bot
  ```
  * 在飞书聊天窗口支持发送 `/new` 开启全新会话上下文。

在选择 `方式 B` 接入飞书前，请在 [飞书开放平台](https://open.feishu.cn/app) 自建应用后台完成以下配置并**发布新版本**：

1. **应用能力**：添加并开启 **「机器人」** 能力。
2. **权限管理**：
   * 开通 **「读取用户发给机器人的单聊消息」**（`im:message.p2p_msg:readonly`）
   * 开通 **「以应用的身份发消息」**（`im:message:send_as_bot`）
   * *(如需在群聊 `@机器人` 使用，额外开通 `im:message.group_at_msg:readonly`)*
3. **事件配置**：订阅方式选择 **「使用长连接接收事件」**，添加事件 **「接收消息」**（`im.message.receive_v1`）。
4. **回调配置**：订阅方式选择 **「使用长连接接收回调」**，添加回调 **「卡片回传交互」**（`card.action.trigger`）。

---

## 自动化测试

本项目使用 `pytest` 分层管理测试用例：

```bash
# 运行全部快速确定性单元测试（自动跳过需连接大模型的 integration test）
make test

# 单独运行连接大模型的集成测试（需确保 .env 中大模型配置的服务可用）
make integration-test
```
