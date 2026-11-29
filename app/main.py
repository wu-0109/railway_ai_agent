"""教学项目运行服务：任务卡+多轮测量+可选Qwen对话+语音浏览器入口。
不连接实际铁路设备；不能作为生产运维系统。
"""
import json
import os
import uuid
from datetime import datetime
from pathlib import Path
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .engine import (DemoAdapter, new_case, apply_observation, confirm_fault,
                     record_repair, apply_retest)
from .store import get_case, put_case, update_case, init_db
from .llm import explain
from .voice import cloud_ready, asr_wav, tts_audio, validate_wav, parse_measurement_text
from .orange_api import router as orange_router
from .env_guard import ensure_env
from dotenv import load_dotenv

ROOT=Path(__file__).resolve().parent.parent
# 每次启动都先自愈 .env：被模板覆盖、密钥被删、开关丢失都能自动补齐，
# 保证「每一次重启后都是好的」，不需要再手动重配一遍。
ensure_env()
# 清掉进程里残留的空值，否则 load_dotenv(override=False) 会以为变量已存在而不加载。
for _name in ("DASHSCOPE_API_KEY","DASHSCOPE_WORKSPACE_ID","DASHSCOPE_REGION",
              "USE_WORKSPACE_ENDPOINT","QWEN_MODEL","WORKFLOW_ENGINE"):
    if not os.environ.get(_name, "").strip():
        os.environ.pop(_name, None)
load_dotenv(ROOT / ".env", override=False)
ADAPTER=DemoAdapter()
init_db()
app=FastAPI(title='铁路信号人机协同主动诊断智能体·完整联调MVP',version='0.2')
app.mount('/static',StaticFiles(directory=str(ROOT/'web')),name='static')
app.include_router(orange_router)

@app.middleware("http")
async def no_cache_static(request, call_next):
    """改 orange-voice.js 第 4 行后只需刷新页面，不重启服务也能立刻生效。"""
    response = await call_next(request)
    if request.url.path.startswith("/static/") or request.url.path in ("/", "/demo"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response

@app.get('/favicon.ico', include_in_schema=False)
def favicon():
    """浏览器会自动请求 /favicon.ico；用 204 代替 404，避免演示日志里出现红色报错。"""
    return Response(status_code=204)


WORKFLOW_REQUESTED = os.getenv('WORKFLOW_ENGINE','local').lower()=='langgraph'
FLOW=None
FLOW_ERROR=None
if WORKFLOW_REQUESTED:
    try:
        from .graph_bridge import WorkflowBridge
        FLOW=WorkflowBridge(ADAPTER)
    except Exception as exc:
        FLOW_ERROR=f'{type(exc).__name__}: {exc}'


def visible(state):
    """从不把教师隐藏真值或预测矩阵发到前端/LLM。"""
    result=dict(state)
    result['fault_labels']={k:v['name'] for k,v in ADAPTER.faults.items()}
    result['retest_cards']=list(ADAPTER.retests.values())
    return result


def require(sid):
    try:return get_case(sid)
    except KeyError:raise HTTPException(404,'诊断会话不存在')


def run_update(sid, fn):
    try:return visible(update_case(sid,fn))
    except KeyError:raise HTTPException(404,'诊断会话不存在')
    except ValueError as e:raise HTTPException(400,str(e))


class StartRequest(BaseModel):
    scenario_id:str='scenario-01'

class Observation(BaseModel):
    test_id:str
    result:str
    operator:str=Field(default='student01',min_length=1,max_length=30)
    confirmed:bool=False

class FaultConfirm(BaseModel):
    fault_id:str
    operator:str=Field(default='teacher01',min_length=1,max_length=30)
    confirmed:bool=False

class Repair(BaseModel):
    operator:str=Field(default='student04',min_length=1,max_length=30)
    note:str=Field(min_length=2,max_length=300)
    confirmed:bool=False

class Retest(BaseModel):
    test_id:str
    result:str
    operator:str=Field(default='student04',min_length=1,max_length=30)
    confirmed:bool=False

class Message(BaseModel):
    text:str=Field(min_length=1,max_length=1000)


@app.get('/')
def index():
    return FileResponse(ROOT/'web'/'orange.html')

@app.get('/demo')
def demo_index():
    return FileResponse(ROOT/'web'/'index.html')

@app.get('/api/health')
def health():
    return {'ok':True,'mode':'DEMO_ONLY','workflow_engine': 'langgraph' if FLOW else 'local',
            'langgraph_requested': WORKFLOW_REQUESTED,'langgraph_error':FLOW_ERROR,
            'llm_mode':'qwen-api' if os.getenv('DASHSCOPE_API_KEY') else 'offline-rule',
            'voice_cloud_configured':cloud_ready(),
            'voice_modes':['browser','cloud'],
            'no_real_hardware':True,
            'warning':'模拟数据；不具备实际电气测量/联锁操作功能'}

@app.get('/api/scenarios')
def scenarios():
    return [{'id':s['id'],'label':s['label']} for s in ADAPTER.data['scenarios']]

class VoiceText(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


@app.post('/api/voice/asr')
async def voice_asr(audio: UploadFile = File(...)):
    # Bounded read; local file temp is removed immediately after ASR call.
    binary = await audio.read(1_500_001)
    try:
        duration = validate_wav(binary)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    if not cloud_ready():
        raise HTTPException(503, '尚未配置百炼语音API，请改用浏览器语音或手动输入')
    try:
        transcript = asr_wav(binary)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(502, f'ASR识别失败：{exc}')
    except Exception as exc:
        # Do not leak API credentials or internal tracebacks in client errors.
        raise HTTPException(502, f'ASR云端调用失败：{type(exc).__name__}；请查看服务端日志')
    return {'text': transcript, 'seconds': round(duration, 2), 'source': 'fun-asr-realtime',
            'auto_submitted_to_diagnosis': False}


@app.post('/api/voice/tts')
def voice_tts(body: VoiceText):
    if not cloud_ready():
        raise HTTPException(503, '尚未配置百炼语音API，请改用浏览器语音播报')
    try:
        audio = tts_audio(body.text)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:
        raise HTTPException(502, f'TTS云端调用失败：{type(exc).__name__}；请查看服务端日志')
    return Response(content=audio,media_type='audio/mpeg',headers={'Cache-Control':'no-store'})


@app.post('/api/cases/{sid}/voice/parse')
def voice_parse(sid:str,body:VoiceText):
    # Parse only; never mutate diagnostic case, irrespective of LLM/ASR output.
    case=require(sid)
    result=parse_measurement_text(body.text,case.get('pending_task'))
    return {'raw_text':body.text, 'pending_test_id':case['pending_task']['id'] if case.get('pending_task') else None,
            'case_status':case['status'], **result,
            'auto_submitted_to_diagnosis':False}


@app.post('/api/cases')
def create_case(body:StartRequest):
    if body.scenario_id not in ADAPTER.scenarios:
        raise HTTPException(400,'无效演示案例')
    cid=uuid.uuid4().hex[:16]
    state=new_case(ADAPTER,cid,body.scenario_id)
    state['created_at']=datetime.now().isoformat(timespec='seconds')
    put_case(state)
    if FLOW:
        try: FLOW.start(cid)
        except Exception as exc:
            # A graph startup failure should not pretend that it worked.
            raise HTTPException(500,f'LangGraph流程未启动：{type(exc).__name__}：{exc}')
    return visible(state)

@app.get('/api/cases/{sid}')
def case_get(sid:str):
    return visible(require(sid))

@app.post('/api/cases/{sid}/observation')
def observation(sid:str,body:Observation):
    old=require(sid)
    if not body.confirmed:raise HTTPException(400,'请先勾选或确认本次结果')
    if old['status']!='WAITING_MEASUREMENT' or not old['pending_task'] or body.test_id!=old['pending_task']['id']:
        raise HTTPException(409,'当前任务已变更，拒绝提交旧结果')
    payload={'test_id':body.test_id,'result':body.result,'operator':body.operator,'source':'manual'}
    if FLOW:
        try:FLOW.submit(sid,payload)
        except Exception as exc:raise HTTPException(400,f'LangGraph提交失败：{exc}')
        return visible(require(sid))
    return run_update(sid, lambda s:apply_observation(ADAPTER,s,**payload))

@app.post('/api/cases/{sid}/simulate')
def simulate(sid:str):
    old=require(sid)
    if old['status']!='WAITING_MEASUREMENT' or not old['pending_task']:
        raise HTTPException(409,'当前无模拟待办检查')
    tid=old['pending_task']['id']
    result=ADAPTER.simulate_measurement(old['scenario_id'],tid)
    payload={'test_id':tid,'result':result,'operator':'demo_examiner','source':'simulator'}
    if FLOW:
        try:FLOW.submit(sid,payload)
        except Exception as exc:raise HTTPException(400,f'LangGraph模拟检查失败：{exc}')
        return visible(require(sid))
    return run_update(sid,lambda s:apply_observation(ADAPTER,s,**payload))

@app.post('/api/cases/{sid}/confirm')
def confirm(sid:str,body:FaultConfirm):
    if not body.confirmed:raise HTTPException(400,'必须由人员明确确认')
    return run_update(sid,lambda s:confirm_fault(ADAPTER,s,body.fault_id,body.operator))

@app.post('/api/cases/{sid}/repair')
def repair(sid:str,body:Repair):
    if not body.confirmed:raise HTTPException(400,'必须人工确认模拟修复记录')
    return run_update(sid,lambda s:record_repair(s,body.operator,body.note))

@app.post('/api/cases/{sid}/retest')
def retest(sid:str,body:Retest):
    if not body.confirmed:raise HTTPException(400,'必须确认复检结果')
    return run_update(sid,lambda s:apply_retest(ADAPTER,s,body.test_id,body.result,body.operator))

@app.post('/api/cases/{sid}/chat')
def chat(sid:str,body:Message):
    old=require(sid)
    facts=ADAPTER.report_facts(body.text)
    answer,source=explain(body.text,old,facts)
    def add_message(s):
        s['messages']=(s.get('messages',[])+[
           {'role':'user','content':body.text},
           {'role':'assistant','content':answer,'source':source,
            'cited_sources':[f['source'] for f in facts]}])[-32:]
        return s
    state=run_update(sid,add_message)
    return {'answer':answer,'source':source,'sources':[f['source'] for f in facts],
            'messages':state['messages']}

@app.get('/api/cases/{sid}/report',response_class=PlainTextResponse)
def report(sid:str):
    s=require(sid)
    lines=[f'# 铁路信号人机协同诊断·模拟报告 {sid}',
           '', '**仅教学模拟，不代表真实设备故障、维修或联锁复位。**','',
           f'- 初始症状：{s["symptom"]}',f'- 当前状态：{s["status"]}',
           f'- 模拟案例编号：{s["scenario_id"]}',
           f'- 当前候选：{", ".join(ADAPTER.faults[f]["name"] for f in s["beliefs"])}','',
           '## 多轮诊断证据']
    for e in s['history']:
        lines.append(f'- 第{e["round"]}轮：{ADAPTER.tests[e["test_id"]]["name"]} / '
                     f'结果 {e["result"]} / 来源 {e["source"]} / 剩余 {list(e["after"])}')
    lines+=['','## 人工确认与维修记录',
            json.dumps(s['confirmed_fault'],ensure_ascii=False),
            json.dumps(s['repair_record'],ensure_ascii=False),
            '','## 模拟复检结果',json.dumps(s['retest_results'],ensure_ascii=False,indent=2)]
    return '\n'.join(lines)
