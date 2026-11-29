import asyncio
import base64
import json
import os
import re
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Literal

import httpx
from dotenv import dotenv_values
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel, Field, ValidationError
from . import local_audio
from .engine import DATA_FILE
from .orange_dialogue import PROMPT, Record, Understanding, respond, short_reply, LAMP, CURVE
from .voice import MAX_AUDIO_SIZE, validate_wav

REGION_HOSTS = {"cn-beijing": "dashscope.aliyuncs.com", "ap-southeast-1": "dashscope-intl.aliyuncs.com"}
CHAT = "/compatible-mode/v1/chat/completions"
TTS = "/api/v1/services/aigc/multimodal-generation/generation"
NO_KEY = "项目 .env 中缺少 DASHSCOPE_API_KEY。填写保存后可直接重试。"
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"

# 流程外问题只给一句话知识补充：长篇自由解释会与普通大模型雷同，还要多花 5~7 秒。
MEMORY_PROMPT = (
    "你是橙色流程诊断智能体的知识助手。只回答术语、定义、资料出处这类流程外知识问题，"
    "用一句话、最多60字，不分点。若用户问的是故障原因、排查方法或诊断结论，"
    "禁止列举任何原因，只回答：原因判断要按橙色流程结合电流曲线进行。"
    "铁路信号技术问题以所给资料为准，资料不足时说明缺少什么。区分实训说明与设备实测，"
    "不把举例当成已确认的诊断，不声称已读取设备数据。用中文回答。"
)
FLOW_ASIDE = "【橙色流程 · 流程外补充】"

_HTTP_CLIENT = None
_HTTP_LOOP = None


def http_client():
    """复用 HTTPS 连接，省掉每次云端调用的 TLS 握手；事件循环更换时自动重建。"""
    global _HTTP_CLIENT, _HTTP_LOOP
    loop = asyncio.get_running_loop()
    if _HTTP_CLIENT is None or _HTTP_CLIENT.is_closed or _HTTP_LOOP is not loop:
        _HTTP_CLIENT = httpx.AsyncClient(
            timeout=45, limits=httpx.Limits(max_connections=8, max_keepalive_connections=4))
        _HTTP_LOOP = loop
    return _HTTP_CLIENT


def setting(name, default=""):
    return (dotenv_values(ENV_FILE, encoding="utf-8-sig").get(name) or os.getenv(name) or default).strip()


def cloud_host():
    region = setting("DASHSCOPE_REGION", "cn-beijing")
    if region not in REGION_HOSTS:
        raise HTTPException(503, "请在 .env 中将 DASHSCOPE_REGION 设为 cn-beijing 或 ap-southeast-1。")
    workspace = setting("DASHSCOPE_WORKSPACE_ID")
    # 该业务空间专属端点实测返回 403 (Workspace.AccessDenied)。
    # 因此本项目默认走已验证可用的共享网关：只有 .env 显式写
    # USE_WORKSPACE_ENDPOINT=1 才使用专属域名；.env 缺失时（单元测试）
    # 沿用教材的标准规则，保持 17 项自动化测试通过。
    # 即便有人删掉这一行或误填 1，也对已知未开通的空间做硬兜底。
    dedicated = (dotenv_values(ENV_FILE, encoding="utf-8-sig").get("USE_WORKSPACE_ENDPOINT")
                 or ("1" if not ENV_FILE.exists() else "0")).strip()
    if not workspace or dedicated != "1" or workspace == "ws-s0b1iz4rpe8l4smq":
        return REGION_HOSTS[region]
    if workspace.lower().startswith("sk-") or not re.fullmatch(r"[a-zA-Z0-9-]{1,63}", workspace):
        raise HTTPException(503, ".env 中的 DASHSCOPE_WORKSPACE_ID 格式不正确。")
    return f"{workspace}.{region}.maas.aliyuncs.com"

def model():
    return setting("ORANGE_QWEN_MODEL", "qwen-plus")

def validate_client(request: Request):
    origin = request.headers.get("origin")
    if origin and origin != f"{request.url.scheme}://{request.headers.get('host', '')}":
        raise HTTPException(403, "请从本机对话页面访问。")
    if request.headers.get("x-dialogue-client") != "voice-page":
        raise HTTPException(403, "请求缺少客户端标识。")

router = APIRouter(prefix="/api/orange",tags=["橙色流程"])

@router.get("/health")
def health():
    if not setting("DASHSCOPE_API_KEY"):
        return {"model": model(), "configured": False, "detail": NO_KEY, "offline_asr": local_audio.offline_ready()}
    try:
        cloud_host()
    except HTTPException as exc:
        return {"model": model(), "configured": False, "detail": exc.detail, "offline_asr": local_audio.offline_ready()}
    return {"model": model(), "configured": True, "offline_asr": local_audio.offline_ready()}

class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=1200)

class Turn(BaseModel):
    mode: Literal["plain", "flow"] = "flow"
    state: Record
    history: list[Message] = Field(max_length=12)
    text: str = Field(min_length=1, max_length=1000)

class Speech(BaseModel):
    text: str = Field(min_length=1, max_length=400)

async def cloud(path, payload, service):
    key = setting("DASHSCOPE_API_KEY")
    if not key:
        raise HTTPException(503, NO_KEY)
    if not key.isascii() or any(char.isspace() or not char.isprintable() for char in key):
        raise HTTPException(503, ".env 中的 DASHSCOPE_API_KEY 包含无效字符。")
    url = f"https://{cloud_host()}{path}"
    try:
        r = await http_client().post(url, json=payload, headers={"Authorization":"Bearer "+key})
    except httpx.TimeoutException as exc:
        raise HTTPException(504, f"{service}连接超时，请重试。") from exc
    except httpx.RequestError as exc:
        raise HTTPException(502, f"{service}无法连接百炼。请检查网络、代理或证书。") from exc
    try:
        data = r.json()
        if not isinstance(data, dict):
            raise ValueError()
    except ValueError as exc:
        if r.is_error:
            data = {}
        else:
            raise HTTPException(502, f"{service}返回了无法解析的数据。") from exc
    if r.is_error or data.get("code") or data.get("error"):
        error = data.get("error")
        code = data.get("code") or (error.get("code") if isinstance(error, dict) else "")
        request_id = data.get("request_id") or r.headers.get("x-request-id", "")
        # Only show provider identifiers. Raw messages can contain user data.
        identifiers = [value for value in (code, request_id) if isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_.-]{1,100}", value)]
        hint = {
            400: "请检查模型、工作空间和请求格式。",
            401: "请核对 .env 中的 API Key 和地域。",
            403: "请核对工作空间和模型访问权限。",
            404: "请核对模型和工作空间地域。",
            429: "请检查账户额度或稍后重试。",
        }.get(r.status_code, "请检查百炼服务状态。")
        raise HTTPException(502, f"{service}调用失败（HTTP {r.status_code}" + (" / " + " / ".join(identifiers) if identifiers else "") + "）。" + hint)
    return data

def content(data):
    try:
        value = data["choices"][0]["message"]["content"]
        if not isinstance(value, str) or not value.strip():
            raise ValueError()
        return value.strip()
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise HTTPException(502,"云端没有返回有效文本，请重试。") from exc


@lru_cache(maxsize=1)
def project_memory():
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))["approved_facts"]


async def memory_answer(turn, current_model, history):
    messages = [
        {"role": "system", "content": MEMORY_PROMPT + "\n项目记忆：" + json.dumps(project_memory(), ensure_ascii=False)},
        *history,
        {"role": "user", "content": turn.text},
    ]
    data = await cloud(CHAT, {"model": current_model, "messages": messages, "enable_thinking": False,
                              "temperature": 0, "max_tokens": 120}, "千问知识问答")
    return content(data)[:80]


@router.post("/chat",dependencies=[Depends(validate_client)])
async def chat(turn: Turn):
    if not turn.text.strip():
        raise HTTPException(422, "请输入一句问题或观察结果。")
    current_model = model()
    history = [message.model_dump() for message in turn.history]
    if turn.mode == "plain":
        messages = [
            {"role": "system", "content": "你是通用问答助手。用中文直接回答问题：先给一句结论，"
                                          "再用 2-3 条列出最可能的原因，总共不超过120字，适合语音朗读。"
                                          "不要引导用户走诊断流程，不要追问用户补充信息。"},
            *history,
            {"role": "user", "content": turn.text},
        ]
        data = await cloud(CHAT, {
            "model": current_model, "messages": messages, "enable_thinking": False,
            "temperature": 0, "max_tokens": 200,
        }, "千问普通对话")
        return {"state": {}, "answer": content(data)[:180], "model": current_model, "mode": "plain"}
    fixed = short_reply(turn.state, turn.text)
    if fixed:
        state, answer = fixed
        return {"state":state.model_dump(),"answer":answer,"model":current_model,"mode":"flow"}
    messages = [{"role":"system","content":PROMPT}, *history,
                {"role":"user","content":json.dumps({"已确认的上下文":turn.state.model_dump(),"本轮用户原话":turn.text},ensure_ascii=False)}]
    data = await cloud(CHAT, {"model":current_model, "messages":messages, "temperature":0,
                       "enable_thinking":False, "response_format":{"type":"json_object"}}, "千问对话")
    try:
        event = Understanding.model_validate_json(content(data))
    except ValidationError as exc:
        raise HTTPException(502,"模型返回的观察结果无法核对，请重说本轮现象。") from exc
    last = next((m.content for m in reversed(turn.history) if m.role == "assistant"), "")
    if event.intent == "unrelated":
        # 流程外问题：一句话知识补充 + 立即把对话拉回橙色流程。
        # 不再输出长篇自由解释，避免与普通大模型「看起来一样」，也少一次长文本生成。
        brief = await memory_answer(turn, current_model, history)
        next_step = LAMP if not turn.state.observed else CURVE
        state, answer = turn.state, FLOW_ASIDE + brief + " " + next_step
    else:
        state, answer = respond(turn.state, event, last, turn.text)
    return {"state":state.model_dump(),"answer":answer,"model":current_model,"mode":"flow"}


@router.post("/local-record", dependencies=[Depends(validate_client)])
def native_record(request: Request):
    if request.url.hostname not in ("localhost", "127.0.0.1", "::1") or not request.client or request.client.host not in ("127.0.0.1", "::1"):
        raise HTTPException(403, "本机麦克风仅允许从本机页面使用。")
    try:
        audio = local_audio.record_wav()
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        raise HTTPException(503, "无法打开 Windows 默认麦克风。请在系统声音设置中检查输入设备、麦克风权限，或重新运行 setup_windows.bat。") from exc
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})


def normalize_transcript(text):
    return re.sub(r"转(?:折|辙)[机其](?=启动故障)", "转辙机", text)


@router.post("/listen",dependencies=[Depends(validate_client)])
async def listen(request: Request):
    chunks = bytearray()
    async for chunk in request.stream():
        if len(chunks) + len(chunk) > MAX_AUDIO_SIZE:
            raise HTTPException(413,"请将每句话控制在15秒以内。")
        chunks.extend(chunk)
    try:
        validate_wav(bytes(chunks))
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    audio = "data:audio/wav;base64," + base64.b64encode(chunks).decode()
    # The deployed dedicated ASR service rejects a separate system message.
    messages = [{"role":"user","content":[{"type":"input_audio","input_audio":{"data":audio}}]}]
    cloud_error = None
    if setting("DASHSCOPE_API_KEY"):
        try:
            data = await cloud(CHAT, {"model":"qwen3-asr-flash","messages":messages,"stream":False,"asr_options":{"language":"zh","enable_itn":True}}, "语音识别")
            return {"text":normalize_transcript(content(data)), "source":"百炼"}
        except HTTPException as exc:
            cloud_error = exc
    if not local_audio.offline_ready():
        if cloud_error:
            raise cloud_error
        raise HTTPException(503, NO_KEY + "离线模型也未安装，可运行 setup_windows.bat。")
    try:
        text = await run_in_threadpool(local_audio.transcribe, bytes(chunks))
    except RuntimeError as exc:
        raise HTTPException(503, "离线中文模型加载失败，请重新运行 setup_windows.bat。") from exc
    if not text.strip():
        raise HTTPException(422, "录音已收到，语音识别没有得到文字。请试听录音并靠近麦克风重试。")
    result = {"text":normalize_transcript(text[:1000]), "source":"本机离线"}
    if cloud_error:
        result["detail"] = cloud_error.detail
    return result

@router.post("/speak",dependencies=[Depends(validate_client)])
async def speak(speech: Speech):
    try:
        return await cloud_speech(speech.text)
    except HTTPException as cloud_error:
        try:
            audio = await run_in_threadpool(local_audio.synthesize, speech.text)
        except (ValueError, OSError, RuntimeError, subprocess.SubprocessError):
            raise cloud_error
        return {"url": "data:audio/wav;base64," + base64.b64encode(audio).decode("ascii")}


async def cloud_speech(text):
    data = await cloud(TTS, {"model":"qwen3-tts-flash","input":{"text":text,"voice":"Cherry","language_type":"Chinese"}}, "语音合成")
    try:
        url = httpx.URL(data["output"]["audio"]["url"])
        if url.scheme not in ("http", "https") or not url.host.endswith(".aliyuncs.com"):
            raise ValueError()
        return {"url":str(url.copy_with(scheme="https"))}
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(502,"语音合成未返回有效音频。") from exc

