# Kanade Core 架构说明

## 0. 结论先行

Kanade Core 不是 AstrBot 的“换皮”，也不是对桌面壳的二进制逆向工程。  
本机 AstrBot 的 Python 后端源码可读，因此本项目采用：

1. **源码级架构分析**：确认生命周期、消息管线、插件 API、Provider、持久化边界；
2. **领域重写**：只复刻长期需要的核心能力；
3. **兼容迁移**：读取 AstrBot 的非敏感持久数据，不复制运行时、证书和原始日志；
4. **桌面化封装**：本机 FastAPI 服务 + Tkinter 控制台 + Edge app 窗口。

这样避免把 AstrBot 的升级风险、插件权限模型和大量历史兼容层带进新项目。

## 1. AstrBot 的分层

```text
Tauri 桌面壳
  └─ launch_backend.py
       └─ Python ASGI/FastAPI 后端 (6185)
            ├─ CoreLifecycle
            │    ├─ SQLite / migrations
            │    ├─ SharedPreferences / UMO profiles
            │    ├─ PersonaManager
            │    ├─ ProviderManager
            │    ├─ PlatformManager
            │    ├─ ConversationManager / History
            │    ├─ KnowledgeBase
            │    ├─ CronJobManager (APScheduler)
            │    ├─ PluginManager (Star)
            │    ├─ PipelineScheduler
            │    └─ EventBus
            └─ Platform adapters
                 └─ aiocqhttp (OneBot v11 reverse WS) ↔ NapCat
```

### 消息管线

AstrBot 的入站消息不是直接进插件，而是被规范化为 `AstrMessageEvent`，再按固定阶段执行：

```text
Platform adapter
  → normalize message components / session / sender
  → EventBus
  → WakingCheck
  → WhitelistCheck
  → SessionStatus
  → RateLimit
  → ContentSafety
  → PreProcess
  → Process (Star handlers / LLM agent)
  → ResultDecorate
  → Respond
```

每个阶段可停止传播；异步生成器让 pre/post 逻辑可以包住后续阶段。这是 AstrBot 最值得借鉴的部分：**把“是否响应、谁来响应、怎么发送”拆成可拦截的阶段**。

### 插件与命令

Star 插件通过装饰器注册：

- `@filter.command` / `command_group`：命令
- `@filter.regex`：正则消息
- `@filter.on_llm_request` / `on_llm_response`：LLM 前后钩子
- `@llm_tool`：模型工具
- 平台适配器注册、Provider 注册

`Context` 提供对 Provider、Platform、Conversation、Persona、KnowledgeBase、Cron、EventBus 的受控访问。插件有优先级、过滤器、启用状态和生命周期。

**不直接复刻的原因**：动态导入任意插件、自动安装依赖、没有强隔离的本地工具权限，不适合作为个人桌面 Bot 的长期安全边界。

### Provider 与持久化

- ProviderManager 统一 chat / STT / TTS / embedding / rerank；
- Provider 可按会话选择，偏好写入 SharedPreferences；
- 会话、历史、人格、Provider、Cron 等主要在 SQLite；
- 配置是文件 + profile 元数据；
- 插件数据经常是 JSON/JSONL 混合，生命周期和 schema 由插件自己维护。

AstrBot 的强项是“生态和兼容”，弱项是“边界和可控性”。Kanade Core 选择保留强项中的**事件规范化、Provider 抽象、持久会话**，放弃历史兼容和动态插件面。

## 2. Kanade Core 的架构

```text
NapCat
  │ OneBot v11 reverse WS
  ▼
OneBotClient
  ├─ 解析 message segments
  ├─ 白名单 / 唤醒 / 去重
  ├─ 记录原始 user message
  └─ CommandRegistry.dispatch
       ├─ 命中命令 → CommandResult(text/image) → OneBot send
       └─ 未命中 → BotAgent
            ├─ 人格
            ├─ 最近会话
            ├─ 全局记忆
            ├─ 当前玩家档案
            ├─ Provider (OpenAI-compatible remote)
            └─ ToolBox (time / memory / player / remember / optional PC)
  ▼
SQLite (WAL)
  ├─ settings
  ├─ providers
  ├─ messages / sessions
  ├─ memories
  ├─ players
  ├─ bookings
  ├─ points
  ├─ presence_state
  ├─ audit
  └─ auth_sessions
```

### 为什么命令层在 Agent 之前

AstrBot 的插件通常在 Process 阶段运行，而 LLM 也是 Process 的一种。Kanade Core 把命令层放在 Agent 之前，原因：

- 店务命令是确定性的，不应该让模型“猜”；
- 冷却、权限、包场判断需要稳定执行；
- `/j` 的图片和 `/bz` 的点数不能依赖模型输出；
- 未命中命令时仍保留完整的 LLM 对话能力。

### 店务领域层

`app/whosin/` 与 OneBot、FastAPI 解耦：

| 模块 | 职责 |
|---|---|
| `botapi.py` | 站点 `/api/botAction`，`getPresentUsers` / `bindQq`，错误映射 |
| `venue.py` | 站点登录 Cookie、`/api/forceleave`、最近扣费、价格页 |
| `booking.py` | 包场文本解析、活动窗口、格式化 |
| `render.py` | Pillow 本地卡片，无浏览器依赖 |
| `service.py` | 面向命令层的用例：查询/绑定/离店/价格/图片 |
| `scheduler.py` | 进离店轮询、差分、目标播报 |

**图片渲染**：原插件用 Jinja2 + Playwright/Edge。新核心改用 Pillow 直接绘制 900×1200 卡片，优点是部署轻、无浏览器依赖；缺点是模板自由度较低。若以后需要原版视觉，可替换 `render.py`，不影响命令层。

### 数据模型

新增表：

- `bookings`：包场/包机窗口、机台、创建者
- `points`：本地 QQ 点数账户
- `presence_state`：最近一次在店快照（JSON）
- `players` 扩展：`count`、`active_hours`、`group_role`、`site_nick`、`last_seen`、`source`

迁移采用 `PRAGMA table_info` 检查后 `ALTER TABLE`，对已有数据库幂等；不删除旧列、不清空表。

## 3. 生命周期

```text
lifespan:
  DATA_DIR / LOG_DIR
  Database.init()
  default password if empty
  import_astrbot() (idempotent, non-destructive)
  ProviderService / ToolBox / BotAgent
  WhosinService / CommandRegistry
  WhosinScheduler.start()
  yield
  WhosinScheduler.stop()
  Database.close()
```

OneBot 连接后：

```text
OneBotClient.run
  → receive_json
  → message event
  → _handle_message
  → CommandRegistry or BotAgent
  → send_text / send_image
```

## 4. 部署拓扑

```text
本机
├─ NapCat（QQ 协议端，OneBot v11）
│    └─ 反向 WS → ws://127.0.0.1:6201/onebot/ws
├─ Kanade Core（FastAPI + SQLite，127.0.0.1:6201）
│    ├─ 控制台 / 店务页
│    ├─ 命令层
│    ├─ Agent / Provider
│    └─ Whosin 轮询
├─ 远程 OpenAI 兼容模型（不部署本地 LLM）
└─ 会馆站点（Bot API / 价格 / 离店）
```

## 5. 与 AstrBot 的取舍

| 能力 | AstrBot | Kanade Core |
|---|---|---|
| OneBot 接入 | aiocqhttp | 自研轻量 OneBot v11 客户端 |
| 消息管线 | 多阶段可拦截 | 唤醒/白名单/去重 + 命令/Agent 两路 |
| 插件 | Star 动态插件 | 显式 CommandRegistry + 领域模块 |
| Provider | 多类型、多会话 | OpenAI 兼容 chat + fallback |
| 持久化 | SQLite + JSON + 插件自管 | SQLite 统一领域表 |
| 店务 | 插件内 JSON/JSONL | `whosin` 领域层 + SQLite |
| 桌面 | Tauri 壳 | Tkinter 控制台 + Edge app |
| 权限 | 插件自定义 | 统一管理员/店主/群管理员 + 工具审计 |
| 升级风险 | 升级可能覆盖补丁 | 单仓库、无上游覆盖 |

## 6. 扩展点

- 新命令：在 `app/commands.py` 的 `dispatch` 增加显式分支，或抽出 `Command` 注册表；
- 新店务动作：在 `WhosinService` 增加用例，命令层只做解析/权限；
- 新平台：实现 `PlatformAdapter` 接口，复用 `CommandRegistry` 与 `BotAgent`；
- 新 Provider：实现 `chat(messages, tools)`，保持 OpenAI 兼容返回；
- 新存储：`Database` 是唯一持久化边界，领域层不直接写 SQL。

## 7. 已知边界

- 没有完整复刻 AstrBot 的插件兼容层；第三方 Star 插件不能直接加载。
- `/dx玩家` 需要 maidx 证书，默认不迁移、不启用。
- aQuiz 和原始群日志检索未纳入 v1。
- 进店播报依赖站点在店名单接口；接口不可用时只记录日志，不刷屏。
- 图片卡片是独立视觉，不是原插件模板的逐像素复刻。

这些边界是刻意的：先保证**可部署、可审计、可回滚**，再逐步补高级功能。
