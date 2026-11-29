# 验证记录

日期：2026-11-13

## 已通过

| 项目 | 结果 |
|---|---|
| 项目备份 | `<backup_dir>\kanadecore_backup` |
| 备份 SQLite | `PRAGMA quick_check = ok`，9 张原始表 |
| 正式库 SQLite | `PRAGMA quick_check = ok`，12 张表（含 bookings / points / presence_state） |
| 正式库迁移 | 679 份玩家档案、374 条记忆、0 包场、0 点数（源文件为空） |
| 单元测试 | 6/6 通过（包场解析、玩家扩展字段、点数、权限、Bot API 解析、图片渲染） |
| Python 编译 | 全部新增/修改模块 `py_compile` 通过 |
| JS 语法 | `node --check app/web/assets/app.js` 通过 |
| HTTP 健康检查 | `GET /api/health` 返回 200 |
| 控制台登录 | 测试库 `admin/kanade` 登录返回 200 |
| 设置脱敏 | `/api/settings` 不返回 `whosin.bot_api_key`，只返回 `bot_api_key_set` |
| 店务配置 | `PUT /api/whosin/config` 保存后密钥仍不回显 |
| 店务查询失败路径 | 无有效站点时返回 400 和友好提示，不泄露内部异常 |
| 包场 API | UTF-8 请求可写入并返回机台/时间 |
| 点数 API | 增减与余额返回正确 |
| 图片渲染 | 900×1200 PNG 生成成功，中文正常 |
| 桌面窗口 | Tkinter 控制台可实例化，Edge 路径可识别 |
| 桌面启动/停止 | 通过桌面控制台启动 6201，健康检查通过，停止后端口释放 |
| SQLite 备份 | `data/backups/kanade_20261113_113105.zip` 包含 `data/kanade.db` 与日志，zip 校验通过 |

## 未做端到端验证

- 当前测试环境没有连接 NapCat，因此没有真实 QQ 群消息往返。
- 没有站点 Bot 明钥/账号，`/j` 的真实站点数据、`/jg` 价格页、`/离店` 结算没有对生产站点执行。
- 没有浏览器可视化检查控制台布局；已做 JS 语法、HTML/JS 可访问性和 API 测试。
- `/dx玩家`、aQuiz 和原始群日志检索未纳入 v1，未做迁移验证。

## 复现命令

```powershell
cd D:\KanadeCore
python -B -m unittest discover -s tests -v
python scripts/verify_db.py
```

桌面启动：

```text
D:\KanadeCore\desktop.bat
```
