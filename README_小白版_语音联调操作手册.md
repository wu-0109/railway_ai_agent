# 铁路信号人机协同主动诊断智能体 V0.3——小白版全链路联调手册

> 本教程只用虚构教学案例，**不连接转辙机、继电器、真实测量端子或联锁控制系统**。专业诊断算法和结构化电路知识库仍由另一团队开发。本版只验证软件串联、语音交互、人工确认与模拟闭环。
>
> 本V0.3实际包含：Web网页、模拟知识库/动态选测、SQLite会话、可选Qwen对话、可选LangGraph、浏览器语音、云端ASR/TTS适配、任务口述解析、人工确认、模拟维修/复检/报告。云端服务调用需要自己的API Key，**本交付环境未实测真实云端**。

## 0. 推荐的技术架构及步骤顺序

```text
学生/检修人员（电脑网页、耳麦）
   ├─ 任务卡、手工反馈
   ├─ 语音提问 -> [ASR] -> 修改文字 -> 确认后发送 [Qwen文字解释] -> [TTS] -> 播报
   └─ 语音检查结果 -> [ASR] -> 人工修正 -> 规则解析候选 -> 核对任务卡 -> 勾选确认 -> 提交
                                      |
                                      v
                   FastAPI / LangGraph (可选工作流)
                                      |
                        模拟知识库 + 动态选测
                                      |
                           SQLite会话/历史
                                      |
                         人工确认->修复->复检
```

**严格分层**：ASR只转写文字，LLM只回答、解释，动态选测由专业算法引擎计算，状态更新必须通过有权限的业务接口。语音不能直接下发设备控制。当前浏览器语音播报和ASR的效果依赖浏览器、操作系统、网络；语音失败不能中断文字任务卡。

## 1. 五个阶段不要跳顺序

1. **阶段A 无密钥离线流程**：默认网页→模拟任务卡→人工结果→选测→人工确认→模拟复检→报告。通过后再进入B。
2. **阶段B 只开大模型**：配置Qwen API Key→问“为什么选这项？”→看到回复来源`qwen-api`。失败返回`offline-fallback`，不要误判为成功。
3. **阶段C 浏览器语音（最快）**：麦克风→浏览器Web Speech识别→文字显示、人工修改→对话。浏览器SpeechSynthesis朗读任务或AI答复。
4. **阶段D 云端语音**：安装DashScope SDK→配置相同地域的Workspace ID、API Key→录音WAV上传→Fun-ASR识别→人工核对；Qwen-Audio-TTS回传MP3。
5. **阶段E 真LangGraph**：安装依赖并切换`WORKFLOW_ENGINE=langgraph`，用新会话验证`interrupt/resume`。这部分依赖在交付环境未能完成实际LangGraph安装验收，需要学生本机测试。

**建议先做A+C，再B+D，最后E。** 拿到API Key以后也不要一口气打开所有功能。

## 2. 第一天：安装与启动（Windows 10/11）

### 2.1 软件
- Python 3.11或更高版本的受支持版本；安装时选`Add Python to PATH`。
- Microsoft Edge或Google Chrome。
- 带麦克风的USB耳麦（优先近讲）。
- 可选：VS Code（用于打开Python/HTML）和Postman（API调试）。

### 2.2 解压并运行
将整个ZIP解压到：`D:\railway_agent_voice\`。该文件夹有`app`、`web`、`tests`、`requirements*.txt`等内容。**不要**直接在ZIP内部运行。

资源管理器进入这个目录，在顶部地址栏键入`cmd`并回车。在弹出的窗口输入：

```cmd
python --version
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

保持命令窗口打开，浏览器打开：`http://127.0.0.1:8000`。看到网页，证明FastAPI与静态页面已启动。

**快速健康检查**：打开`http://127.0.0.1:8000/api/health`，应包含`ok:true`、`no_real_hardware:true`、`workflow_engine:local`、`voice_cloud_configured:false`（尚未配置云端时）。

### 2.3 第一条完整流程（此时完全不用模型API）

1. 在网页左上选“演示案例01”，点击“开始新的诊断”。
2. 页面中间出现第1轮任务`T_MID`，左侧出现三个虚构候选故障。
3. 点击“运行模拟器检查”。案例01将返回`abnormal`，下一项改为`T_SOURCE`。
4. 再点一次“运行模拟器检查”，返回`normal`，只剩`H_A`。
5. 按页面提示做“人工确认”→“模拟维修记录”→三项模拟复检（R1、R2、R3）→“生成诊断报告”。
6. 换案例02、03测试，不同反馈应产生不同的任务路径。请学生记录每轮`test_id`、反馈与剩余候选。

**特别提醒**：网页“运行模拟器检查”读取的是虚构隐藏真值，**只用于功能演示**，没有读取真实转辙机任何信息。

## 3. 第二天：接入Qwen文字大模型（可选，需要网络）

### 3.1 获取密钥
1. 访问阿里云百炼控制台并登录。
2. 选择服务地域：建议学校在中国大陆测试时先尝试华北2（北京），以学校实际账号与网络为准。
3. 进入模型服务/密钥管理，创建或获取对应地域的API Key。
4. 在业务空间中查找Workspace ID（后续云端ASR/TTS必须用到）。
5. **API Key和Workspace ID都保存在后端 `.env`，绝不能填写到网页代码或在PPT截图中公开。**

**注意地域不能混用**：北京`cn-beijing`、新加坡`ap-southeast-1`的Key、Workspace及API接入域名是不同配置。

### 3.2 编辑环境变量
在根目录执行：

```cmd
copy .env.example .env
notepad .env
```

文字LLM部分填写示例（替换为本人真实值，不含引号）：

```ini
DASHSCOPE_API_KEY=sk-你自己的真实密钥
QWEN_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
QWEN_MODEL=qwen3.5-plus
WORKFLOW_ENGINE=local
VOICE_PROVIDER=browser
```

本例为北京地域旧兼容域名。正式部署推荐根据百炼账号选Workspace专属域名，且必须保持地域一致。

### 3.3 运行验证
按`Ctrl+C`停止原服务，重新运行步骤2.2的最后一行。新建会话，输入：

`为什么优先选择T_MID？`

如果回应来源为`qwen-api`，说明真实文本接口调用成功；如果显示`offline-fallback`，只是离线备用解释，需检查Key、地域、余额、网络、模型开通等。

**不要让LLM调用真实联锁或生成未经批准的电气测量动作。** 当前LLM只有聊天解释权限，没有改写`DemoAdapter`或审批测试卡权限。

## 4. 第三天：浏览器语音（零额外SDK）

### 4.1 连接麦克风
把USB耳麦插入电脑，Windows设置→系统→声音→输入，选择实际麦克风，观察系统输入音量是否随说话变化。

浏览器打开 `http://127.0.0.1:8000`，在右侧“语音人机协同”选：

`① 浏览器语音（先跑通，无需Key）`

点击`🎙 口述提问`，在弹出权限时选择“允许麦克风”。对着耳麦说：

“为什么选择这项检查？”

识别完以后，转写内容应自动填入右上方的**聊天输入框**。学生**检查文字后手动点发送**；系统进行文本解释。如果浏览器支持语音识别，此步可用；不支持时提示明确错误，可改用文字。

### 4.2 语音播报
点击右侧：

- `🔊 播报当前任务`：把系统已有批准的模拟任务卡简述读出来；
- `🔊 播报AI回复`：把上一条AI回答读出来；
- 选`AI回答后自动语音播报`：发送文本后自动朗读模型回复。

浏览器内置SpeechSynthesis的中文声音由操作系统安装的语音包决定。出现“无声音”，要检查电脑输出设备、浏览器静音、音量及系统中文语音支持。

### 4.3 重点：口述测量结果与普通聊天是两条不同通道

新建案例01，在第一轮T_MID任务显示时，点击：

`🎙 口述测量结果`

说：`中段模拟检查异常`。

语音文字会进入**语音转写文字（可手动纠正）**文本框，而不是直接进入数据库。

接着点击：`解析为检查反馈（不会直接提交）`。

页面应显示识别候选`abnormal`，并把中间任务卡的反馈选项选为“异常”，但勾选框仍是**未选中**的。

学生必须做四次确认：

1. 核对语音转写文字，如把“异常”错识别为“正常”须手动修改；
2. 核对正在执行的模拟`test_id`仍为`T_MID`；
3. 核对中间任务卡的下拉结果为“异常”；
4. 勾选“确认提交”，再点击“确认提交本轮结果”。

这时SQLite才记录本轮反馈，系统开始下一轮选测。

**非常关键**：口述“如果这个点正常，下一步怎么办？”必须被识别为问题，不能自动写入正常结果；“我还没有测”应是`unknown`，不能算正常；“正常但又有异常”应要求人工重述，不应替人做判断。

### 4.4 浏览器语音不工作怎么办？
- `not-allowed`：浏览器麦克风权限被禁用。打开地址栏权限图标或网站设置，允许麦克风。
- `no-speech`：未检测到人声。检查Windows音频输入设备，靠近麦克风说话。
- `network`：浏览器的语音识别服务不可用。换云端模式或用键盘输入，不能保证所有Edge/Chrome都支持本地离线识别。
- 浏览器完全不支持：继续使用文字，不影响故障流程；后续用Fun-ASR云端方式。

## 5. 第四天：正式云端语音ASR + TTS（核心）

### 5.1 云端原型的实际语音链路

```text
网页 → 点击“口述测量结果”
    → 浏览器请求麦克风 → 记录PCM声音
    → 点击“结束录音” → 转换为16 kHz/单声道/16位WAV
    → POST /api/voice/asr (multipart/form-data)
    → FastAPI检查采样率/声道/时长/格式
    → DashScope SDK recognise_file（SDK实际名称：recognize_file）
    → Fun-ASR-Realtime 返回识别文本
    → 显示转写文字，等待人工修改核对
    → POST /api/cases/{id}/voice/parse（保守解析，**不写入证据**）
    → 任务卡确认后POST /api/cases/{id}/observation
    → 诊断内核更新 → 返回下一任务

AI解释或任务卡文字
    → POST /api/voice/tts
    → DashScope client.audio.tts.synthesize()
    → MP3传至浏览器，Audio播放
```

**本V0.3使用“完整录音→一次性文件识别”的简化实现**，以缩小调试范围。Fun-ASR-Realtime模型虽支持实时流式ASR，但本版**没有实现浏览器到云服务的边说边显示字幕**，不要在展示中把这两种能力混淆。

### 5.2 安装语音SDK

先停止FastAPI服务，然后执行：

```cmd
.venv\Scripts\python.exe -m pip install -r requirements-voice.txt
```

这个文件会安装DashScope SDK及基本依赖，前端无需安装任何录音SDK。验证是否安装成功：

```cmd
.venv\Scripts\python.exe -c "import dashscope; print('DashScope SDK OK')"
```

如提示找不到模块，检查是否用了`.venv`对应的Python，而不是另一个已安装Python。

### 5.3 配置`.env`的云端语音设置

```ini
DASHSCOPE_API_KEY=sk-你自己的密钥
DASHSCOPE_REGION=cn-beijing
DASHSCOPE_WORKSPACE_ID=在百炼业务空间页面复制的真实ID
ASR_MODEL=fun-asr-realtime
TTS_MODEL=qwen-audio-3.1-tts-flash
TTS_VOICE=longanhuan_v3.1
VOICE_PROVIDER=cloud
```

要注意：浏览器UI是否选择“云端”，由界面右侧的选择框控制；`.env`只是后端配置，并不自动切换前端选择项。API Key、地域和Workspace ID必须属于同一百炼服务地域。

`longanhuan_v3.1`是该模型支持的中文音色之一；如果改用其他音色，必须参照当前Qwen-Audio-TTS音色列表核对，不可以跨模型混用。

### 5.4 启动后先检查健康接口

重新启动服务并查看：

`http://127.0.0.1:8000/api/health`

应能看到`voice_cloud_configured:true`。**这只说明Key和Workspace配置不为空，不证明云端服务能够成功识别或播报。**

### 5.5 第一次实际ASR测试

1. 首页创建“演示案例01”。
2. 右侧“语音人机协同”切换为 `② 百炼Fun-ASR＋Qwen TTS（需要Key）`。
3. 点击 `🎙 口述提问` 开始录音；页面显示“录音中”。
4. 说：“为什么选择这个模拟检查？”
5. 再次点击同一个按钮结束；等待提示“云端ASR识别中”。
6. 页面聊天输入框自动出现识别的文字。核对后手动点发送，看到`qwen-api`或离线解释来源。
7. 首次测试请记录**原语音内容、ASR结果、是否需要修正、时延、错误码**。

此版录音时长上限15秒，必须是16 kHz、单声道、16位PCM WAV。网页前端自动做重采样转换，后端再次严格检查。如果失败显示`400`一般是音频格式或时长，显示`503`一般是API配置缺失，显示`502`一般是ASR云端鉴权/地域/调用错误。

### 5.6 第一次实际TTS测试

1. 在有当前任务卡时点击 `🔊 播报当前任务`。
2. 页面通过`POST /api/voice/tts`生成MP3并播放。
3. 再向AI输入一句问题，成功返回后点击`🔊 播报AI回复`，确认实际返回语音而不是浏览器本地声音。
4. 若TTS失败，检查音色`longanhuan_v3.1`是否与模型`qwen-audio-3.1-tts-flash`相匹配；检查Key、工作空间、网络、余额。

**提示**：浏览器对MP3自动播放有用户交互限制。本项目使用真实按钮点击来触发播放；如果勾选“自动播报”，某些浏览器仍可能要求再次交互才能播放。

### 5.7 云端“语音测量反馈”的整条链路

创建新的“演示案例01”，在第一项`T_MID`任务出现后：

1. 点击`🎙 口述测量结果`开始录音；
2. 说“模拟中段检查结果异常”；
3. 点击结束录音；
4. 云端ASR返回文字，填写到右侧`语音转写文字`框；
5. 点击“解析为检查反馈”；
6. 系统判断为`abnormal`，并将**当前**任务卡的结果框更新为“异常”，**不会勾选确认**；
7. 人工核对文字、任务编号、结果值，最后勾选并点击“确认提交本轮结果”；
8. 左侧显示剩余故障候选变化，下一项任务自动出现；
9. 点击`🔊 播报当前任务`，继续下一轮。

若转写为“如果是正常，怎么办”则不能被当作实际正常测量；若文字“2DQJ没吸起”但当前模拟任务只接受`normal/abnormal/unknown`，需要重新明确本轮检查结论，不能擅自把继电器状态映射为测试卡结果。

### 5.8 查看FastAPI的接口文档

浏览器打开：`http://127.0.0.1:8000/docs`。

本次新增三项：
- `POST /api/voice/asr`：文件上传（multipart，字段名`audio`）；返回ASR文本。
- `POST /api/voice/tts`：输入`{"text":"..."}`；返回`audio/mpeg`，不可按JSON解释。
- `POST /api/cases/{sid}/voice/parse`：输入`{"text":"中段检查异常"}`；仅返回候选意图与建议结果，**不会写入诊断库**。

注意：`/api/cases/{sid}/observation`才是当前演示系统写入正式模拟测量记录的入口，需要`confirmed:true`，且`test_id`必须等于当前任务。

## 6. 第五天：真LangGraph（在前三阶段通过后才启用）

Stop后安装：

```cmd
.venv\Scripts\python.exe -m pip install -r requirements-langgraph.txt
```

修改`.env`：`WORKFLOW_ENGINE=langgraph`，重启后访问`/api/health`，确认`workflow_engine`确实是`langgraph`，并且`langgraph_error`为空。

**必须新建诊断会话**。流程：创建案例→任务卡出现（LangGraph中断等待）→人工点击确认提交→`Command(resume=...)`恢复→再次选测→直到人工确认。

如果健康接口显示`workflow_engine:local`并有`langgraph_error`，说明安装或实例化失败。不能把降级本地模式当成LangGraph成功运行；请先完成离线主流程，再检查版本与检查点存储。

本V0.3尚未在交付环境安装LangGraph执行真实`interrupt/resume`测试；`app/graph_bridge.py`沿用上一版的可选适配，需学生本机单独验收。

## 7. 第六天：完整测试与录制演示

建议每个学生都跑一遍以下场景并在录像里标注“教学模拟数据”。

**标准流程**：案例01；语音问原因；朗读任务；语音反馈`abnormal`；确认提交；下一轮语音反馈`normal`；确认；人工选择H_A；模拟维修；复检R1/R2/R3；生成Markdown报告。

**分支流程**：案例02第一轮T_MID反馈`normal`，直接进入人工确认阶段。

**异常流程**：第一轮语音说“我还没测”，解析为`unknown`但不会更新数据库，确认之后才将该任务标为无法确认；或说“如果正常怎么办”，解析为`question`，不得改变故障候选。

**云端故障降级**：关闭Key/断网后测试LLM解释能否回退；云端ASR/TTS报错时，手动输入和浏览器语音是否可继续。

## 8. 最常见报错速查

| 现象 | 可能原因 | 具体排查 |
|---|---|---|
| `ModuleNotFoundError: fastapi` | 未正确安装基础依赖 | 用`.venv\Scripts\python.exe -m pip install -r requirements.txt` |
| `ModuleNotFoundError: dashscope` | 未安装云端语音SDK | 安装`requirements-voice.txt`并用同一个`.venv`运行 |
| `WinError 10048`/端口占用 | 8000端口被别的程序使用 | 关闭原CMD服务或换到8001端口并用对应网址 |
| `navigator.mediaDevices`不可用 | 非HTTPS且非localhost，或无权限 | 本机使用`127.0.0.1`；其他设备接入须配置HTTPS |
| 浏览器`not-allowed` | 麦克风权限拒绝 | 网站设置→麦克风→允许，检查Windows隐私权限 |
| ASR 400 | 非16k PCM WAV/时长错误 | 使用新版网页录音按钮，不上传MP3伪装成WAV |
| ASR 503 | `DASHSCOPE_API_KEY`或`DASHSCOPE_WORKSPACE_ID`为空 | 配置`.env`并重启服务 |
| ASR 502 | API地域/Workspace/模型/网络等错误 | 看服务端日志、控制台开通情况，重新选择地域 |
| TTS 502 | 音色模型不匹配或云端失败 | 核查`TTS_MODEL/TTS_VOICE`及官方音色清单 |
| 提问无回复或`offline-fallback` | LLM调用失败、Key/网络/配额问题 | 核对`QWEN_BASE_URL`和调用地域；不要当作云端成功 |
| LangGraph显示`local` | 没安装或初始化异常 | 查看`/api/health.langgraph_error` |
| 手机/平板访问电脑的`127.0.0.1`失败 | 127.0.0.1代表自己的设备 | 要通过电脑的局域网IP；麦克风要求受信任HTTPS上下文 |
| 中文术语识别错误 | 专业热词未配置、设备噪声 | 先修正文字后提交；云端生产版再增加vocabulary_id热词库 |

## 9. 进阶：如何升级为真正流式语音而不是一次性录音？

当前V0.3使用按键录音+文件识别，足够完整演示“语言→智能体→任务卡→人工反馈”。第二版若追求更自然体验，再按以下顺序做：

1. 浏览器使用`AudioWorklet`代替已弃用的`ScriptProcessorNode`，按约100ms切片16k PCM发送本地WebSocket；
2. FastAPI创建WebSocket，验证会话和操作员身份，向DashScope创建`client.audio.asr.recognize`会话；
3. 服务端和模型异步/并发发送音频和接收`events()`，前端先展示`sentence_end=false`的临时字幕；
4. 只有`sentence_end=true`的最终句子进入语义解析；
5. 继续坚持“正式测量事实必须人工二次确认”。

官方实时语音SDK建议每包约100ms，且音频和事件的发送接收需要并发。先把V0.3可靠性验证完成，避免在第一周同时处理WebSocket、音频格式和业务状态多重问题。

## 10. 接口交接：两个团队只在这一处对接

当前模拟知识/选测在`app/engine.py → DemoAdapter`：

```text
DemoAdapter.initial_beliefs()
DemoAdapter.rank()
DemoAdapter.next_test()
DemoAdapter.update_beliefs()
```

铁道信号团队交付后由开发者新增`ExternalEngineAdapter`或`ReviewedAdapter`，返回一致的`fault_id, test_id, task_card, candidate_faults, diagnosis_status, evidence_ref, knowledge_version`。**不得要求语音团队修改真实端子逻辑，也不得让LLM自由生成实际测量卡。**

前端、语音处理、Qwen对话和LangGraph会话保持不变；真正要替换的只有经审核的专业诊断服务和安全测试卡接口。

## 11. 交付验收清单（建议打印）

- [ ] 电脑本机`127.0.0.1:8000`能打开网页并创建模拟会话。
- [ ] 三种虚构故障都能跑通人工确认、模拟修复和复检。
- [ ] `python -m pytest tests -q`通过（当前交付在本地离线+mock SDK状态已通过11项）。
- [ ] 语音提问只进入聊天，语音反馈只进入候选解析，不交叉。
- [ ] 语音识别文字在页面可修改，按任务卡确认之前数据库未增加结果。
- [ ] “如果正常”“没测”“正常但异常”等不会被当成正常反馈。
- [ ] Qwen调用成功时显示`qwen-api`，失败时`offline-fallback`。
- [ ] 云端ASR成功返回有意义的中文文本；失败时记录错误码。
- [ ] 云端TTS确实播放返回的MP3，不只是浏览器语音包。
- [ ] 任务卡更新后，旧语音识别结果不能自动写入新一轮任务。
- [ ] LangGraph模式如已启用，`/api/health`明确显示`langgraph`，并做中断/恢复验收。
- [ ] 会话历史可追溯，最终报告可下载。
- [ ] 未接入380V电气回路或真实联锁控制，不宣称模拟结果已验证真实设备。

## 官方资料（截至2026-11）

- Fun-ASR-Realtime Python SDK：https://help.aliyun.com/zh/model-studio/fun-asr-realtime-python-sdk
- Qwen-Audio-TTS Python SDK：https://help.aliyun.com/zh/model-studio/qwen-audio-tts-python-sdk
- Qwen-Audio-TTS音色列表：https://help.aliyun.com/zh/model-studio/qwen-audio-tts-voice-list
- 百炼地域：https://help.aliyun.com/zh/model-studio/regions
- OpenAI兼容Chat：https://help.aliyun.com/zh/model-studio/qwen-api-via-openai-chat-completions
- LangGraph：https://docs.langchain.com/oss/python/langgraph/interrupts
