# Yuan_Note 架构与接口（v0.2.0 本地直连）

## 总体数据流

```text
用户语音
   │
   ▼
机器人平台 ASR
robot.capture_utterance(...) / wait("asr_heard") + get_asr_result()
   │ 转写文本
   ▼
Yuan_Note Skill（Q1 / T1 Pro）
  ├─ 中文时间与待办解析
  ├─ 会议规则汇总
  ├─ 可选 LLM 客户端 ───────────────► 大模型 API
  ├─ SQLite：~/.yuan_note/yuan_note.db
  ├─ TTS / 确认动作 / 可选靠近桥接
  └─ 内嵌 HTTP 服务 0.0.0.0:8787
              ▲
              │ 局域网 HTTP + 配对码
              │
        iPadOS / iOS App
          ├─ WKWebView 显示机器人页面
          ├─ 机器人 IP / 配对码
          ├─ LLM Base URL / 模型 / API Key
          └─ Keychain 保存配对码与 API Key
```

不再需要电脑后端。`backend/` 目录保留用于开发、测试和旧版 Web 预览。

## RPK 内部结构

```text
cfg/pkg.yaml
readme.md
resource/index.html
skill.md
src/main.py
src/yuan_note_core/
  __init__.py
  llm.py
  parser.py
  server.py
  settings.py
  store.py
```

`main.py` 将 `src/` 加入 `sys.path` 后导入 `yuan_note_core`。运行时依次：

1. 确定 Q1 / T1 Pro 机型。
2. 初始化 `~/.yuan_note`（或 `/tmp/yuan_note`）数据目录。
3. 打开 SQLite、读取已保存的大模型配置。
4. 启动本地 HTTP 服务线程。
5. 进入 ASR、提醒与 TTS 主循环。

## 配对与配置流程

1. 机器人生成/读取 `DEF_LOCAL_API_TOKEN` 配对码（默认 `246810`）。
2. iPad 设置页请求 `GET /api/settings`，请求头为：

```http
X-Yuan-Note-Token: <pairing-code>
```

3. 配对成功后，iPad 提交：

```http
POST /api/settings/llm
Content-Type: application/json
X-Yuan-Note-Token: <pairing-code>

{
  "base_url": "https://example.com/v1",
  "model": "model-id",
  "api_key": "sk-...",
  "clear_api_key": false
}
```

4. 机器人把配置写入 `settings.json`，文件权限为 `0600`，不记录 Key 日志。
5. 机器人立即用新配置构建 `LLMClient`。
6. iPad 调用 `POST /api/settings/llm/test`，机器人向大模型发送最小连通性请求。
7. 如果 Key 留空，机器人保留现有 Key；关闭大模型时保留 Key 但不再调用模型。

## 配置 API

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/api/health` | 健康检查，公开接口，不返回 Key |
| GET | `/api/settings` | 读取机器人名称、版本和脱敏 LLM 配置 |
| POST | `/api/settings/llm` | 保存 Base URL、模型名、API Key |
| POST | `/api/settings/llm/test` | 验证当前 LLM 连通性 |

所有 `/api/settings*` 都需要配对码。

## 业务 API

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/` | 机器人本地手机端页面 |
| GET | `/api/overview` | 待办、逾期、完成、会议统计 |
| GET | `/api/notes?status=...` | `all` / `pending` / `completed` / `due` |
| POST | `/api/notes` | 解析并创建笔记 |
| POST | `/api/notes/{id}/complete` | 完成或恢复待办 |
| POST | `/api/notes/{id}/reminded` | 标记已提醒 |
| GET | `/api/due` | 查询到期未提醒事项 |
| GET | `/api/meetings` | 读取会议文档 |
| POST | `/api/meetings` | 生成并保存会议文档 |

除 `/api/health` 和 `/` 外，配对码启用时都需要 `X-Yuan-Note-Token` 或 Bearer Token。

## 数据存储

### `yuan_note.db`

- `notes`：任务、原始文本、到期时间、提醒/完成状态、标签、发言人。
- `meetings`：标题、摘要、决定、行动项、参与者、原始发言。

### `settings.json`（`0600`）

```json
{
  "llm": {
    "base_url": "https://example.com/v1",
    "model": "model-id",
    "api_key": "stored-secret",
    "updated_at": "2026-12-15T03:30:00+00:00"
  }
}
```

API 响应只返回 `has_api_key: true/false`，不返回 Key 本身。

## 平台 ASR 与提醒

- 语音采集保持字面量 `robot.capture_utterance(timeout)` 和 `robot.capture_utterance()`，PrimeConsole 可识别 `audio.capture / prime.audio.capture`。
- 没有该接口时回退 `robot.wait("asr_heard", timeout)`，再调用 `robot.get_asr_result()` 获取最终转写文本。
- 主循环默认每 20 秒读取本地 SQLite 到期事项，与 iPad 是否前台无关。
- 提醒成功后标记 `reminded_at`，避免重复播报。
- 可选 `DEF_APPROACH_URL` 导航桥接，未配置则原地播报。

## 安全边界

- 当前 IPC 是可信局域网 HTTP，不是 TLS；配对码防止无授权调用，但不能防止同网段抓包。
- API Key 必须到机器人端，机器人才能在 iPad 锁屏时独立调用大模型。
- iPad 使用 Keychain；机器人使用 `0600` 文件；日志不输出 Key。
- 不能保证所有固件都允许普通 Skill 监听 `8787`；部署前必须真机验证。若平台禁用监听端口，需要改用 ROS 2 常驻服务或平台云端方案。
