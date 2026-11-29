# 比赛演示：逐条输入 CMD 指令，最后生成网址并在浏览器打开

> 目标：**在文件夹地址栏敲 `cmd`，一条一条手动输入命令**，让评委看到
> 「检查 Python → 建虚拟环境 → 装 SDK/依赖 → **现场编辑 .env 填写两个凭证** → 配置自检 → 跑测试
> → 检查端口 → 启动后端 → **出现 Uvicorn running on http://127.0.0.1:8000 → 生成网址 → 浏览器打开**
> → 接口验收 → 真实云端拨测 → plain/flow 对照实验 → 终止服务」的完整搭建过程。
>
> 前 4 条主干命令与老师给的教程完全一致（端口固定 8000）：
> ```
> python --version
> python -m venv .venv
> .venv\Scripts\python.exe -m pip install -r requirements.txt
> .venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
> ```
> 本清单所有命令已于 2026-11-29 在**真实 CMD** 里逐条实测通过：
> `Python 3.13.14` / `配置就绪` / `17 passed` / `6/6 项通过` / `/api/health 六项全绿` /
> `Uvicorn running on http://127.0.0.1:8000` / 浏览器首页 200 / `停止服务.bat` 释放端口 /
> **把 .env 清空成模板后重启，自动恢复且 health 依旧全绿**。

---

## 0. 唯一正确的文件夹

```
E:\第四步演示：铁路信号人机协同主动诊断智能体 V0.3
```

这一层里同时有 `.venv`、`app`、`web`、`tests`、`.env`、`requirements.txt`、
`check_config.py`、`打开网页.bat`、`停止服务.bat` 和本清单。
**桌面上的其它副本都不要用**（`- 副本` 已删除并送入回收站，内层嵌套那份是旧前端、
`.env` 密钥为空，在那里启动必然报「缺少 DASHSCOPE_API_KEY」）。

### 打开 CMD
资源管理器进入该文件夹 → 单击地址栏 → 输入 `cmd` 回车。CMD 自动定位到该文件夹，不用 `cd`。

### 先切一下代码页（保证中文日志不乱码）
```bat
chcp 65001
```

---

## 1. 逐条输入（每条敲完回车，等输出结束再敲下一条）

### ① 检查 Python
```bat
python --version
```
- 期望：`Python 3.13.14`。
- **讲解词**：「先确认解释器版本，这是后面所有依赖能不能装上的前提。」

### ② 创建虚拟环境
```bat
python -m venv .venv
```
- 无输出即成功。可接着敲 `.venv\Scripts\python.exe -V` 复核，仍是 `Python 3.13.14`。
- 这条命令**可以重复敲**，不会破坏已装好的依赖。
- **讲解词**：「用独立虚拟环境隔离依赖，保证工程可复现。」
- ⚠️ **不要**改用 `C:\Users\1\Desktop\python\python.exe`（那是 Python **3.15**）。
  项目根目录有 `python.bat` 锁定器，**在这个文件夹里敲 `python` 一定走 3.13**。

### ③ 安装依赖（一条命令装齐 SDK、云端语音、LangGraph）
```bat
.venv\Scripts\python.exe -m pip install -r requirements.txt
```
- 期望：`Requirement already satisfied` / `Successfully installed`，无报错。
- `requirements.txt` 已合并 `dashscope`、`langgraph`、`langgraph-checkpoint-sqlite`，
  所以**只装这一个文件**就能让 health 里声音和 LangGraph 都是 true。
- 复核（可选）：`.venv\Scripts\python.exe -m pip show dashscope langgraph langgraph-checkpoint-sqlite`
- pip 源已修为可用的阿里云源，**命令里不用加 `-i`**。
- **讲解词**：「DashScope SDK 负责云端 ASR/TTS，LangGraph 负责 interrupt/resume 工作流。」

### ④ 现场编辑 .env 填写凭证（比赛要求的演示动作）
```bat
notepad .env
```
打开后找到这两行（**不按行号记，按名字找**）：

| 配置项 | 现场填写的值 |
|---|---|
| `DASHSCOPE_API_KEY=` | 从 `runtime\api_key.local` 复制（**密钥，不要投屏明文**） |
| `DASHSCOPE_WORKSPACE_ID=` | `ws-s0b1iz4rpe8l4smq`（不是密钥，可展示） |

**现场演示「填写」的稳妥做法**：把这两行的值删掉，再原样粘回，保存。
评委能看到手动配置的过程，文件内容不变，后面每一步依然全部正确。

- 现在用的是你自己填的 `sk-ws-...` 那把 Key，已实测文字模型 200、TTS 50491 字节、ASR 正常。
- **每次启动服务都会自动补齐 .env**：密钥被删、`copy .env.example .env` 清空模板、
  `WORKFLOW_ENGINE` 退回 `local`、`USE_WORKSPACE_ENDPOINT` 丢失，重启后都会自动修回
  （实现在 `app\env_guard.py`）。所以「填完就行」，以后每次重启都是好的。
- 粘错时第 ⑤ 步 `check_config.py` 也会从 `runtime\api_key.local` 自动恢复。
- **禁止执行 `copy .env.example .env`** —— 空模板会清空密钥（虽然现在能自愈，但现场会打断演示节奏）。
- `.env` 在**服务进程启动时**载入：如果服务已经开着又改了 `.env`，按第 ⑧ 步 Ctrl+C 重启一次即可。
- **讲解词**：「凭证与代码分离，密钥只放在 `.env`；配置有启动自愈兜底。」

### ⑤ 配置自检（不打印密钥明文，适合投屏）
```bat
.venv\Scripts\python.exe check_config.py
```
- 逐项列出 14 项配置、8 项依赖，密钥只显示前后缀。
- 期望结尾 `配置就绪`，**退出码 0**。
- **讲解词**：「启动前做配置体检：密钥、地域、模型、音色、工作流引擎逐项核对。」

### ⑥ 跑自动化测试
```bat
.venv\Scripts\python.exe -m pytest tests -q
```
- 期望：`17 passed`。

### ⑦ 检查端口（体现排障能力）

> **每场演示开场先跑一次 `停止服务.bat`**（端口本来就空闲时执行也完全安全），
> 再启动后端，这样第 ⑧ 步永远不会有 `WinError 10048` 端口冲突 —— 这是「每次打开都是好的」的开场习惯。

```bat
netstat -ano | findstr "LISTENING" | findstr ":8000"
```
- **没有输出**才是对的（端口空闲）。
- 若有 `LISTENING`：敲 `停止服务.bat` 终止旧服务，再查一次。

### ⑧ 启动后端（本轮演示核心，窗口持续打印日志）
```bat
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
窗口依次打印：
```
INFO:     Started server process [xxxxx]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
```
**出现 `Uvicorn running on http://127.0.0.1:8000` 后保持这个命令窗口打开**。
也可以双击 `start_windows.bat` 或 `start_langgraph_windows.bat`，它们是同一条命令、同一端口。

刷新页面时日志里出现 `GET /favicon.ico HTTP/1.1" 204 No Content` 是**正常的**（浏览器在要网站图标），
**不是报错**；页面已声明图标，旧版本里的红色 `404 Not Found` 已消除。
判断服务是否正常只看业务行：`GET /...`、`POST /api/orange/chat`、`POST /api/orange/speak` 全部 `200 OK` 即可。

### ⑨ 生成网址并放到浏览器打开（你要的「最后一步」）
**另开一个 CMD**（在同一文件夹地址栏再敲一次 `cmd`），输入：
```bat
打开网页.bat
```
它会生成并打印：
```
 ==========================================================
    演示网址 DEMO URL

    http://127.0.0.1:8000/

    健康检查 : http://127.0.0.1:8000/api/health
    橙色流程 : http://127.0.0.1:8000/api/orange/health
 ==========================================================

   health HTTP status : 200

    正在用默认浏览器打开 ...
    已打开。若浏览器没弹出，把上面的网址复制进浏览器即可。
```
然后**自动用默认浏览器打开** `http://127.0.0.1:8000/`。
窗口会停住让你看清网址，**看完按任意键**回到提示符（或直接关掉这个窗口）。
浏览器里按 `Ctrl+F5` 强制刷新一次。

- **讲解词**：「后端起来的那一刻就生成了本机回环地址，把端口 8000 交给浏览器即可看到界面。」

### ⑩ 接口验收（在第二个 CMD 里，不打断启动窗口）
```bat
curl http://127.0.0.1:8000/api/health
curl http://127.0.0.1:8000/api/orange/health
```
`/api/health` 必须全对：
```
ok: true                llm_mode: "qwen-api"
voice_cloud_configured: true     workflow_engine: "langgraph"
langgraph_requested: true        langgraph_error: null
```
`/api/orange/health` 期望 `{"model":"qwen-plus","configured":true,"offline_asr":true}`。

### ⑪ 真实云端拨测（不只看 true，约 30–60 秒）
```bat
.venv\Scripts\python.exe check_config.py --probe
```
期望 `拨测结果：6/6 项通过`：`/api/health`、`/api/orange/health`、`/demo 文字大模型`
（`source=qwen-api`）、`橙色流程大模型`、`云端 TTS`（MP3 约 5 万字节）、`云端 ASR`（返回识别文字）。

### ⑫ 老师要求的对照实验：plain → flow（**改完只刷新，不重启服务**）

老师原文：「切换只需改 `orange-voice.js` **第 4 行**，保存后**刷新页面，无需重启服务**；
标题会显示当前模式。」

1. **起始状态**：`web\orange-voice.js` 第 4 行是 `const DIALOGUE_MODE = "plain";`
   （与老师文档「当前已设为普通大模型」一致），页面标题显示「AI 对话 · 普通大模型 · 云端 qwen-plus」；
2. 用 **VSCode** 打开 `web\orange-voice.js`，把第 4 行引号里的一个单词 `plain` 改成 `flow`，保存；
3. **只按 `Ctrl+F5` 刷新浏览器**（第 ⑧ 步的服务窗口不用动、不用 Ctrl+C、不用重敲命令）；
4. 标题变成「AI 对话 · 橙色流程控制 · 云端 qwen-plus」，用同一道题再问一遍，回答明显不同；
5. 想再看一遍，把第 4 行改回 `"plain"`，`Ctrl+F5` 即可切回来。

**实测结果**（同一道题：「五线制道岔启动时表示灯无表示，可能是什么原因？」）：

| 模式 | 云端回答（摘要） |
|---|---|
| `plain` | 「可能原因有以下几点：一是表示继电器未吸起…二是自动开闭器接点接触不良…三是电机碳刷磨损…六是室内表示变压器故障或熔断器熔断」——普通千问一次列出多种可能原因 |
| `flow` | 「表示灯无表示，可能是启动电路故障、缺口故障或卡阻故障。需要结合电流曲线进一步判断。**启动电流曲线持续了多久？**」——橙色流程先收窄到三类原因，再分支追问 |

两次请求都真实调用 `qwen-plus`（`llm_mode=qwen-api`），后端把本轮实际模式回传在响应里：
按 `F12` → Network → `chat` → Response 可看到 `"mode":"plain"` / `"mode":"flow"` 和
`"model":"qwen-plus"`，这就是「云端智能体输出随一个单词改变」的硬证据。

- 服务端已对 `/static/*` 与页面加 `Cache-Control: no-store`，所以刷新一定拿到最新的第 4 行，
  浏览器缓存不会再让「改了没反应」；刷新后对话从空白开始，方便用同一组问题比较。
- **必须打开首页 `http://127.0.0.1:8000/`**（橙色对话页，加载 `orange-voice.js`）；
  `/demo` 是另一套工作台页面，不读这个开关。
- **为什么以前「有时候两种模式解释雷同」**：问题措辞一偏（少写「启动时」、问术语或一般知识），
  云端就把它判成「流程外问题」，旧版橙色流程会临时切去自由生成一段专业解释，和普通千问几乎一样，
  还多绕 5~7 秒。现已改为：橙色流程遇到流程外问题只给一句话知识补充，固定带
  `【橙色流程 · 流程外补充】` 前缀，并立即追问把对话拉回流程；问原因时干脆不列举原因。
  **任何问法下两种模式都不会再撞**，普通模式也明确禁止引导流程。
- **响应速度（云端实测）**：ASR < 1 秒、TTS 约 1.4 秒；普通大模型回答 1.5~2.5 秒（原来 4~6 秒），
  橙色流程约 1 秒，流程外问题约 2 秒（原来 7~8 秒）。做法是复用 HTTPS 连接、把回答限制在
  「一句结论 + 2~3 条要点 / 120 字」、流程外知识只生成一句话、说话结束的静音判定从
  1.05 秒缩到 0.8 秒。**仍是真实 qwen-plus 与百炼云端语音，没有降级成本地假数据。**
- 演示结束想让打开就是流程模式，把第 4 行保持 `"flow"` 即可；想下次继续演示这个「改写」动作，
  就保持 `"plain"`。**两种都正确，改一个词 + Ctrl+F5 就能切换。**
- **讲解词**：「同一套模型，只改一个前端开关，就能从自由问答切换成受控的诊断流程，且不需要重启后端。」

### ⑬ 终止服务（项目里的终止程序）
```bat
停止服务.bat
```
输出（中文、窗口保持）：
```
    终止后台服务（端口 8000）
    正在结束进程 PID 23088 ...
    已向服务进程发送终止命令。
    结果：端口 8000 已释放，服务已停止。
    完成。要重新演示，请运行 start_windows.bat
 按任意键关闭本窗口 ...
```
也可以回到第 ⑧ 步窗口按 `Ctrl+C`。`停止服务.cmd` 是同内容的备用入口（防止 `.bat` 关联异常）。

---

## 2. 讲解顺序速记

| 步 | 命令 | 想证明什么 |
|---|---|---|
| 1 | `python --version` | 解释器是受支持的 3.13 |
| 2 | `python -m venv .venv` | 依赖隔离、环境可复现 |
| 3 | `pip install -r requirements.txt` | SDK / 云端语音 / LangGraph 一次装齐 |
| 4 | `notepad .env` | **现场填写两个凭证**，配置与代码分离 |
| 5 | `check_config.py` | 配置可审计、密钥不泄露 |
| 6 | `pytest -q` | 自动化测试兜底（17 passed） |
| 7 | `netstat` | 具备工程排障能力 |
| 8 | `uvicorn ... --port 8000` | 真实启动，出现 `Uvicorn running on http://127.0.0.1:8000` |
| 9 | `打开网页.bat` | **生成网址 → 浏览器打开** |
| 10 | `curl /api/health` | 声音与 LangGraph 都是 true |
| 11 | `check_config.py --probe` | 真实云端调用 6/6，不只看配置 |
| 12 | VSCode 改第 4 行 + **Ctrl+F5** | plain / flow 两种对话模式对照，**无需重启** |
| 13 | `停止服务.bat` | 终止程序，干净收尾 |

---

## 3. 常见故障速查

| 现象 | 原因 | 处理 |
|---|---|---|
| `ImportError: cannot import name 'ArgsKwargs' from 'pydantic_core'` | 用桌面 Python 3.15 建了 `.venv` | 重敲第 ② 步（`python.bat` 会锁定 3.13 自动修回） |
| `from versions: none` / pip 找不到包 | 全局 pip.ini 原来指向异常的清华源 | 已改为阿里云源，命令无需 `-i` |
| `WinError 10048` / 端口被占 | 上一场的服务没关 | 敲 `停止服务.bat` 后重敲第 ⑧ 步；**每场开场先跑一次可彻底避免** |
| 日志里 `GET /favicon.ico ... 404 Not Found`（红字） | 浏览器自动请求网站图标，项目原来没有这个文件 | **不是故障**；现已改为 `204 No Content` 并给页面加了图标，重启服务后日志全绿 |
| 中文日志乱码 | 代码页不对 | 开头敲 `chcp 65001` |
| 页面提示「缺少 DASHSCOPE_API_KEY」 | `.env` 被空模板覆盖，或服务是在空配置时启动的 | `Ctrl+C` 后**重启一次服务**即自动补齐；或跑第 ⑤ 步自检 |
| 对话报 403 / 工作空间无权限 | 请求打到了未开通的专属域名 | `.env` 中 `USE_WORKSPACE_ENDPOINT=0`（已设，且代码有硬兜底） |
| health 里 `langgraph_error` 不是 null | 依赖没装齐 | 重敲第 ③ 步 |
| 改了 `.env` 却没变化 | `.env` 在进程启动时载入 | Ctrl+C 后重敲第 ⑧ 步 |
| 改了第 4 行没变化 | 浏览器缓存旧 JS | `Ctrl+F5`；服务端已 `no-store`，**不要重启服务** |
| 在**自己写的 bat** 里连续调用 `python` 时脚本提前结束 | CMD 规则：bat 里调用另一个 bat 要用 `call` | 写成 `call python --version`；本清单是逐条交互输入，不受影响 |

---

## 4. 项目里的程序都是干什么的

| 文件 | 作用 |
|---|---|
| `python.bat` | 解释器锁定器：本文件夹里的 `python` 固定走 3.13，杜绝 3.15 把环境改坏 |
| `setup_windows.bat` | 把第 ①②③ 步串起来一次性执行（备用，演示时仍建议逐条敲） |
| `start_windows.bat` | 等价于第 ⑧ 步那条命令，端口 8000，显示网址、保持窗口 |
| `start_langgraph_windows.bat` | 同上，并显式设 `WORKFLOW_ENGINE=langgraph` |
| `打开网页.bat` / `打开网页.cmd` | **生成网址** + health 状态 + 自动打开浏览器，窗口保持 |
| `停止服务.bat` / `停止服务.cmd` | **终止程序**：纯 `for /f` 解析 netstat 找到 8000 的 PID，`taskkill /F /T` 连进程树停掉并复核端口（不依赖 `findstr`） |
| `check_config.py` | 配置自检（`配置就绪`）/ 真实云端拨测（`--probe`，6/6） |
| `app\env_guard.py` | **启动自愈**：每次启动补齐 `.env` 里被清空/缺失的密钥与开关 |

> 三个 `*_windows.bat` 与老师教程一致：**不用 8002、不自动探测、不预先打开网页**，
> 只做「启动 → 出现 Uvicorn running on http://127.0.0.1:8000 → 保持窗口」。
> 上一轮那些一键启动/重启/改密钥程序已移到 `tools\_弃用的一键工具备份\`，不在主目录。

---

## 5. 环境说明（为什么这次不会再错）

- `.venv` 固定用 **Python 3.13.14**，`pydantic_core` 是匹配的 cp313 编译版 2.50.5。
- 桌面 `C:\Users\1\Desktop\python` 里的 **3.15.2 不要用来建 venv**；`python.bat` 已把 3.15 挡在外面。
- `requirements.txt` 已合并三份依赖；原版备份在 `tools\requirements_原版备份.txt`。
- `.env` 里 `USE_WORKSPACE_ENDPOINT=0`：该业务空间专属端点实测 403，走已验证可用的共享网关；
  `app\orange_api.py` 与 `app\voice.py` 对已知未开通的空间还有代码级硬兜底，
  即使这一行被删掉也不会再打回 403。
- `QWEN_MODEL=qwen-plus`（低延迟），避免思考型模型超时降级为 `offline-fallback`。
- **启动自愈已实测**：把 `.env` 整体覆盖成空模板后重启服务，`.env` 自动补回密钥、Workspace ID、
  `USE_WORKSPACE_ENDPOINT=0`、`QWEN_MODEL=qwen-plus`、`WORKFLOW_ENGINE=langgraph`，
  `/api/health` 六项依旧全绿。
