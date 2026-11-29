# Kanade Core

> 宵崎奏 · 音游窝自制 Bot 核心  
> 本机部署，不部署本地 LLM；保留 NapCat + 远程 OpenAI 兼容模型，重写消息核心、店务领域层与桌面控制台。

![overview](data/ui-overview.png)

## 1. AstrBot 架构研究结论

AstrBot 桌面端是 Tauri 外壳，真正运行的是本机 Python 后端。源码层面可以确认：

- 桌面壳 → `launch_backend.py` → ASGI/FastAPI 后端（默认 6185）
- NapCat 通过 OneBot v11 反向 WebSocket 接入（默认 6199）
- `CoreLifecycle` 初始化数据库、配置 profile、Provider、Platform、Conversation、Plugin、Pipeline、EventBus
- 入站消息先被平台适配器规范化为 `AstrMessageEvent`，再进入固定阶段：
  **唤醒 → 白名单 → 会话状态 → 频率限制 → 内容安全 → 预处理 → 插件/Agent → 结果装饰 → 发送**
- Provider 抽象统一远程模型；Star 插件通过装饰器注册命令、正则、事件、平台适配器和 LLM 工具
- 数据主要是 SQLite + JSON 配置 + `plugin_data`

**本项目没有对 Tauri 壳做二进制反编译。** 本机 AstrBot 的 Python 源码可读，因此采用“源码级架构分析 + 独立重写”，而不是复制二进制或搬运整个运行时。这样做的原因是：AstrBot 的插件权限边界、配置项和升级覆盖风险不适合直接作为长期自研底座。

`ARCHITECTURE.md` 记录了更完整的模块映射、消息管线、数据模型和“复制/不复制”的设计取舍。

## 2. 自研架构

```text
QQ / NapCat
     │  OneBot v11 反向 WebSocket
     ▼
Gateway (app/onebot.py)
     │  事件规范化 / 白名单 / 唤醒 / 去重 / 图片发送
     ▼
CommandRegistry (app/commands.py)
     │  /j /jg /25h /mj /bd /离店 /包场 /bz /memory /players
     ▼
WhosinService (app/whosin/)
     │  Bot API / 包场 / 在店轮询 / 点数 / 本地图片
     ▼
BotAgent (app/agent.py)
     │  人格 + 群上下文 + 记忆 + 玩家档案 + 远程 LLM + 工具循环
     ▼
SQLite (app/db.py)
     │  sessions / messages / memories / players / bookings / points / presence_state
     ▼
Desktop + Dashboard
     │  desktop.py（Tkinter 控制台）+ Edge app 模式 + 本地 Web 控制台
```

### 模块

| 模块 | 职责 |
|---|---|
| `app/main.py` | FastAPI、控制台 API、OneBot WebSocket、生命周期 |
| `app/onebot.py` | OneBot 事件解析、命令/Agent 分流、文本/图片发送 |
| `app/commands.py` | 显式命令注册、权限、冷却、包场/点数/记忆/档案 |
| `app/agent.py` | 上下文组装、人格/记忆/档案注入、LLM tool loop |
| `app/provider.py` | OpenAI 兼容远程 Provider、默认/回退、重试、测试 |
| `app/tools.py` | 工具 Schema、PC shell / OpenCode 桥接、审计 |
| `app/db.py` | SQLite 表、设置、会话、消息、记忆、玩家、包场、点数、状态 |
| `app/migrate.py` | AstrBot 模型/人格/玩家/记忆/whosin 数据导入 |
| `app/whosin/` | 店务领域层：Bot API、包场、在店、点数、渲染、站点会话 |
| `app/scheduler.py` | 进/离店轮询与播报 |
| `desktop.py` | 桌面控制台：启动/停止、打开控制台、备份、导入、日志 |
| `app/web/` | 深色 Nightcord 控制台 |

## 3. 桌面程序

双击：

```text
D:\KanadeCore\desktop.bat
```

或在 PowerShell 中：

```powershell
D:\KanadeCore\install_desktop.ps1
```

会在桌面创建 `Kanade Core.lnk`。

桌面控制台提供：

- 启动/停止后端（只管理由本窗口启动的进程）
- 在 Edge 应用窗口打开控制台，找不到 Edge 时回退默认浏览器
- 一键 SQLite 安全备份到 `data/backups/`（使用 SQLite backup API，不直接复制 WAL）
- 一键导入 AstrBot 数据
- 打开运行日志

控制台页面新增 **「店务」** 页：Bot API 明钥、站点地址、白名单、播报目标、包场、点数、在店快照。

## 4. 快速开始

### 方式 A：复用 AstrBot 的 Python 环境

```powershell
D:\KanadeCore\run.ps1
```

`run.ps1` 会优先使用 `.venv`，否则复用 `%LOCALAPPDATA%\AstrBot\backend\python\python.exe`。

### 方式 B：独立虚拟环境

```powershell
cd D:\KanadeCore
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
run.ps1
```

默认地址：

- 控制台：<http://127.0.0.1:6201>
- OneBot WS：`ws://127.0.0.1:6201/onebot/ws`
- 健康检查：`GET /api/health`

初始账号仍沿用原项目：`admin` / `kanade`。如果这个数据库已经改过密码，请使用你原来的密码；桌面版不会重置。  
如果确实忘记密码，可在本机显式重置：

```powershell
python D:\KanadeCore\scripts\reset_password.py --password "新的至少6位密码"
```

### NapCat 配置

1. 打开 NapCat / OneBot 配置；
2. 新增反向 WebSocket：`ws://127.0.0.1:6201/onebot/ws`；
3. 如果「设置 → OneBot WS Token」填了值，在 NapCat 的 token 填同一个值；
4. 保存后确认控制台右上角 OneBot 状态变为在线。

## 5. Whosin 店务模块

### 已实现命令

| 指令 | 说明 |
|---|---|
| `/j` | 查询在店人员；文本 + 本机 Pillow 卡片（失败自动降级文字） |
| `/25h` | 固定回复 `25時、ナイトコードで。` |
| `/jg` | 抓取站点 `/chargecalc` 并提取价格文本 |
| `/mj` | 发送本地缓存的收藏表情 |
| `/mjlist` | 列出本地表情 |
| `/bd 验证码` | 站点 Bot API `bindQq` |
| `@我 离店` / `/离店` | 站点 `/api/forceleave` + 读取最近扣费 |
| `包场 舞萌 10日14时~16时` | 包场/包机登记，支持今天/明天/后天、跨零点 |
| `取消包场 [机台]` | 取消未来包场；不带关键词取消全部 |
| `/bz QQ 点数` | 本地点数账户增减 |
| `/memory` | 查看长期记忆（`now` 暂未启用自动汇总） |
| `/players [关键词]` | 查看玩家档案 |
| `/status` | 本地统计与连接状态 |
| `/help` | 指令菜单 |

`/j` 命中包场时段时只返回包场提示；进/离店播报首次只建立基线，避免启动时误报。

### 未纳入 v1 的高级功能

- `/dx玩家`：maidx mTLS 证书查询（需要重新配置证书，且属于高敏感功能）
- aQuiz 夜间答题：状态机、题目索引和结果文件；默认不迁移原始答题日志
- 图片清理：不自动删除 QQ 原始图片目录；只保留本地卡片清理
- 原始群日志检索：默认不迁移、不注入；避免隐私和上下文污染

## 6. AstrBot 数据迁移

启动时自动检查并导入（空数据时）：

- 模型源：`~/.astrbot/data/cmd_config.json`
- 人格：`~/.astrbot/data/data_v4.db` 的 `personas` 表
- 玩家档案：`players.json`（保留 count、active_hours、group_role、site_nick 等扩展字段）
- 记忆：`long_term_memory.txt` / `manual_memory.txt`
- 店务配置：只导入非敏感键（target_urls、白名单、播报设置等）
- 包场：`bookings.json`
- 素材：谱面缓存、`mj_sticker_0.gif`

**不会自动迁移**：Bot 明钥、站点密码、Cookie、maidx 证书/密码、原始群日志、原始答题日志。这些需要在「店务」页重新录入，或由你明确决定后再单独处理。

正式迁移详情、备份路径和回滚方法见 `MIGRATION.md`。

## 7. 权限与安全

- 控制台只绑定 `127.0.0.1`
- 密码 PBKDF2；登录 token 存 SQLite，Cookie HttpOnly
- 群/私聊白名单可配；空列表表示不限制（建议立即配置）
- `pc_shell` / `opencode_task` 默认关闭；开启后按「操作员私聊 / 全员群 / 仅操作员群」授权
- 所有 PC/OpenCode/remember 调用写 `audit` 表
- 远程模型 key、Bot 明钥、站点密码、Cookie 存本机 SQLite；控制台只显示“已配置”，不回显
- 建议不要把控制台密码、OneBot token、模型 key 发到群里
- 备份文件含数据库，应按隐私数据保管；不要提交到 Git 或公开网盘

## 8. API 摘要

| Method | Path | 说明 |
|---|---|---|
| POST | `/api/login` / `/api/logout` | 控制台登录/退出 |
| GET | `/api/health` | 桌面启动健康检查 |
| GET | `/api/overview` | 状态、统计、最近消息 |
| GET/POST/PUT/DELETE | `/api/providers...` | 模型源管理、测试、默认 |
| GET/POST/DELETE | `/api/memories...` | 记忆管理 |
| GET/PUT | `/api/players...` | 玩家档案 |
| GET/PUT | `/api/tools` | 工具权限与审计 |
| GET/PUT | `/api/settings` | Bot/人格设置；whosin 密钥已脱敏 |
| GET | `/api/whosin` | 店务状态、配置（脱敏）、包场、点数、快照 |
| PUT | `/api/whosin/config` | 保存店务配置 |
| POST | `/api/whosin/test` | 测试在店查询 |
| POST/DELETE | `/api/whosin/bookings...` | 包场登记/删除 |
| POST/DELETE | `/api/whosin/points...` | 点数增减/删除 |
| POST | `/api/whosin/presence/tick` | 手动触发进离店检查 |
| POST | `/api/import/astrbot` | 导入 AstrBot 数据 |
| WS | `/onebot/ws` | OneBot v11 反向 WS |

## 9. 测试

```powershell
cd D:\KanadeCore
python -B -m unittest discover -s tests -v
```

当前覆盖：包场解析、扩展玩家档案、点数、管理员权限、Bot API 数据解析、配置脱敏、图片渲染。

数据库完整性检查：

```powershell
python D:\KanadeCore\scripts\verify_db.py
```

完整验证记录见 `VERIFICATION.md`。

## 10. 后续路线

1. `/dx玩家` 的独立证书 provider（默认关闭，显式授权）
2. aQuiz 可选模块与结果脱敏
3. 记忆自动蒸馏与 retention
4. 插件 manifest / 热重载 / 权限声明
5. PyInstaller 打包与签名安装器
6. 指标、审计检索、失败重试面板

## 11. 说明

AstrBot 是开源项目；本项目架构分析来自本机 Python 源码与运行日志，没有对 Tauri 壳做二进制反编译。自研部分使用独立实现；如需直接复用 AstrBot 代码，请遵守其仓库许可证。
