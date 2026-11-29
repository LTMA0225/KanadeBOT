# Kanade Live2D Deterministic GIF Renderer

宵崎奏 Live2D 动作离线确定性动图渲染管线：使用 Playwright + PixiJS + Cubism 4 逐帧固定时间步进渲染 18 组动作，再由 FFmpeg 两阶段调色板编码为 QQ 群聊友好的高清低体积 GIF（340×340 @ 14fps，约 600–950 KB/张）。

## 包含文件

- `render_gifs.js`：离线批量渲染与预览拼接脚本（支持 `--only`、`--zoom`、`--top`、`--bg`、`--skip-existing`）。
- `public/render_kanade.html`：确定性帧步进渲染页面（PixiJS + `pixi-live2d-display`）。
- `motions_catalog.json`：18 组动作定义、情绪标签、中日文触发词与表情映射。
- `package.json` / `重新生成小奏动作库.bat`：依赖声明与一键重绘脚本。

## 部署与渲染说明

出于版权与仓库体积考虑，本仓库**不包含** Live2D 模型本体（`.moc3` / 贴图 / `.motion3.json`）、Live2D Cubism Core SDK（`live2dcubismcore.min.js`）以及渲染产物 GIF。

在本地准备好资源后即可渲染：

1. 将角色 Live2D 模型与动作文件放入 `public/` 对应目录，并放置 `pixi.min.js`、`live2dcubismcore.min.js`、`cubism4.min.js` 与背景图 `bg25.webp`。
2. 确保系统已安装 Node.js 与 `ffmpeg`。
3. 运行：

```bash
npm install
npx playwright install chromium
node render_gifs.js
```

渲染完成后会在 `assets/motions/` 生成 18 个动作 GIF，配合 [`plugins/astrbot_plugin_kanade_live2d`](../../plugins/astrbot_plugin_kanade_live2d) 即可在群聊中触发智能配图与 `/动作`、`/挥手`、`/害羞` 等快捷指令。
