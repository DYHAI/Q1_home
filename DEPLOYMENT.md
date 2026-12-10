# 办公守护者 Q1 / T1 Pro 真机部署与验收手册

适用版本：`office_wellness_q1 0.2.1`  
更新日期：2026-12-10

## 1. Skill 定位

办公守护者面向家庭中大人办公、小孩写作业等长时间伏案场景。机器人通过主动提醒和上身动作示范，帮助使用者建立规律的工作与学习节奏。

- 每 45 分钟提醒看向约 6 米外，由机器人负责语音提示并计时 20 秒。该功能不使用摄像头判断视线。
- 每 60 分钟提醒喝水，水杯由使用者自行拿取。
- 每 120 分钟提醒起身，并带领约一分钟的伸懒腰、肩部绕环和颈部放松。
- 多个提醒时间重叠时，合并为同一次流程。

## 2. 部署前提

1. 目标设备为 Q1，且固件支持 Skill 运行环境和以下上身动作：
   - `3010`：伸懒腰
   - `3004`：肩部活动
   - `3001`：颈部放松
   - `3008`：完成反馈
2. 开发电脑和机器人处于可互通的网络中。
3. 已安装 PrimeConsole。
4. 已取得机器人 SSH 用户和密码或私钥。
5. 测试场地至少清空机器人周围 1 米，并确保机器人处于稳定的室内模式。
6. 如果使用 Q1 普通版，先向设备管理员确认该固件允许部署自定义 Skill，并确认所需动作 ID 可用。Q1 探索版更适合开发测试。

## 3. 部署文件

正式包：

- `office_wellness_q1.rpk`
- `tools/deploy_test.py`

现场演示包：

- `office_wellness_q1_demo.rpk`
- `office_wellness_t1_pro.rpk`
- `office_wellness_t1_pro_demo.rpk`

主要配置：

- 护眼间隔：45 分钟
- 护眼计时：20 秒
- 喝水间隔：60 分钟
- 起身间隔：120 分钟
- 单次会话：8 小时

当前动作说明：

- Q1 Skill 优先调用命名动作“伸懒腰”“挥手”“开心”“任务完成”，便于 PrimeConsole 识别。
- 新版命名动作不可用时，程序回退到 `3010`、`3004`、`3001`、`3008`。
- `挥手`和`开心`分别作为肩部活动和颈部放松的演示动作，正式部署前必须观察目标固件中的实际表现。

## 4. 部署前自检

在仓库根目录运行：

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile office_wellness_q1/src/main.py
python3 pack.py office_wellness_q1
python3 -m zipfile -l office_wellness_q1.rpk
```

检查结果必须满足：

- 自动测试显示 `OK`。
- 语法检查无输出、退出码为 0。
- `.rpk` 中包含 `skill.md`、`readme.md`、`cfg/pkg.yaml` 和 `src/main.py`。
- `cfg/pkg.yaml` 中的版本为 `0.2.1`，`package_name` 为 `office_wellness_q1`。

## 5. 先在电脑上做逻辑模拟

正式配置第一次护眼提醒在 45 分钟后，不适合立即验收。先运行加速模拟：

```bash
python3 simulate.py \
  --stand-seconds 4 \
  --water-seconds 2 \
  --eye-seconds 1 \
  --eye-rest-seconds 1 \
  --session-seconds 10 \
  --max-stand 1 \
  --max-water 1 \
  --max-eye 1
```

预期输出依次包含：

- `EYE_REMINDER`
- `WATER_REMINDER`
- `STAND_REMINDER`
- `MOVE 3010`
- `MOVE 3004`
- `MOVE 3001`
- `MOVE 3008`
- `WELLNESS_SESSION_DONE`

## 6. 真机短周期冒烟测试

不要直接把 8 小时正式会话作为第一次测试。

### 6.1 创建测试副本

复制一份独立目录：

```bash
cp -R office_wellness_q1 office_wellness_q1_smoke
```

编辑 `office_wellness_q1_smoke/src/main.py` 顶部常量：

```python
STAND_INTERVAL_MINUTES = 1
WATER_INTERVAL_MINUTES = 0.5
EYE_INTERVAL_MINUTES = 0.25
EYE_REST_SECONDS = 20
SESSION_HOURS = 0.05
MAX_STAND_REMINDERS = 1
MAX_WATER_REMINDERS = 1
MAX_EYE_REMINDERS = 1
```

说明：

- 第一次护眼约在 15 秒后。
- 喝水约在 30 秒后。
- 起身操约在 60 秒后。
- 测试会话约 3 分钟。

编辑 `office_wellness_q1_smoke/cfg/pkg.yaml`：

```yaml
package_name: office_wellness_q1_smoke
version: 0.2.1-smoke
description: 办公守护者真机短周期测试包
author: office-wellness-lab
robot_model: q1
sdk_version: v1.0.0
pkg_type: skill
```

打包：

```bash
python3 pack.py office_wellness_q1_smoke
python3 -m zipfile -l office_wellness_q1_smoke.rpk
```

### 6.2 确认机器人网络和 SSH

向设备管理员获取机器人 IP，并从电脑测试：

```bash
ping <Q1_IP>
```

确认 SSH 登录：

```bash
ssh <SSH_USER>@<Q1_IP>
```

登录后能进入机器人终端，才继续部署。

### 6.3 上传调试文件和测试包

```bash
scp tools/deploy_test.py <SSH_USER>@<Q1_IP>:/tmp/
scp office_wellness_q1_smoke.rpk <SSH_USER>@<Q1_IP>:/tmp/
```

### 6.4 在机器人上启动测试

```bash
ssh <SSH_USER>@<Q1_IP>
python3 /tmp/deploy_test.py /tmp/office_wellness_q1_smoke.rpk 300
```

预期结果：

- 安装成功并显示 `pkg_id`。
- 创建任务成功并显示 `task_id`。
- 最终显示 `final: success`。
- `stdout` 中出现 `WELLNESS_SESSION_DONE`。

`deploy_test.py` 默认只轮询约 150 秒。如果脚本显示 `still running after 150 seconds`，记下 `task_id`，通过任务接口继续查询，或者直接在 PrimeConsole 查看任务。

## 7. PrimeConsole 图形界面部署

1. 打开 PrimeConsole。
2. 选择已经授权的 Q1。
3. 进入「Skill 验证」。
4. 导入 `office_wellness_q1_smoke.rpk`。
5. 确认显示包名、版本 `0.2.1-smoke` 和识别结果。
6. 启动测试会话。
7. 依次确认：
   - 护眼语音播放，并有 20 秒等待。
   - 喝水语音播放。
   - 机器人依次执行 `3010`、`3004`、`3001`、`3008`。
   - 会话最终正常结束。
8. 短测通过后，再导入正式包 `office_wellness_q1.rpk`。

## 8. 动作验收

在机器人终端检查动作日志：

```bash
grep "Animation task成功" /robot/persist/log/task_engine/task_engine.log | tail -20
```

必须找到以下动作 ID：

- `3010`
- `3004`
- `3001`
- `3008`

同时观察机器人本体：

- `3010` 应呈现伸懒腰动作。
- `3004` 应出现肩部活动演示。
- `3001` 应出现颈部放松相关演示。
- `3008` 应出现完成反馈动作。

常见拒绝原因：

| reason | 含义 | 处理 |
| --- | --- | --- |
| 24 | Q1 室内模式拒绝了全身动作 | 确认只调用上身动作 |
| 19 | 当前设备形态不支持该动作 | 切换到适用形态或替换动作 |
| 28 | 前一个动作不可打断 | 等动作结束后再执行 |
| 42 | 动作队列仍被占用 | 增加等待时间或检查中断设置 |
| 17 | 动作 ID 不存在 | 核对目标固件动作表 |

## 9. 声音与计时验收

确认以下项目：

- 护眼语音完整播放。
- 护眼语音后等待约 20 秒再播报结束语。
- 喝水提示可以听清。
- 起身操四段提示和动作顺序一致。
- 同一句语音没有被下一动作提前截断。
- 重叠提醒没有连续重复播报。

如果语音提前结束，检查：

- 音量设置。
- `get_audio_play_state()` 返回是否稳定。
- 是否在语音尚未结束时发送了新动作。

## 10. 正式版本部署

短周期测试和动作验收全部通过后，使用正式包：

```text
office_wellness_q1.rpk
```

正式配置：

| 功能 | 间隔 | 时长 |
| --- | --- | --- |
| 护眼 | 45 分钟 | 20 秒 |
| 喝水 | 60 分钟 | 单次语音 |
| 起身操 | 120 分钟 | 约 1 分钟 |
| Skill 会话 | 8 小时 | 自动结束 |

正式开始前：

1. 核对机器人剩余电量。
2. 将机器人放在稳定、不会被碰倒的位置。
3. 确认室内模式允许 `3010`、`3004`、`3001`、`3008`。
4. 确认设备没有运行其他占用动作队列的任务。
5. 在 PrimeConsole 中启动正式会话。

长时间运行注意事项：

- 8 小时任务可能持续占用机器人。
- 如果平台限制单次任务时长，将 `SESSION_HOURS` 缩短，或改用系统定时任务在每次提醒时启动短 Skill。
- 正式使用前至少连续运行两轮，确认机器人不会提前退出。

## 11. 验收清单

- [ ] `.rpk` 导入成功。
- [ ] 包名和版本显示正确。
- [ ] 护眼提醒在预定时间触发。
- [ ] 护眼倒计时约为 20 秒。
- [ ] 喝水提醒在预定时间触发。
- [ ] `3010` 动作执行成功。
- [ ] `3004` 动作执行成功。
- [ ] `3001` 动作执行成功。
- [ ] `3008` 动作执行成功。
- [ ] 四周 1 米范围内无障碍。
- [ ] 连续运行两轮无崩溃。
- [ ] 会话正常结束并写入 `WELLNESS_SESSION_DONE`。

## 11.1 现场演示版

现场演示版不等待 45、60 或 120 分钟的提醒间隔，也不等待完整的 20 秒护眼时间和一分钟起身操时长。启动后会按以下顺序立即演示：

1. 护眼提醒
2. 喝水提醒
3. 伸懒腰、肩部活动、颈部放松和完成反馈

打包命令：

```bash
python3 pack.py office_wellness_q1_demo
python3 -m zipfile -l office_wellness_q1_demo.rpk
```

上传和启动：

```bash
scp tools/deploy_test.py <SSH_USER>@<Q1_IP>:/tmp/
scp office_wellness_q1_demo.rpk <SSH_USER>@<Q1_IP>:/tmp/
ssh <SSH_USER>@<Q1_IP> \
  'python3 /tmp/deploy_test.py /tmp/office_wellness_q1_demo.rpk 300'
```

日志中应依次出现：

- `CORE_DEMO_1 EYE_REST`
- `CORE_DEMO_2 WATER`
- `CORE_DEMO_3 STAND_AND_MOVE`
- `MOVE 3010`
- `MOVE 3004`
- `MOVE 3001`
- `MOVE 3008`
- `DEMO_DONE`

现场演示包只用于展示和验收，不用于日常定时守护。

## 11.2 T1 Pro 版本

T1 Pro 正式包：

```text
office_wellness_t1_pro.rpk
```

T1 Pro 现场演示包：

```text
office_wellness_t1_pro_demo.rpk
```

Skill 会在起身操前调用 `robot.get_t1_robot_form()`，并通过新版
`robot.motion.preset("动作名")` 接口选择动作：

| 当前形态 | 命名动作 | 使用方式 |
| --- | --- | --- |
| 四足 `quadruped` | 四足伸展 | 伸懒腰段落 |
| 四足 `quadruped` | 右手挥手 | 肩部活动段落 |
| 四足 `quadruped` | 左手挥手 | 颈部放松段落 |
| 四足 `quadruped` | 四足舞蹈 | 完成反馈 |
| 双足 `biped` | 双手开心 | 伸懒腰段落 |
| 双足 `biped` | 右手挥手 | 肩部活动段落 |
| 双足 `biped` | 双手讲解 | 颈部放松段落 |
| 双足 `biped` | 双手比心 | 完成反馈 |

T1 Pro 真机测试步骤：

1. 在手机 App 中确认设备型号是 T1 Pro，并记录当前是双足还是四足形态。
2. 将机器人周围至少 1.5 米范围清空，并确认形态切换和动作运行不会碰到家具或人员。
3. 先导入 `office_wellness_t1_pro_demo.rpk`，确认三项功能连续演示正常。
4. 日志中检查 `T1_PRO_FORM`，确认实际形态与预期一致。
5. 四足形态应检查动作 `43`、`1`、`26`、`7`。
6. 双足形态应检查动作 `43`、`1`、`26`、`31`。
7. 现场演示通过后，再导入 `office_wellness_t1_pro.rpk` 测试正式定时版。

注意：

- T1 Pro 的动作可能涉及移动或全身姿态，执行前必须确保场地安全。
- 同一动作 ID 在不同固件版本中的表现可能不同，以目标真机为准。
- 四足形态使用四足动作库中的命名动作，避免调用双足专属动作。
- T1 Pro 正式版同样默认运行 8 小时，首次真机测试应先使用现场演示包。

## 12. 停止与回滚

通过 PrimeConsole 停止当前任务。

如使用 HTTP 调试接口，可删除运行中的任务：

```bash
curl -X DELETE http://127.0.0.1:58080/tasks/<TASK_ID>
```

删除测试包：

```bash
curl -X DELETE http://127.0.0.1:58080/packages/office_wellness_q1_smoke
```

不要删除正式包，除非已经确认需要回滚。

