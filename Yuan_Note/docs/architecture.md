# Yuan_Note 架构与接口边界

## 系统数据流

```text
用户唤醒 / 手动启动 Skill
            |
            v
Q1 / T1 Pro：Yuan_Note Skill
  ├─ capture_utterance / wait("asr") 获取转写文本
  ├─ 识别“记录、会议、查看清单、退出”等命令
  ├─ JSON over HTTP（可选 Bearer Token）
  └─ 断网时追加本地 outbox
            |
            v
Yuan_Note 后端
  ├─ 本地中文时间解析或可选 OpenAI 兼容 LLM
  ├─ SQLite：notes / meetings
  ├─ /api/due 到期筛选
  ├─ 会议摘要、决定事项、行动项
  └─ 静态手机页面
            |
            ├── 手机 Web：清单、完成反馈、会议汇总
            └── 机器人提醒守护：轮询到期 -> 可选导航桥接 -> TTS -> 标记已提醒
```

## 机器人 Skill

同一个 `Yuan_Note` Skill 源码构建 Q1 与 T1 Pro 两个机型包，运行时通过 `robot.get_t1_robot_form()` 区分机型：

- Q1 记录确认：`robot.motion.preset("挥手")`，旧接口回退动作 ID `3004`。
- T1 Pro 记录确认：`robot.motion.preset("右手挥手")`，旧接口回退动作 ID `1`。
- TTS 优先调用 `robot.play_tts(text)` 并轮询 `get_audio_play_state()`；若只有新版 `play_tts_sync(text)` 则使用后者。
- 语音采集优先调用 `robot.capture_utterance(...)`，兼容无参数、单超时参数以及字符串/字典/对象返回；没有该接口时尝试 `robot.wait("asr", timeout)`。

### 模式

| `DEF_MODE` / `YUAN_NOTE_MODE` | 行为 |
| --- | --- |
| `menu` / `companion` / `home` | 默认守护会话：轮询到期事项并接收口语命令，最长 8 小时 |
| `note` | 询问并记录一次事项 |
| `meeting` | 直接进入会议记录，遇到“结束会议”后提交 |
| `reminder` | 只轮询到期事项并 TTS 播报 |
| `overview` | 播报待办概况 |

### 断网队列

记录请求使用 `client_id` 做幂等去重。后端不可达时，Skill 把待发送请求追加到 `/tmp/yuan_note_outbox.jsonl`：

```json
{
  "method": "POST",
  "path": "/api/notes",
  "payload": {"text": "...", "client_id": "..."},
  "queued_at": "..."
}
```

文件权限尝试设为 `0600`。下次启动时按顺序补发；网络错误或 5xx 保留，永久性 4xx 丢弃并记录元数据日志。队列保存的是识别文本，不保存原始音频。

### 可选靠近桥接

普通 Skill 没有公开的导航 API，因此默认在当前位置播报。若另行部署了 ROS 2 导航/建图/避障桥接服务，可配置 `DEF_APPROACH_URL`：

```http
POST <APPROACH_URL>
Content-Type: application/json

{
  "event": "yuan_note.reminder.approach",
  "note_id": 12,
  "task": "去健身",
  "due_at": "...",
  "due_display": "今天 15:00",
  "target": "主人",
  "speaker": "主人"
}
```

`target` 来自 Skill 顶部的 `DEF_APPROACH_TARGET`，由导航桥接服务映射为具体停靠点或人员标识。桥接服务只有在确认已安全到达目标位置后返回 `{"arrived": true}`，Skill 才使用“我来提醒你”的措辞。超时、失败或返回其他内容时均回退为原地播报，且不会阻断提醒。

## 后端 API

除 `/api/health` 外，启用 `YUAN_NOTE_API_TOKEN` 后所有 `/api/*` 均需请求头：

```http
X-Yuan-Note-Token: <token>
```

或：

```http
Authorization: Bearer <token>
```

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/` | 手机端清单与会议汇总页 |
| GET | `/api/health` | 健康检查、时区、LLM 与令牌开关状态 |
| GET | `/api/overview` | 待办、逾期、24 小时内到期、完成、会议统计 |
| GET | `/api/notes?status=...` | `all` / `pending` / `completed` / `due` |
| POST | `/api/notes` | 解析并创建事项；支持 `client_id` 幂等 |
| GET | `/api/notes/{id}` | 获取单条事项 |
| POST | `/api/notes/{id}/complete` | 完成或恢复待办：`{"completed": true|false}` |
| POST | `/api/notes/{id}/reminded` | 记录已提醒时间 |
| GET | `/api/due?at=<ISO>` | 获取 `at` 前到期且未提醒的待办；省略 `at` 使用服务器时间 |
| GET | `/api/meetings` | 会议文档列表 |
| POST | `/api/meetings` | 提交发言并生成会议文档；支持 `client_id` 幂等 |

错误统一返回：

```json
{"error":{"code":"unparseable_note","message":"请说明需要提醒的具体事项"}}
```

## 数据模型

### notes

- `id`、`client_id`（可空、唯一）
- `task`：解析后的待办
- `original_text`：用户原话/语音转写
- `due_at`：UTC ISO 8601，可空
- `due_display`：按后端时区生成的显示文本
- `priority`：`normal` / `high`
- `tags_json`：标签数组
- `source`、`speaker`
- `status`：`pending` / `completed`
- `reminded_at`、`created_at`、`completed_at`

### meetings

- `id`、`client_id`
- `title`、`summary`
- `decisions_json`
- `action_items_json`：`task`、`owner`、`due_at`、`due_display`
- `participants_json`
- `transcript_json`：原始发言数组 `{speaker, text}`
- `source`、`created_at`

## 中文时间与本地会议规则

- 明确日期、星期、今天/明天/后天、今晚/明早/明晚。
- 中文数字与阿拉伯数字钟点、`15:30`、半/一刻/三刻、上午/下午/中午/晚上。
- 未说明上午或下午且钟点为 1–7 点时，按下午理解；未说明日期且当天时间已过时，顺延到次日。
- “等会/稍后/一会儿”默认 30 分钟后；“马上”默认 10 分钟后。
- 没有明确时间线索时只加入清单，`due_at = null`。
- 会议摘要未启用 LLM 时采用“内容摘录 + 规则提取决定/行动项”，不冒充生成式总结。

## 当前边界与后续集成

已具备：

- 语音转写文本采集、中文解析、SQLite、手机 Web、会议文本汇总、到期 TTS、离线队列。
- 可选 LLM 与原音频无关的文本发送。

需要额外系统能力：

- **移动靠近人：** 需要 ROS 2 导航、地图/停靠点、人体目标选择、避障、急停和到达确认。
- **逐人会议转写：** 需要 diarization/声纹模型或独立麦克风；当前只接受上游 `speaker` 或“姓名：内容”的显式标签。
- **原始录音归档：** 需要底层音频接入、加密、授权、保留周期和删除流程。
- **原生手机 App/推送：** 当前用同一局域网 Web 页面，不依赖第三方消息平台。
- **长期后台监听：** 受 Skill 会话生命周期约束；默认每次最长 8 小时，平台是否允许常驻需按目标固件验证。
