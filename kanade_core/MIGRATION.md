# AstrBot → Kanade Core 迁移记录

## 1. 备份

正式改造前已创建完整项目备份：

```text
<backup_dir>\kanadecore_backup
```

- 50 个文件，11,482,964 字节
- 备份数据库 `quick_check = ok`
- 另有一份非敏感 whosin 数据快照：

```text
<backup_dir>\astrbot_selected_snapshot
```

包含：`players.json`、`manual_memory.txt`、`long_term_memory.txt`、`long_term_memory_state.json`、`bookings.json`、`chart_data_*.json`、`mj_sticker_0.gif`。

## 2. 迁移原则

- 只读 AstrBot，不修改原目录；
- 只迁移**持久、非敏感**数据；
- 不复制密钥、密码、Cookie、证书、原始群日志、原始答题日志；
- 迁移幂等：已有数据时跳过，`force` 才覆盖；
- 先备份，再写目标库；
- 迁移后的数据仍可在控制台逐条编辑/删除。

## 3. 实际迁移结果

正式库：`D:\KanadeCore\data\kanade.db`

| 数据 | 结果 |
|---|---|
| 玩家档案 | 679 条 |
| 长期/手工记忆 | 374 条 |
| 包场 | 0 条（源 `bookings.json` 当前为空） |
| 点数 | 0 条（源无 `points.json`） |
| 店务配置 | 已导入非敏感键（站点地址、机器人 QQ、白名单、播报设置等） |
| 谱面缓存 | `data/whosin/chart_data_maimian.json` / `chart_data_chunithm.json` |
| 表情素材 | `data/whosin/stickers/0.gif` |

测试库 `data_test` 曾导入 680 份玩家、423 条记忆；正式库与测试库的差异来自测试库重复/额外记录，正式库以迁移汇总和当前计数为准。

## 4. 明确未迁移

以下内容**没有**进入正式库：

- `bot_api_key`
- `login_password`
- `cookie`
- `maidx_cert_password`
- `maidx.p12`、`maidx_*.crt.pem`、`maidx_*.key.pem`
- `group_log.jsonl`
- `aquiz_results*.jsonl`
- `img_probe.jsonl`
- `pc_audit.jsonl`
- `presence_state.json` 的短期 seen ledger（只迁移功能，不迁移旧状态）

原因：密钥/证书属于高敏感凭据；原始日志包含个人信息和聊天内容；短期状态迁移会误触发进离店播报。

## 5. 如何补录店务凭据

打开控制台 →「店务」：

1. 填 `Bot 明钥`（站点「高级管理 → Bot 管理」分配）；
2. 填机器人 QQ；
3. 如需 `/jg` 或 `/离店`，填站点账号/密码（只存本机 SQLite）；
4. 保存后点「测试查询」；
5. 确认「进离店播报」目标与 OneBot 在线后再开启。

控制台只显示“已配置”，不会回显密钥。

## 6. 数据库变化

新增表：

```sql
bookings(id, kind, machine, start_ms, end_ms, created_by, created_at)
points(qq, points, updated_at)
presence_state(key, value, updated_at)
```

`players` 新增列：

```text
count, active_hours, group_role, site_nick, last_seen, source
```

`Database.init()` 通过 `PRAGMA table_info` 检查后再 `ALTER TABLE`，对旧库幂等。

## 7. 回滚

### 方式 A：用备份数据目录旁路启动（推荐，不覆盖当前数据）

```powershell
$env:KANADE_DATA = '<backup_dir>\kanadecore_backup\data'
D:\KanadeCore\run.ps1
```

控制台仍是 6201，但读取的是备份库；验证旧状态可用后，再决定是否替换。

### 方式 B：原地恢复

1. 停止 Kanade Core（桌面控制台「停止后端」或 `stop.ps1`）；
2. 再备份当前 `data`；
3. 将备份中的 `data\kanade.db` 复制回 `D:\KanadeCore\data\kanade.db`；
4. 删除当前 `kanade.db-wal` / `kanade.db-shm`（仅在进程停止后）；
5. 启动后检查玩家/记忆/包场计数。

> 不要只替换 `kanade.db` 而保留旧 WAL；WAL 可能把旧事务重放到新库，导致状态错乱。

## 8. 重新执行迁移

```powershell
cd D:\KanadeCore
py -B migrate_astrbot.py
```

强制覆盖：

```powershell
py -B migrate_astrbot.py --force
```

`--force` 会覆盖 Provider/玩家/设置等已有记录；执行前请先备份 `data\kanade.db`。
