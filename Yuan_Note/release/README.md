# Yuan_Note 发布包（v0.2.0）

- `Yuan_Note_Q1.rpk`：Q1 包，`package_name: Yuan_Note`，`robot_model: q1`
- `Yuan_Note_T1_Pro.rpk`：T1 Pro 包，`package_name: Yuan_Note`，`robot_model: t1`
- `SHA256SUMS.txt`：SHA256 校验值

## 本版架构

RPK 内含机器人本地 HTTP 服务、中文解析器、SQLite、会议汇总与可选 LLM 客户端。iPad App 直接连接机器人 `8787` 端口，不再依赖电脑端。

- 平台 ASR：`robot.capture_utterance(...)`
- 配对码：默认 `246810`，正式部署前请修改 `main.py` 中的 `DEF_LOCAL_API_TOKEN`
- 数据目录：默认 `~/.yuan_note/`，不可写时回退 `/tmp/yuan_note/`
- 大模型配置：由 iPad 设置页写入，保存在权限 `0600` 的 `settings.json`

## 使用前

1. 修改配对码并重新运行 `python3 -m Yuan_Note.tools.pack`。
2. 在 PrimeConsole 导入，确认 `audio.capture` 与 `motion.preset` 两项原子能力。
3. 部署到 Q1 或 T1 Pro 并启动，检查日志 `LOCAL_SERVER_READY ... port=8787`。
4. iPad 填写机器人 IP、配对码及大模型配置，点击“保存并测试”。

详细步骤见 [部署说明](../docs/deployment.md)。
