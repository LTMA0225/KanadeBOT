# Kanade Core MCP Plugin

宵崎奏 Bot（[`kanade_core`](../../kanade_core)）完整 MCP 服务与交互式 MCP App 控制台插件模板。

## 包含能力
- **MCP App 交互式控制台**：支持在 Antigravity 对话内联、侧边栏 `+` 菜单与左侧全局导航栏打开，采用《还在收敛的解》碳黑蓝图 × 朱砂橙 `#EB5B25` × 示波青 `#2EC4B6` + 暖米纸白双配色设计。
- **9 大业务模块**：运行总览（含 `:6201` / `:6185` / `:6099` / `:9880` / Live2D 实时遥测）、店务包场与点数、玩家档案编辑、长期记忆管理、模型源开关与测速、常驻日语语音测试与 18 组官方宵崎奏 Live2D 动图实时画廊、会话与审计、运行日志、人格与基础设置。
- **零密钥泄露**：所有模型 API Key、Bot 明钥、OneBot Token 均自动脱敏。

## 本地安装说明
1. 先构建单文件 MCP App 前端产物：
```powershell
cd kanade_core\mcp_app
npm install
node build.mjs
```
2. 将本目录复制到你的 Antigravity 插件目录（例如 `~/.gemini/config/plugins/kanade-core/`）。
3. 编辑 `mcp_config.json`，将 `command` 改为安装了 `kanade_core/requirements.txt` 与 `mcp` 依赖的 Python 可执行文件路径，并将 `args`、`KANADE_DATA`、`KANADE_MCP_APP_HTML` 调整为本机实际部署路径。
