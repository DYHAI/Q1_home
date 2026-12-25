# Yuan_Note（机器人本地直连版）

同一个 Skill 同时支持 Q1 与 T1 Pro。`tools/pack.py` 生成 `Yuan_Note_Q1.rpk` 和 `Yuan_Note_T1_Pro.rpk`，包名统一为 `Yuan_Note`，运行时会自动识别机型。

## 启动前

在 `src/main.py` 顶部检查：

- `DEF_LOCAL_HOST`：默认 `0.0.0.0`
- `DEF_LOCAL_PORT`：默认 `8787`
- `DEF_LOCAL_API_TOKEN`：机器人配对码，默认 `246810`，正式部署请修改
- `DEF_MODE`：默认 `menu`
- `DEF_APPROACH_URL` / `DEF_APPROACH_TARGET`：可选靠近桥接

在项目根目录执行 `python3 -m Yuan_Note.tools.pack` 后导入对应 RPK。

## 运行时会做什么

1. 启动嵌入式 HTTP 服务，输出日志 `LOCAL_SERVER_READY`。
2. 优先调用 `robot.capture_utterance(...)`；Lumina 回退使用 `robot.wait("asr_heard")` 加 `robot.get_asr_result()` 获取最终转写文本。
3. 在机器人本地解析、保存和提醒，不需要电脑。
4. 接受 iPad App 的配对请求和模型配置：
   - `GET /api/settings`
   - `POST /api/settings/llm`
   - `POST /api/settings/llm/test`
5. 大模型配置保存在数据目录的 `settings.json`，权限 `0600`；机器人直接调用模型，出错回退本地规则。

## 数据存储

默认数据目录为 `~/.yuan_note/`，不可写时回退 `/tmp/yuan_note/`：

- `yuan_note.db`：笔记与会议 SQLite
- `settings.json`：大模型配置和 API Key

可用环境变量 `YUAN_NOTE_DATA_DIR` 覆盖。

## 支持的口语命令

- “小元小元，提醒我下午三点钟去健身”
- “小元小元，提醒我等会在京东上进行买菜”
- “记一下，要买牛奶和鸡蛋”
- “查看清单”
- “开始会议，项目复盘”，会后说“结束会议”
- “进入提醒守护”
- “退出”

## 隐私和安全边界

- `capture_utterance` 返回 ASR 文本，不保证提供原始音频；本包只保存文本。
- API Key 绝不会写入日志，也不会写入 iPad `UserDefaults`。
- 局域网 HTTP + 配对码不加密传输，请只在可信 Wi-Fi 使用。
- Q1 确认动作为 `robot.motion.preset("挥手")`，T1 Pro 为 `robot.motion.preset("右手挥手")`。
- 自由移动靠近用户仍需要外部导航、建图和避障服务。
