# Yuan_Note

同一个 Skill 同时支持 Q1 与 T1 Pro。`tools/pack.py` 会生成 `Yuan_Note_Q1.rpk` 和 `Yuan_Note_T1_Pro.rpk` 两个机型构建包，包名统一为 `Yuan_Note`，运行时会自动识别机器人机型。

## 启动前

1. 在电脑上启动 Yuan_Note 后端（见项目根目录 README）。
2. 确认机器人和电脑连接同一局域网，并且电脑防火墙允许 TCP 8765 端口。
3. 修改 `src/main.py` 顶部的部署常量：

   - `DEF_BACKEND_URL`：电脑局域网地址，例如 `http://192.168.1.20:8765`
   - `DEF_API_TOKEN`：如果后端启用了 `YUAN_NOTE_API_TOKEN`，填写相同令牌
   - `DEF_MODE`：默认 `menu`，无需自动语音输入时可改为 `reminder`
   - `DEF_APPROACH_URL`：可选的外部导航桥接地址；未配置时原地语音提醒
   - `DEF_APPROACH_TARGET`：外部桥接可识别的目标名称，默认 `主人`

4. 在项目根目录执行 `python3 -m Yuan_Note.tools.pack`，再导入对应机型的 `.rpk`。

## 支持的口语命令

- “小元小元，提醒我下午三点钟去健身”
- “小元小元，提醒我等会在京东上进行买菜”
- “记一下，要买牛奶和鸡蛋”
- “查看清单”
- “开始会议，项目复盘”，会后说“结束会议”
- “进入提醒守护”
- “退出”

提醒型和普通注意事项都会进入清单；没有时间的注意事项不会凭空生成到期时间。

## 模式

- `menu`：启动后守护会话，轮询到期事项并等待口语命令。
- `note`：采集并记录一次事项，适合单次触发测试。
- `meeting`：直接进入会议记录。
- `reminder`：只轮询到期提醒，不主动采集发言。
- `overview`：播报待办概况。

## 隐私和设备边界

- `capture_utterance` 通常返回语音识别文本，不保证提供原始音频；本包只保存文本。
- 断网时待同步文本会追加到 `/tmp/yuan_note_outbox.jsonl`，权限设为仅当前用户可读写；其中包含提醒原文，调试结束后应清理。
- Q1 确认动作为 `robot.motion.preset("挥手")`，旧接口回退为动作 ID `3004`。
- T1 Pro 确认动作为 `robot.motion.preset("右手挥手")`，旧接口回退为动作 ID `1`。
- 自由移动靠近用户需要另接导航、建图和避障服务，本包不直接控制底盘移动。
