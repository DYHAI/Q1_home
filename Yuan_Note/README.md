# Yuan_Note

面向家庭办公、孩子写作业和小型会议的语音备忘录 Skill，包含：

- 一套 Yuan_Note 后端：中文口语时间解析、可选大模型解析、SQLite 持久化、会议汇总。
- 一个无需安装依赖的手机端 Web 页面：待办清单、到期状态、完成反馈和会议文档。
- 一个机器人端 Skill：`Yuan_Note`，同时支持 Q1 和 T1 Pro，并分别构建对应机型包。
- 便携的离线待同步队列：后端暂时不可用时，先把语音转写文本保存在机器人本地。
- 可选外部导航桥接点：接入 ROS 2 导航服务后，可在到期时先请求靠近再播报。

开发者依据资料包已完整保存在 [资料包.md](资料包.md)（2026-12-11 更新版）。

## 首版已实现

- 从“小元小元，提醒我下午三点钟去健身”“提醒我等会在京东上进行买菜”等口语中提取事项和时间。
- 支持今天/明天/后天、上午/下午/晚上、中文数字钟点、`15:30`、星期、日期、半小时后、一个半小时后、等会/稍后等表达。
- 没有时间的叮嘱会作为普通注意事项进入清单，不会虚构提醒时间。
- 到期事项由机器人 TTS 播报，并回写“已提醒”，避免同一事项反复播报。
- 会议模式逐段保存发言，生成摘要、决定事项、行动项和参与者；未配置大模型时使用可解释的本地规则。
- 手机端可查看、筛选、完成、恢复待办，查看会议纪要和原始发言。
- 支持 OpenAI 兼容的 Chat Completions 接口；模型不可用时自动回退到本地规则。
- 可选 `YUAN_NOTE_API_TOKEN` 局域网访问令牌，以及离线文本队列 `/tmp/yuan_note_outbox.jsonl`（权限 `0600`）。

## 必须明确的边界

1. **保存的是语音识别文本，不是原始录音。** 普通 Skill 的 `capture_utterance` 通常返回转写文本，资料包没有保证提供原始音频流。因此这里的“语音备份”是文本级备份。若必须长期保存 WAV，需要另接 ROS 2 底层音频服务，并实现加密、授权和保留周期。
2. **普通 Skill 没有公开的“自主走到某人身边”接口。** 默认在机器人当前位置语音提醒。代码预留了 `DEF_APPROACH_URL` / `YUAN_NOTE_APPROACH_URL`，只有另行部署导航、建图和避障桥接服务并在返回 JSON 中给出 `{"arrived": true}` 时，才会按“已靠近”措辞播报。
3. **单麦克风不能可靠区分每位会议发言人。** 如果上游 ASR 不提供 `speaker`，可在发言前说“小王：……”或依赖上游说话人分离；否则会记为“未标注”。真正的逐人声纹识别需要额外 diarization 模型或每人独立麦克风。
4. **手机端是局域网 Web 页面，不是原生 App 推送。** 它不依赖公网，不默认把数据上传云端。不要把 8765 端口直接映射到公网。
5. **普通 Skill 是会话型进程。** 默认守护会话最长 8 小时；超过时长或设备终止 Skill 后，需要在平台重新启动。资料包没有提供可依赖的全天候后台热词监听机制。
6. **会议录音与家庭记录必须先取得参与者同意。** 请只在知情同意的场景使用，并设置合理的数据保留期限。

## 目录结构

```text
Yuan_Note/
├── 资料包.md                       # 2026-12-11 开发者资料包，作为开发依据
├── README.md
├── docs/
│   ├── architecture.md             # 数据流、API、能力与扩展点
│   └── deployment.md               # 电脑后端、手机和机器人部署步骤
├── backend/
│   ├── parser.py                   # 中文时间/事项解析与会议规则摘要
│   ├── llm.py                      # 可选 OpenAI 兼容大模型客户端
│   ├── store.py                    # SQLite 持久化
│   ├── server.py                   # HTTP API 与静态页面服务
│   └── static/index.html           # 手机端清单和会议汇总页
├── skills/
│   └── Yuan_Note/                  # 唯一的 Skill 源码，同时构建 Q1 / T1 Pro 包
├── tools/pack.py                   # 可复现 RPK 打包脚本
├── tests/                          # 解析、后端、Skill 流程和打包测试
└── release/                        # 打包产物与 SHA256 校验
```

## 快速启动

在仓库根目录执行：

```bash
python3 -m Yuan_Note.backend.server \
  --host 0.0.0.0 --port 8765 --db Yuan_Note/data/yuan_note.db
```

本机打开 `http://127.0.0.1:8765/`。手机和电脑连接同一个 Wi-Fi 后，打开：

```text
http://<电脑局域网IP>:8765/
```

首次运行若系统询问是否允许 Python 接受传入连接，请只对可信的家庭/办公局域网放行。后端仅使用 Python 标准库，无需 `pip install`。

### 可选：开启访问令牌

因为清单和会议原文属于敏感数据，建议在共享 Wi-Fi 下启用：

```bash
export YUAN_NOTE_API_TOKEN='换成一串足够长的随机值'
python3 -m Yuan_Note.backend.server --host 0.0.0.0 --port 8765
```

手机页面会要求输入同一个令牌，并只保存在当前浏览器会话中。机器人端在 `src/main.py` 顶部填写 `DEF_API_TOKEN`，或由支持环境变量的运行环境提供 `YUAN_NOTE_API_TOKEN`。

## 调用示例

添加一条语音转写：

```bash
curl -s -X POST http://127.0.0.1:8765/api/notes \
  -H 'Content-Type: application/json' \
  -d '{"text":"小元小元，提醒我下午三点钟去健身","speaker":"主人","source":"robot"}'
```

查看清单和到期事项：

```bash
curl -s 'http://127.0.0.1:8765/api/notes?status=pending'
curl -s 'http://127.0.0.1:8765/api/due'
```

完成事项（把 `<id>` 替换为返回的编号）：

```bash
curl -s -X POST http://127.0.0.1:8765/api/notes/<id>/complete \
  -H 'Content-Type: application/json' \
  -d '{"completed":true}'
```

提交会议发言：

```bash
curl -s -X POST http://127.0.0.1:8765/api/meetings \
  -H 'Content-Type: application/json' \
  -d '{
    "title":"周一产品会",
    "lines":[
      {"speaker":"小王","text":"决定周五前完成原型"},
      {"speaker":"小李","text":"我负责联系供应商"}
    ]
  }'
```

## 配置大模型

默认完全使用本地规则。启用 OpenAI 兼容的 Chat Completions 服务时：

```bash
export YUAN_NOTE_LLM_BASE_URL='https://your-endpoint/v1'
export YUAN_NOTE_LLM_API_KEY='your-key'
export YUAN_NOTE_LLM_MODEL='your-model'
export YUAN_NOTE_LLM_TIMEOUT='15'
```

`YUAN_NOTE_LLM_BASE_URL` 若已经以 `/chat/completions` 结尾会直接使用，否则会追加 `/chat/completions`。只有配置后，文本才会发送到该服务；原始音频始终不在后端请求中。语音口令若解析失败或服务超时，后端自动回退到本地规则，不会阻断记录。

## 打包与连接机器人

生成 Q1 与 T1 Pro 两个机型构建包（包名均为 `Yuan_Note`）：

```bash
python3 -m Yuan_Note.tools.pack
```

产物：

- `Yuan_Note/release/Yuan_Note_Q1.rpk`
- `Yuan_Note/release/Yuan_Note_T1_Pro.rpk`
- `Yuan_Note/release/SHA256SUMS.txt`

真机连接前编辑：

- `Yuan_Note/skills/Yuan_Note/src/main.py`

至少把 `DEF_BACKEND_URL` 从占位地址 `http://192.168.1.100:8765` 改成电脑真实局域网地址，然后重新运行打包命令。如果使用令牌，同时填写 `DEF_API_TOKEN`。详细导入和验收步骤见 [部署流程](docs/deployment.md)。

## 机器人端的默认交互

导入并手动启动后，Skill 进入守护会话：

- 说“小元小元，提醒我下午三点钟去健身”或“记一下，要买牛奶和鸡蛋”可记录事项。
- 说“开始会议，项目复盘”进入会议模式；逐段发言，最后说“结束会议”。
- 说“查看清单”可播报待办概况。
- 说“退出”结束本次运行。
- 事项到期时，机器人自动播报提醒并做确认动作：Q1 为“挥手”，T1 Pro 为“右手挥手”。

`src/main.py` 顶部的 `DEF_MODE` 还可改为 `reminder`（只做到期提醒）、`note`（单次记录）、`meeting`（直接开会）或 `overview`（播报清单）。

## 数据与隐私

- SQLite 数据库默认位于 `Yuan_Note/data/yuan_note.db`，保存待办、原话转写、提醒状态以及会议发言与摘要。
- 服务端日志只记录请求路径和状态码，不打印笔记正文或会议内容。
- 离线队列位于机器人本地 `/tmp/yuan_note_outbox.jsonl`，可能含提醒原文，权限默认设为仅当前用户可读写；调试后应及时清理。
- 当前没有删除事项的界面/API、数据自动过期和多用户权限隔离，部署到共享环境前应增加这些控制。

## 测试

```bash
python3 -m unittest discover -s Yuan_Note/tests -v
```

测试覆盖：中文时间解析、示例提醒、SQLite/HTTP API、令牌保护、大模型回退、会议规则汇总、Q1/T1 Pro Skill 流程、断网队列、可选靠近桥接和 RPK 结构/可复现构建。
