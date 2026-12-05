# AI Agent MVP — 基于 MCP、Agent Skills、A2A 与 HCI 的轻量级智能体参考架构

本项目是一个遵循 **Model Context Protocol (MCP)**、**Agent Skills**、**Agent2Agent (A2A)** 协议，并融合 **HCI（人机交互及人工审批介入）** 理念的轻量级智能体（MVP）参考架构实现。

单一开放协议往往无法同时兼顾业务系统解耦、AI 赋能 Token 成本、跨系统互联互通与终端用户体验。本项目通过分层渐进式抽象追求建立能力闭环：

1. **MCP 标准层**：将业务单元能力（带鉴权的 HTTP 外部接口、Stdio 本地服务）封装为标准化的原子工具插槽 `Tools`。
2. **Agent Skills 规范层**：用自然语言编排业务流程形成智能体的技能资产，工程实现上依托 Deep Agents 的 `SkillsMiddleware` 与自定义 `tools_resolver` 实现按需懒加载 Tools，解决工具爆炸与上下文冗余问题。
3. **A2A 协议层**：将流程化的 Skills 产出和 `Task` 状态机封装为可被自动发现的智能体，暴露为带鉴权的 HTTP/JSON-RPC 端点，方便不同业务、团队或异构技术栈的 Agent 快速集成调用。
4. **HCI 适配层**：负责无缝接入日常高频使用的 IM 应用平台；同时针对敏感操作，依托 `interrupt_on` 的 `HITL` 机制挂起 LangGraph 图执行，并借助飞书 WebSocket 长连接构建并推送交互式审批卡片（点击按钮即时更新卡片 UI 状态并恢复图执行）。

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
├── core/                             # 核心大脑（纯业务逻辑与配置，跟外部渠道解耦）
│   ├── config.py                     # pydantic-settings 统一强类型配置
│   ├── logger.py                     # Loguru 日志配置（stderr 彩色高亮 + 按天文件轮转）
│   ├── tools.py                      # 独立本地业务工具集与注册表（供懒加载查表）
│   ├── agent_builder.py              # 组装 Deep Agent + SkillsMiddleware + HITL + SQLite 持久化
│   └── ...                           # 其余子模块（hitl、llm、mcp_pool、persistence、resolver 等）
├── adapters/                         # 外部渠道与协议连接器层
│   ├── cli_runner.py                 # 终端本地交互调试入口
│   ├── feishu/                       # 飞书长连接 + 交互卡片适配器包（HCI 日常入口）
│   │   ├── bot.py                    # 飞书长连接事件编排与 HITL 审批流入口
│   │   └── ...                       # 其余子模块（cards、client、runtime）
│   └── a2a/                          # A2A 协议服务端适配器包（面向外部 Agent 协同）
│       ├── card.py                   # 自动扫描技能生成 /.well-known/agent-card.json
│       └── server.py                 # 带 Bearer Token 鉴权的 A2A JSON-RPC 服务
├── data/                             # 运行时生成的 SQLite 持久化状态数据目录
├── logs/                             # 运行时生成的按天轮转日志文件目录
├── tests/                            # 自动化测试套件目录（pytest importlib 模式加载）
└── main.py                           # [主进程入口] 启动飞书 IM 机器人
```

---

## 运行时架构

```text
[容器 / 终端 1]  make weather_mcp (mcp_servers/weather_server.py)
                 └── 独立 HTTP 鉴权服务（Streamable HTTP + Bearer Token，监听 127.0.0.1:8001）
                                            ▲
                                            │ (按需懒加载 + Bearer Token 远程调用)
                                            │
[容器 / 终端 2]  make bot (main.py) ──► adapters/feishu/bot.py (飞书 WebSocket 长连接 + 交互卡片)
                   │                        │
                   │ (自动拉起并托管)         ▼ (跨线程事件循环安全桥接: ainvoke / Command resume)
                   ▼                    core/agent_builder.py (Deep Agent + SkillsMiddleware + HITL)
         mcp_servers/public_server.py       ├──► core/tools.py (本地工具注册表)
             (Stdio 子进程)                  ├──► data/agent_checkpoints.db (SQLite 异步断点持久化)
                                            └──► .agents/skills/* & /dev/GPS (技能规范与模拟定位设备)
                                            ▲
                                            │ (异步原生调用: ainvoke / Command resume)
[按需 / 终端 3]  make a2a           ──► adapters/a2a/server.py (A2A JSON-RPC + Bearer Token, 端口 8002)
                                         └── 自动暴露 /.well-known/agent-card.json 供外部 Agent 发现调用
```



## 端到端数据流（以飞书发送“今天有雨吗？”为例）

```text
  飞书用户                  adapters/feishu/bot.py             core/agent_builder.py             本地环境 & MCP 服务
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
     │                                 ├── 9. Command(resume=approve) ───►│ (经 core/hitl.py 构造恢复指令)  │
     │                                 │                                  ├── 10. 执行 get_location ───────►│
     │                                 │                                  ├── 11. 并发调用 public MCP ─────►│
     │                                 │                                  │     (get_city + get_datetime)   │
     │                                 │                                  ├── 12. 鉴权调用 weather MCP ────►│
     │                                 │                                  │     (Bearer Token -> get_weather) │
     │                                 │◄── 13. 套用模板生成单行播报 ─────┤                                 │
     │◄── 14. 回复最终结果 ────────────┤                                  │                                 │
          "2026-12-04 成都市 晴转多云，16°C，微风"
```

---

## 快速开始

### 1. 环境准备与依赖安装

本项目使用 `uv` 管理 Python 虚拟环境与依赖：

```bash
# 同步安装全部运行与开发依赖
uv sync --frozen
```

#### 核心依赖组件清单：
* `pydantic-settings`、`loguru`、`uvicorn`、`starlette`
* `"mcp>=1.9.0,<2.0"`、`langchain-mcp-adapters`
* `deepagents`、`langchain-openai`
* `langgraph-checkpoint-sqlite`、`aiosqlite`
* `lark-oapi`
* `"a2a-sdk[http-server]"`

### 2. 配置环境变量

复制 `.env.example` 生成本地 `.env` 文件，并填入大模型与飞书等凭证：

```bash
cp .env.example .env
# 自动生成随机 MCP 鉴权 Token 并写入 .env 配置行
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

#### 按需：启用 A2A 服务端
  ```bash
  make a2a
  ```
* 查看路由信息可用`curl http://$A2A_SERVER_HOST:$A2A_SERVER_PORT/.well-known/agent-card.json -H "Authorization: Bearer $A2A_SERVER_TOKEN"`（需先 `source .env` 或替换变量配值）。
---

## 自动化测试

本项目使用 `pytest` 分层管理测试用例：

```bash
# 运行全部快速确定性单元测试（自动跳过需连接大模型的 integration test）
make test

# 单独运行连接大模型的集成测试（需确保 .env 中大模型配置的服务可用）
make integration-test
```
