# 铁路信号人机协同主动诊断智能体 V0.3（带语音联调）

双击 `start_windows.bat`，打开 http://127.0.0.1:8002/ 使用智能体。首次部署执行 `setup_windows.bat`，脚本会安装本机录音依赖并下载离线中文模型。

**对比普通大模型与流程控制。** 在 `web/orange-voice.js` 顶部将 `DIALOGUE_MODE` 设为 `"plain"`（普通大模型）或 `"flow"`（橙色流程）。保存后刷新首页，会清空上一次对话并显示当前模式。两组使用同一个千问模型和相同的语音入口。普通模式直接向模型提交本轮问题和最近对话，使用简短中文口播提示；流程模式使用已有诊断规则和项目资料。比较时可分别输入相同的问题和观察值。下方的诊断追问示例用于流程模式。

1. 在同目录的 `.env` 中填写 `DASHSCOPE_API_KEY`，并按密钥地域填写 `DASHSCOPE_REGION`（北京为 `cn-beijing`，新加坡为 `ap-southeast-1`）。如使用业务空间专属域名，在 `DASHSCOPE_WORKSPACE_ID` 填写业务空间 ID。保存后刷新页面。对话、转写和播报默认使用 `qwen-plus`、`qwen3-asr-flash` 和 `qwen3-tts-flash`。
2. 点击“语音输入”，允许麦克风，说“转辙机启动故障”。停顿后，识别文字会填入发送框，可以修改。点击“发送”或按回车后，助手会显示并自动朗读回复正文。直接打字提问也会自动播报。流程图以外的问题交给千问结合本轮对话和项目实训资料回答。
3. 说“我已有拉阻力曲线”，再说“差不多三秒”。助手会复述曲线类型和时长。回答“对”后才给出阻力大、优先考虑中途卡阻的判断。若听错，可以说“刚才说错了，是五秒”，助手会用更正后的时长重新确认。图中的约 5 秒、约 4 秒、约 3 秒和 1 至 2 秒四条分支均已接入。

每段浏览器录音最多约 15 秒。“浏览器录音”可以手动结束并转写，也可以试听。内嵌页面无法访问麦克风时，点“本机麦克风录 5 秒”，从 Windows 默认输入设备采音。两种单次录音都会把转写放入输入框，核对后再发送。百炼转写不可用时，可使用本机离线中文识别。播报可在百炼不可用时使用已安装的 Windows 中文语音。

原有任务卡、模拟测量和复测演示可从 http://127.0.0.1:8002/demo 打开。以下历史语音联调说明对应旧版演示。

本版是在V0.2基础上加了：

1. 独立语音提问/语音检查结果双通道；
2. 浏览器语音输入和播报（零额外Key）；
3. 可选百炼Fun-ASR-Realtime的录音WAV识别；
4. 可选Qwen-Audio-3.1-TTS-Flash语音播报；
5. 结构化结果候选解析和必须人工确认；
6. 原有三种故障、LangGraph可选桥接、Qwen对话、复检和报告都保留。

运行入口：

```cmd
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

额外云端语音安装：

```cmd
.venv\Scripts\python.exe -m pip install -r requirements-voice.txt
```

LangGraph可选安装：

```cmd
.venv\Scripts\python.exe -m pip install -r requirements-langgraph.txt
```

**状态说明**：离线模拟11项自动化测试已通过。百炼ASR/TTS真实云端调用和LangGraph包安装/检查点恢复必须在学生电脑上验收，不能以mock测试替代真实云端运行。

原有`README_从零部署.md`是V0.2说明，保留仅供历史参考。V0.3语音功能请以`README_小白版_语音联调操作手册.md`为准。
