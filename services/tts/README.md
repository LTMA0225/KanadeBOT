# Kanade Low-VRAM Resident Japanese TTS Service

低显存常驻日语语音合成守护服务（默认监听 `127.0.0.1:9880`），基于 GPT-SoVITS v2 优化，面向 4 GB 显存显卡（如 RTX 3050 Laptop）长期常驻。

## 核心特性

- 禁用 `CUDAGraph` 避免首次推理长时间卡顿与显存重复占用。
- 启动时缓存参考音频特征后，将 `cnhuhbert_model`、`sv_model`、`bert_model` 卸载到 CPU，常驻显存降至 **~400–550 MB**，单句日语合成耗时 **~1.5–3s**。
- 提供 OpenAI 兼容接口 `POST /v1/audio/speech`、`POST /tts` 与 `GET /health`。
- 内置双语剥离器：当收到 `日文原文\n中文翻译` 文本时，只合成日语部分。
- 附带 PowerShell 看门狗 `kanade-tts-watchdog.ps1`，可注册 Windows 计划任务实现开机自启与每 5 分钟健康巡检。

## 部署说明

本仓库不包含模型权重、虚拟环境与参考音频，请自行准备以下目录结构（默认根目录为 `D:\AstrBot_TTS`，可按需修改脚本内路径）：

```text
D:\AstrBot_TTS\
  ├── GPT-SoVITS-main\        # GPT-SoVITS 源码与预训练模型
  ├── venv\                   # Python 虚拟环境（PyTorch + FastAPI + uvicorn + soundfile）
  ├── ref_kzj\                # 角色参考音频与配置（ref.wav + kzj_voice.json）
  ├── nltk_data\              # NLTK 离线数据包
  ├── tts_server.py
  ├── kanade-tts-watchdog.ps1
  ├── 启动小奏语音服务.bat
  └── 停止小奏语音服务.bat
```

配合 [`plugins/astrbot_plugin_kanade_jp_tts`](../../plugins/astrbot_plugin_kanade_jp_tts) 插件即可在 QQ 群聊中实现「先发日语语音，再发纯净日文+中文两行字幕」。
