# 第四阶段：先跑通人机协同智能体的完整演示系统

**优先打开 `README_从零部署.md`**。该文档包含：Windows安装、离线闭环、千问Qwen API、LangGraph流程、浏览器语音、各模块交付与测试。

## Windows最短运行

```cmd
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

然后访问 `http://127.0.0.1:8000`，选择“演示案例01”，依次执行模拟检查、人工确认、模拟维修、三项模拟复检和报告下载。

**所有故障和测点均为DEMO_ONLY，不连接真实铁路设备。** 默认不需要API Key，不需要LangGraph也能完成全过程；后续按部署文档逐步接入。
