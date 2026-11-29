"""配置自检 + 一键真实拨测（不打印密钥明文）。

用法：
    .venv\\Scripts\\python.exe check_config.py           只检查配置与依赖
    .venv\\Scripts\\python.exe check_config.py --probe   附带真实云端 API 拨测（会产生少量费用）

作用：
    1. 若 .env 被 `copy .env.example .env` 清空，自动从 runtime/api_key.local
       或桌面「API ＋指令.txt」恢复密钥，避免「未接入」反复出现。
    2. 逐项列出所有和 API 有关的配置、依赖是否就绪。
    3. --probe 时真实调用文字大模型、橙色流程、云端 TTS、云端 ASR。
"""
from __future__ import annotations

import importlib.util
import io
import os
import re
import sys
import warnings
import wave
from pathlib import Path

# 本项目显式选择共享网关（USE_WORKSPACE_ENDPOINT=0），SDK 的这条提示属预期行为，
# 演示投屏时不必出现，避免评委误判为故障。
warnings.filterwarnings('ignore', message='no workspace configured', category=UserWarning)

from dotenv import dotenv_values, load_dotenv
from app.env_guard import ensure_env

ROOT = Path(__file__).resolve().parent
ENV = ROOT / '.env'
SECRET = ROOT / 'runtime' / 'api_key.local'
MEMO = Path.home() / 'Desktop' / 'API ＋指令.txt'

# (键名, 是否必填, 用途, 代码读取位置)
ITEMS = [
    ('DASHSCOPE_API_KEY',        True,  '唯一鉴权密钥：文字大模型 / 橙色流程 / 云端 ASR+TTS', 'app/llm.py:15, app/orange_api.py:44,65, app/voice.py'),
    ('DASHSCOPE_REGION',         True,  '地域，必须与 Key 同地域（cn-beijing / ap-southeast-1）', 'app/orange_api.py:20, app/voice.py'),
    ('DASHSCOPE_WORKSPACE_ID',   False, '可选；留空时 SDK 走共享网关（本项目已验证可用）', 'app/orange_api.py:23, app/voice.py'),
    ('USE_WORKSPACE_ENDPOINT',   False, '0=共享网关(本项目必须)；1=业务空间专属域名', 'app/orange_api.py:48, app/voice.py:40'),
    ('QWEN_BASE_URL',            True,  '/demo 文字模型 OpenAI 兼容端点', 'app/llm.py:22'),
    ('QWEN_MODEL',               True,  '/demo 文字模型名（qwen-plus，低延迟）', 'app/llm.py:36'),
    ('QWEN_TIMEOUT',             False, '/demo 请求超时秒数', 'app/llm.py:24'),
    ('QWEN_THINKING',            False, '0=关闭思考模式，避免超时降级', 'app/llm.py:40'),
    ('ORANGE_QWEN_MODEL',        True,  '橙色流程模型名', 'app/orange_api.py:31'),
    ('VOICE_PROVIDER',           False, '前端默认语音模式；界面选择框才是实际开关', '前端 web/voice.js'),
    ('ASR_MODEL',                True,  '云端语音识别模型', 'app/voice.py:63'),
    ('TTS_MODEL',                True,  '云端语音合成模型', 'app/voice.py:89'),
    ('TTS_VOICE',                True,  '音色，必须与 TTS_MODEL 匹配', 'app/voice.py:90'),
    ('WORKFLOW_ENGINE',          True,  'local / langgraph', 'app/main.py:29'),
]

MODULES = [
    ('fastapi', 'Web 框架'), ('uvicorn', '服务进程'), ('openai', '文字大模型'),
    ('dotenv', '读取 .env'), ('httpx', '橙色流程 HTTP'), ('dashscope', '云端 ASR/TTS SDK'),
    ('langgraph', 'LangGraph 工作流'), ('langgraph.checkpoint.sqlite', '检查点存储'),
]


def valid_key(k: str) -> bool:
    return bool(k) and k.startswith('sk-') and k.isascii() and \
        not any(c.isspace() or not c.isprintable() for c in k)


def ensure_key():
    cur = (dotenv_values(ENV).get('DASHSCOPE_API_KEY') or '').strip()
    if valid_key(cur):
        return cur, '.env 中已填写'
    for src, label in ((SECRET, 'runtime/api_key.local'), (MEMO, '桌面 API ＋指令.txt')):
        if not src.exists():
            continue
        m = re.search(r'sk-[A-Za-z0-9._-]+', src.read_text(encoding='utf-8', errors='replace'))
        if not m or not valid_key(m.group(0)):
            continue
        key = m.group(0)
        text = ENV.read_text(encoding='utf-8')
        text, n = re.subn(r'(?m)^DASHSCOPE_API_KEY=[^\r\n]*', 'DASHSCOPE_API_KEY=' + key, text)
        if n != 1:
            text = text.rstrip() + '\nDASHSCOPE_API_KEY=' + key + '\n'
        ENV.write_text(text, encoding='utf-8')
        SECRET.parent.mkdir(exist_ok=True)
        SECRET.write_text(key + '\n', encoding='utf-8')
        return key, '已自动从 ' + label + ' 恢复'
    return '', '缺失（请到百炼控制台获取）'


def mask(v: str) -> str:
    if not v:
        return '<空>'
    if len(v) > 14:
        return v[:8] + '...' + v[-4:] + f' (长度{len(v)})'
    return v


def main() -> int:
    # 与服务端一致：先把被模板覆盖/删空的 .env 补齐，再自检。
    repaired = ensure_env()
    if repaired:
        print(' 已自动补齐 .env：' + ', '.join(repaired))
    key, src = ensure_key()
    load_dotenv(ENV, override=False)
    if key:
        os.environ.setdefault('DASHSCOPE_API_KEY', key)
    vals = dotenv_values(ENV)

    print('=' * 74)
    print(' 铁路信号人机协同主动诊断智能体 V0.3 — 一键自检')
    print('=' * 74)
    print(' 本脚本不依赖服务是否已启动，不需要先运行 start_server.bat。')
    print(' 附带真实云端 API 拨测（会产生极少量费用），约需 30-60 秒，请耐心等待。')
    print(' 若某项显示 [!! ]，把这一行截图发我即可定位；不会打印任何密钥明文。')
    print('-' * 74)
    print(f' 密钥来源：{src}')
    print(f' 密钥值　：{mask(key)}   ← 只显示前后缀，不会打印完整密钥')
    print()
    print('--- 环境变量 ---')
    ok = valid_key(key)
    for name, required, purpose, where in ITEMS:
        v = (vals.get(name) or '').strip()
        shown = mask(v) if ('API_KEY' in name or v.startswith('sk-')) else (v or '<空>')
        state = 'OK ' if v else ('!! ' if required else '-- ')
        if required and not v:
            ok = False
        print(f' [{state}] {name:26s} = {shown:28s} {purpose}')
        print(f'        读取位置: {where}')

    print()
    print('--- 依赖 ---')
    for mod, desc in MODULES:
        try:
            found = importlib.util.find_spec(mod) is not None
        except (ImportError, ValueError):
            found = False
        print(f' [{"OK " if found else "!! "}] {mod:34s} {desc}')
        if not found:
            ok = False

    print()
    print('--- 结论 ---')
    print(' 配置' + ('就绪' if ok else '不完整，请按上面 !! 项补齐'))
    print(' 提示：不要执行 copy .env.example .env；若已误执行，重启服务会自动补齐')
    print(' 提示：改第 4 行 plain/flow 后只需 Ctrl+F5 刷新页面，无需重启服务')
    if '--probe' not in sys.argv:
        print(' 想验证真实云端调用：.venv\\Scripts\\python.exe check_config.py --probe')
        return 0 if ok else 1
    return 0 if (probe() and ok) else 1


def probe() -> bool:
    print()
    print('=' * 74)
    print(' 真实云端 API 拨测（会调用百炼，产生极少量费用）')
    print('=' * 74)
    from fastapi.testclient import TestClient
    from app.main import app

    c = TestClient(app)
    results = []

    def record(name, ok, detail):
        results.append((name, ok))
        print(f' [{"OK " if ok else "!! "}] {name:22s} {detail}')

    h = c.get('/api/health').json()
    record('/api/health', h.get('ok') is True,
           f"llm_mode={h.get('llm_mode')}, voice_cloud={h.get('voice_cloud_configured')}, workflow={h.get('workflow_engine')}, graph_error={h.get('langgraph_error')}")
    record('/api/orange/health', c.get('/api/orange/health').json().get('configured') is True, '橙色流程已配置')

    sid = c.post('/api/cases', json={'scenario_id': 'scenario-01'}).json().get('id')
    r = c.post(f'/api/cases/{sid}/chat', json={'text': '为什么优先选择T_MID？'})
    d = r.json()
    record('/demo 文字大模型', r.status_code == 200 and d.get('source') == 'qwen-api',
           f"source={d.get('source')} | {(d.get('answer') or '')[:60]}")

    r = c.post('/api/orange/chat', json={'state': {}, 'history': [], 'text': '道岔反位无表示'},
               headers={'X-Dialogue-Client': 'voice-page'})
    record('橙色流程大模型', r.status_code == 200,
           f"HTTP {r.status_code} | {str(r.json().get('answer', r.json().get('detail')))[:60]}")

    r = c.post('/api/voice/tts', json={'text': '模拟检查任务，请人工确认。'})
    record('云端 TTS', r.status_code == 200 and r.content[:3] in (b'ID3', b'\xff\xfb'),
           f"HTTP {r.status_code} | MP3 {len(r.content)} 字节" if r.status_code == 200 else f"HTTP {r.status_code} {r.text[:120]}")

    # 用 TTS 生成 16k WAV 再送 ASR，形成完整闭环；SDK 返回的流式 WAV 头需修正 nframes
    try:
        from app.voice import dashscope_client
        raw = dashscope_client().audio.tts.synthesize(
            '中段模拟检查异常', model=os.getenv('TTS_MODEL', 'qwen-audio-3.1-tts-flash'),
            voice=os.getenv('TTS_VOICE', 'longanhuan_v3.1'),
            format='wav', sample_rate=16000, language_hints=['zh'])
        with wave.open(io.BytesIO(raw), 'rb') as w:
            ch, sw, fr = w.getnchannels(), w.getsampwidth(), w.getframerate()
            frames = w.readframes(w.getnframes())
        buf = io.BytesIO()
        with wave.open(buf, 'wb') as w:
            w.setnchannels(ch); w.setsampwidth(sw); w.setframerate(fr); w.writeframes(frames)
        wav = buf.getvalue()
        r = c.post('/api/voice/asr', files={'audio': ('probe.wav', wav, 'audio/wav')})
        record('云端 ASR', r.status_code == 200,
               f"HTTP {r.status_code} | 识别=\"{r.json().get('text', r.text[:80])}\"")
    except Exception as exc:
        record('云端 ASR', False, f'{type(exc).__name__}: {exc}')

    print()
    print(f' 拨测结果：{sum(1 for _, o in results if o)}/{len(results)} 项通过')
    return all(o for _, o in results)


if __name__ == '__main__':
    # main() 直接返回进程退出码：0=全部通过，1=有未通过项。
    # 不要写成 sys.exit(0 if main() else 1)，那会把「成功(0)」当成假值而返回 1。
    sys.exit(main())
