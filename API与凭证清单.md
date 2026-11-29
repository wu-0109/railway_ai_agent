# API 与凭证清单 · 铁路信号人机协同主动诊断智能体 V0.3

> 配套《比赛演示_CMD命令清单.md》第 ④ 步「现场编辑 .env 填写凭证」。
> **本文件不含任何密钥明文**。密钥只存放在项目根目录 `.env` 与 `runtime\api_key.local`（都在 `.gitignore` 里）。

---

## 0. 先说结论

- 两个凭证都已在本项目 `.env` 中填好并真实拨测通过：
  - `DASHSCOPE_API_KEY`：**现用你自己在百炼控制台填的那把 `sk-ws-...`**（长度 115，
    前缀 `sk-ws-H.YYHRLD...`，后缀 `...tgRg`）—— 唯一鉴权密钥；
  - `DASHSCOPE_WORKSPACE_ID`：`ws-s0b1iz4rpe8l4smq` —— 业务空间 ID。
- 这把 Key 已单独实测：共享网关文字模型 **HTTP 200**、云端 TTS 返回 **50491 字节 MP3**、
  云端 ASR 正常返回识别文字。**Key 本身没有任何问题**，之前「填好了却不行」是配置被模板覆盖所致。
- 该业务空间的**专属端点实测返回 403（Workspace.AccessDenied）**。
  因此 `.env` 里设 `USE_WORKSPACE_ENDPOINT=0`，让实际请求走已验证可用的共享网关
  `dashscope.aliyuncs.com`；`app/orange_api.py` 与 `app/voice.py` 另有代码级硬兜底，
  即使这一行被删掉，也不会再把请求打到 403 的专属域名。
  `cloud_ready()` 仍要求 Workspace ID 非空，所以 `/api/health` 里 `voice_cloud_configured` 保持 `true`。
  日后若拿到有权限的业务空间，把该值改回 `1` 即可恢复专属域名。
- **每次启动服务自动自愈 `.env`**（`app\env_guard.py`）：`.env` 被 `copy .env.example .env`
  清空、密钥被删、`WORKFLOW_ENGINE` 退回 `local`、`USE_WORKSPACE_ENDPOINT` 丢失，
  重启后都会自动补齐，不需要再手动重配。实测把 `.env` 整体换成空模板后重启，health 六项依旧全绿。
- 三层兜底：`.env`（主）→ `runtime\api_key.local` + `runtime\workspace.local`（自动恢复副本）
  → `check_config.py` 自检。

---

## 1. `.env` 全部配置项（现场编辑时对照）

> `.venv\Scripts\python.exe check_config.py` 会逐项列出并标注 `[OK]`，密钥只显示掩码。

| # | 配置项 | 当前值 | 用途 |
|---|---|---|---|
| 1 | `DASHSCOPE_API_KEY` | 已填（不在此展示） | 文字大模型 / 橙色流程 / 云端 ASR+TTS 的唯一鉴权密钥 |
| 2 | `DASHSCOPE_WORKSPACE_ID` | `ws-s0b1iz4rpe8l4smq` | 业务空间 ID；健康检查要求非空 |
| 3 | `USE_WORKSPACE_ENDPOINT` | `0` | 0=走共享网关（本机专属端点 403）；1=走专属域名 |
| 4 | `DASHSCOPE_REGION` | `cn-beijing` | 地域，必须与 Key 同地域 |
| 5 | `QWEN_BASE_URL` | `https://dashscope.aliyuncs.com/compatible-mode/v1` | OpenAI 兼容端点 |
| 6 | `QWEN_MODEL` | `qwen-plus` | `/demo` 文字模型（低延迟；`qwen3.5-plus` 思考型会超时降级） |
| 7 | `QWEN_TIMEOUT` / `QWEN_THINKING` | `90` / `0` | 关闭思考模式，避免超时降级 |
| 8 | `ORANGE_QWEN_MODEL` | `qwen-plus` | 橙色流程对话模型 |
| 9 | `VOICE_PROVIDER` | `browser` | 前端默认语音模式；界面选择框才是实际开关 |
| 10 | `ASR_MODEL` | `fun-asr-realtime` | 云端语音识别模型 |
| 11 | `TTS_MODEL` | `qwen-audio-3.1-tts-flash` | 云端语音合成模型 |
| 12 | `TTS_VOICE` | `longanhuan_v3.1` | 音色，必须与 TTS 模型匹配 |
| 13 | `WORKFLOW_ENGINE` | `langgraph` | 真 LangGraph（interrupt / resume） |

---

## 2. 会调用外部 API 的 6 个地方

| 本地接口 | 外部能力 | 前端触发点 |
|---|---|---|
| `POST /api/cases/{sid}/chat` | 千问文字大模型 | 主页面聊天框「发送」 |
| `POST /api/orange/chat` | 千问文字大模型（橙色流程） | 右下「语音人机协同」→ 橙色流程对话 |
| `POST /api/orange/listen` | 云端 ASR | 橙色流程录音识别 |
| `POST /api/orange/speak` | 云端 TTS | 橙色流程播报 |
| `POST /api/voice/asr` | DashScope SDK Fun-ASR | 选「② 百炼Fun-ASR＋Qwen TTS」→ 口述提问 |
| `POST /api/voice/tts` | DashScope SDK Qwen TTS | 「播报当前任务 / 播报 AI 回复」 |

不花钱、不需要 Key 的功能：本地诊断引擎各步骤、浏览器自带语音识别/合成、
`GET /api/health`、`/api/orange/health`、`/api/scenarios`、`/docs`。

---

## 3. 现场编辑 `.env` 的操作

```bat
notepad .env
```

- 需要展示「填写」时：找到 `DASHSCOPE_API_KEY=` 与 `DASHSCOPE_WORKSPACE_ID=` 两行，
  把值删掉再原样粘回、保存（**按名字找，不要记行号**，文件里有注释行）。
- Key 从 `runtime\api_key.local` 复制；Workspace ID 见本文件第 0 节。
- **投屏注意**：记事本会显示完整密钥，建议只展示注释区，或改用
  `.venv\Scripts\python.exe check_config.py`（掩码输出，不打印明文）。
- 服务已在运行时改了 `.env`：`Ctrl+C` 重启一次服务即可；**重启会自动补齐被清空的配置**。
- **禁止 `copy .env.example .env`**：空模板会清空密钥（虽能自愈，但会打断现场演示）。
- 不要把 `.env` / `runtime\api_key.local` 发群、截图或提交到 Git。

---

## 4. 去哪里获取凭证（只在需要换 Key 时看）

| 凭证 | 获取地址 | 步骤 |
|---|---|---|
| `DASHSCOPE_API_KEY` | <https://bailian.console.aliyun.com/> | 右上角头像 → API-KEY 管理 → 创建/复制 |
| `DASHSCOPE_WORKSPACE_ID` | 百炼控制台 → 业务空间管理 | 复制形如 `ws-xxxxxxxx` 的空间 ID |
| 地域说明 | <https://help.aliyun.com/zh/model-studio/regions> | 北京 `cn-beijing` / 新加坡 `ap-southeast-1` |

**地域不能混用**：北京 Key 配 `cn-beijing`，Workspace ID 也必须属于同一地域。
换 Key 后记得同步 `runtime\api_key.local`（跑一次 `check_config.py` 会自动同步）。

---

## 5. 本次实测结果（2026-11-29，E 盘项目）

| 项目 | 结果 |
|---|---|
| `.venv` | Python **3.13.14**，pydantic-core 2.50.5 匹配，`import app.main` 正常 |
| SDK / 工作流 | DashScope 2.1.2、LangGraph 1.2.24、checkpoint-sqlite 3.1.3 |
| 配置自检 | 全部 `[OK]`，`配置就绪`，退出码 0 |
| 自动化测试 | `17 passed` |
| `/api/health` | `ok=true`、`llm_mode=qwen-api`、`voice_cloud_configured=true`、`workflow_engine=langgraph`、`langgraph_requested=true`、`langgraph_error=null` |
| `/api/orange/health` | `configured=true` |
| 真实云端拨测 | `6/6 项通过`：健康检查、橙色健康、文字大模型、橙色对话、云端 TTS（50491 字节 MP3）、云端 ASR |
| 两种对话模式 | `plain`（列举多种可能原因）与 `flow`（分步追问）均真实返回不同风格的回答 |
| 第 4 行热切换 | 服务不重启，改 `plain→flow` 后刷新即返回新 JS（服务端 `Cache-Control: no-store`） |
| 启动自愈 | 把 `.env` 覆盖成空模板后重启，5 项关键配置自动补齐，health 六项仍全绿 |
| 打开网页 / 终止程序 | `打开网页.bat` 打印网址并自动开浏览器；`停止服务.bat` 真正杀掉 PID 并释放 8000 |

---

## 6. 安全边界（答辩要点）

本项目**不连接转辙机、继电器、真实测量端子或联锁控制系统**。ASR 只转写文字、LLM 只做解释、
动态选测由本地专业算法计算、状态写入必须经过人工 `confirmed:true`。语音识别结果永远先进入
「可手动纠正」文本框，不会自动写入诊断库。所有案例均为虚构教学数据。
