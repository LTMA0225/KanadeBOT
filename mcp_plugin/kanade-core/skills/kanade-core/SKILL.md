---
name: kanade-core
description: Manage Kanade Core (宵崎奏 Bot) via its bundled MCP Server and interactive MCP App console — runtime telemetry, service start/stop, Whosin venue bookings/points, 679 player profiles, 374 long-term memories, OpenAI-compatible providers, low-VRAM Japanese TTS (:9880), 18 official Project SEKAI Live2D motions, and live logs.
---

# Kanade Core MCP Skill

Use the `kanade-core` MCP server (`kanade-core_kanade-core`) whenever the user wants to inspect, manage, or interact with their local Kanade Bot stack (`D:\KanadeCore`, AstrBot, NapCat, Kanade low-VRAM TTS, and Kanade Live2D motions).

## Quick Tool Guide

- **Interactive Console UI (recommended for overview, browsing, or visual editing)**:
  - Call `open_kanade_console(tab=...)` where `tab` is one of `overview`, `whosin`, `players`, `memories`, `providers`, `voice_live2d`, `sessions`, `logs`, `settings`.
  - This renders the MV《还在收敛的解》blueprint-themed interactive console in Antigravity (inline, side pane, or full-page sidebar).
- **Direct CLI / Agent Operations**:
  - `kanade_overview`: Inspect health & metrics across KanadeCore (`6201`), AstrBot (`6185`), NapCat (`6099`), Kanade TTS (`9880` + VRAM), and Live2D (`18 GIFs`).
  - `kanade_service_control(service, action)`: Start/stop/check `kanade_core` (`6201`) or wake `tts` (`9880` via `KanadeLocalTTSWatchdog`).
  - `kanade_players` / `kanade_memories` / `kanade_whosin` / `kanade_providers`: Search, inspect, and update SQLite records safely (all secrets stay masked).
  - `kanade_live2d` / `kanade_tts_speak` / `kanade_logs`: Inspect official Live2D motions, synthesize Japanese voice clips, and tail `kanade` / `astrbot` / `tts` logs.
