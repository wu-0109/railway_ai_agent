import json

from fastapi.testclient import TestClient

from app import orange_api
from app.main import app


def test_default_page_and_legacy_demo():
    with TestClient(app) as client:
        home = client.get("/").text
        assert "/static/orange-voice.js" in home
        assert "语音转文字" in home and 'id="orangePlayer"' in home
        assert 'id="orangeReplay"' not in home
        assert "当前AI任务卡" not in home
        assert 'type="password"' not in home
        assert "/static/voice.js" in client.get("/demo").text


def test_confirmation_and_correction(monkeypatch):
    client = TestClient(app, headers={"x-dialogue-client": "voice-page"})
    state = {}
    history = []

    def ask(text, **extracted):
        nonlocal state
        decision = {
            "intent": "report", "lamp": "unknown", "source": "unknown",
            "seconds": "unknown", "outside_curve": False, **extracted,
        }

        async def complete(url, payload, service):
            assert url == orange_api.CHAT
            assert payload["messages"][1:-1] == history
            assert json.loads(payload["messages"][-1]["content"])["本轮用户原话"] == text
            return {"choices": [{"message": {"content": json.dumps(decision)}}]}

        monkeypatch.setattr(orange_api, "cloud", complete)
        response = client.post("/api/orange/chat", json={"text": text, "state": state, "history": history})
        assert response.status_code == 200, response.text
        state = response.json()["state"]
        answer = response.json()["answer"]
        history.extend([{"role": "user", "content": text}, {"role": "assistant", "content": answer}])
        return answer

    assert "启动电路故障" in ask("灯无表示，可能是哪里的问题？", lamp="absent")
    assert "这个时长对应" in ask("五秒", seconds="5")
    assert "对吗" in ask("已有的拉阻力曲线", source="resistance")
    assert state["result"] == "none"
    assert "请明确" in ask("可能吧", intent="confirm")
    assert state["result"] == "none"
    assert "约3秒" in ask("我看错了，其实是三秒", seconds="3")
    assert state["result"] == "none"
    assert "阻力大" in ask("嗯，对。", intent="confirm")
    assert state["result"] == "jam"


def test_gap_outside_and_reject():
    from app.orange_dialogue import Record, Understanding, respond

    def step(state, text, **extracted):
        decision = {
            "intent": "report", "lamp": "unknown", "source": "unknown",
            "seconds": "unknown", "outside_curve": False, **extracted,
        }
        return respond(state, Understanding(**decision), "", text)

    state, _ = step(Record(), "无表示", lamp="absent")
    start_state, _ = step(state, "启动曲线五秒", source="start", seconds="5")
    assert start_state.result == "none" and start_state.ask == "curve"
    outside_state, answer = step(state, "回扳曲线六秒", source="return", seconds="other")
    assert outside_state.result == "outside" and "橙色分支" in answer
    state, _ = step(state, "回扳曲线约五秒", source="return", seconds="5")
    rejected, _ = step(state, "不对", intent="reject")
    assert rejected.result == "none" and rejected.seconds == "unknown"
    assert step(rejected, "对", intent="confirm")[0].result == "none"
    state, answer = step(state, "没错", intent="confirm")
    assert state.result == "gap" and "缺口自动监测系统" in answer

    for seconds, result, expected in (
        ("4", "lock", ("不锁闭", "斥离轨不到位")),
        ("1-2", "unlock", ("不解锁", "钩头下落过程")),
    ):
        pending, question = step(state, "更正回扳时长", seconds=seconds)
        assert pending.result == "none" and "对吗" in question
        confirmed, answer = step(pending, "对", intent="confirm")
        assert confirmed.result == result
        assert all(term in answer for term in expected)


def test_same_question_plain_and_flow(monkeypatch):
    client = TestClient(app, headers={"x-dialogue-client": "voice-page"})
    history = [{"role": "user", "content": "你好"}, {"role": "assistant", "content": "你好。"}]
    turn = {"text": "你是谁？", "state": {}, "history": history}
    calls = []

    async def complete(path, payload, service):
        calls.append(payload)
        assert payload["messages"][1:] == history + [{"role": "user", "content": turn["text"]}]
        assert "项目记忆" not in payload["messages"][0]["content"]
        assert "response_format" not in payload
        return {"choices": [{"message": {"content": "普通模型直接生成的回答"}}]}

    monkeypatch.setattr(orange_api, "cloud", complete)
    plain = client.post("/api/orange/chat", json={**turn, "mode": "plain"}).json()
    flow = client.post("/api/orange/chat", json={**turn, "mode": "flow"}).json()
    assert plain["answer"] == "普通模型直接生成的回答" and plain["state"] == {}
    assert flow["answer"] == "我是铁道信号故障诊断智能体。"
    assert len(calls) == 1 and calls[0]["model"] == plain["model"] == flow["model"]


def test_cloud_key_is_server_side(monkeypatch):
    monkeypatch.setattr(orange_api, "ENV_FILE", orange_api.ENV_FILE.with_name(".nonexistent-test-env"))
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    client = TestClient(app, headers={"x-dialogue-client": "voice-page", "x-bailian-key": "ignored"})
    response = client.post("/api/orange/chat", json={"text":"无表示","state":{},"history":[]})
    assert response.status_code == 503 and ".env" in response.json()["detail"]
    monkeypatch.setenv("DASHSCOPE_REGION", "ap-southeast-1")
    monkeypatch.setenv("DASHSCOPE_WORKSPACE_ID", "llm-demo")
    assert orange_api.cloud_host() == "llm-demo.ap-southeast-1.maas.aliyuncs.com"


def test_identity_routing_and_project_memory(monkeypatch):
    client = TestClient(app, headers={"x-dialogue-client": "voice-page"})
    calls = []

    async def complete(path, payload, service):
        calls.append(service)
        if len(calls) == 1:
            data = {"intent": "unrelated", "lamp": "unknown", "source": "unknown", "seconds": "unknown", "outside_curve": False}
            text = json.dumps(data)
        else:
            assert "学校实训平台说明书" in payload["messages"][0]["content"]
            assert payload["messages"][1]["content"] == "之前提到了 ZDJ9。"
            text = "项目实训说明书介绍了 ZDJ9 转辙机。"
        return {"choices":[{"message":{"content":text}}]}

    monkeypatch.setattr(orange_api, "cloud", complete)
    first = client.post("/api/orange/chat", json={"text":"你是谁？","state":{},"history":[]}).json()
    assert first["answer"] == "我是铁道信号故障诊断智能体。"
    assert first["state"]["ask"] == "welcome"
    topic = client.post("/api/orange/chat", json={"text":"转辙机启动故障","state":first["state"],"history":[]}).json()
    assert topic["answer"] == "五线制道岔启动时，表示灯是什么状态？"
    assert topic["state"]["ask"] == "lamp"
    result = client.post("/api/orange/chat", json={"text":"实训说明书介绍了哪种转辙机？","state":topic["state"],"history":[{"role":"assistant","content":"之前提到了 ZDJ9。"}]}).json()
    assert "ZDJ9" in result["answer"] and result["state"] == topic["state"]
    assert calls == ["千问对话","千问知识问答"]
