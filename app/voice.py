"""Voice connector for *demo only*.
Browser fallback needs no credentials. Cloud ASR/TTS uses server-side DashScope SDK.
Audio never automatically changes any diagnostic evidence.
"""
from __future__ import annotations
import io
import os
import re
import tempfile
import warnings
import wave
from pathlib import Path

# 走共享网关是 .env 里的显式选择（USE_WORKSPACE_ENDPOINT=0），
# SDK 会提示「no workspace configured」，属预期行为，不让它污染演示日志。
warnings.filterwarnings('ignore', message='no workspace configured', category=UserWarning)

MAX_AUDIO_SIZE = 1_500_000  # ~= 45s @ 16 kHz mono PCM, but duration below capped at 15s
MAX_SECONDS = 15


def cloud_ready() -> bool:
    return bool(os.getenv('DASHSCOPE_API_KEY','').strip() and
                os.getenv('DASHSCOPE_WORKSPACE_ID','').strip())


def dashscope_client():
    if not cloud_ready():
        raise RuntimeError('未配置DASHSCOPE_API_KEY与DASHSCOPE_WORKSPACE_ID')
    try:
        import dashscope
    except ImportError as exc:
        raise RuntimeError('未安装dashscope，请运行 pip install -r requirements-voice.txt') from exc
    options = dict(
        api_key=os.environ['DASHSCOPE_API_KEY'].strip(),
        region=os.getenv('DASHSCOPE_REGION','cn-beijing'),
    )
    # 与 orange_api.cloud_host() 保持一致：默认走共享网关（该业务空间
    # 专属端点返回 403）。只有显式 USE_WORKSPACE_ENDPOINT=1 才传 workspace。
    workspace = os.environ.get('DASHSCOPE_WORKSPACE_ID', '').strip()
    if (os.getenv('USE_WORKSPACE_ENDPOINT', '0').strip() == '1'
            and workspace and workspace != 'ws-s0b1iz4rpe8l4smq'):
        options['workspace'] = workspace
    return dashscope.Client(**options)


def validate_wav(binary: bytes) -> float:
    """Only 16kHz, one channel, 16-bit PCM WAV; no transcode or network side effects."""
    if not binary or len(binary) > MAX_AUDIO_SIZE:
        raise ValueError('录音为空或过大，请控制在15秒内')
    try:
        with wave.open(io.BytesIO(binary),'rb') as audio:
            if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate(),audio.getcomptype()) != (1,2,16000,'NONE'):
                raise ValueError('要求16kHz、单声道、16位PCM WAV录音')
            length = audio.getnframes()/audio.getframerate()
    except (wave.Error,EOFError) as exc:
        raise ValueError('音频文件格式不是有效的PCM WAV') from exc
    if not .25 <= length <= MAX_SECONDS:
        raise ValueError('录音时长必须介于0.25秒和15秒之间')
    return length


def asr_wav(binary: bytes) -> str:
    validate_wav(binary)
    client=dashscope_client()
    # Official SDK recognize_file() expects local pathname, even though file came from browser.
    # Use a short-lived temp file, do not keep raw audio by default.
    with tempfile.TemporaryDirectory(prefix='rail_voice_') as work:
        path=Path(work)/'utterance.wav'
        path.write_bytes(binary)
        lines=[]
        last_partial=''
        for event in client.audio.asr.recognize_file(
            str(path),model=os.getenv('ASR_MODEL','fun-asr-realtime'),
            format='wav',sample_rate=16000):
            header=event.get('header') or {}
            if header.get('event')=='task-failed':
                raise RuntimeError('云端ASR返回task-failed，请核对模型、地域、工作空间和余额')
            sentence=((event.get('payload') or {}).get('output') or {}).get('sentence') or {}
            transcript=(sentence.get('text') or '').strip()
            if transcript and not sentence.get('heartbeat'):
                if sentence.get('sentence_end'):
                    lines.append(transcript)
                    last_partial=''
                else:
                    last_partial=transcript
    text=''.join(lines)+(last_partial if last_partial and not lines else '')
    if not text:
        raise ValueError('语音识别返回空文本，请检查拾音、音频采样率或噪声')
    return text[:1000]


def tts_audio(text: str) -> bytes:
    text=text.strip()
    if not text or len(text)>300:
        raise ValueError('语音播报文字须为1到300个字符')
    client=dashscope_client()
    audio=client.audio.tts.synthesize(
        text,
        model=os.getenv('TTS_MODEL','qwen-audio-3.1-tts-flash'),
        voice=os.getenv('TTS_VOICE','longanhuan_v3.1'),
        format='mp3',
        sample_rate=24000,
        language_hints=['zh'],
    )
    if not isinstance(audio,bytes) or not audio:
        raise RuntimeError('语音合成未返回有效MP3数据')
    return audio


def parse_measurement_text(text: str, pending_task: dict | None) -> dict:
    """Conservative offline parser: never executes an observation; confirmation must follow."""
    raw=text.strip()
    if not pending_task:
        return {'intent':'no_pending_task','suggested_result':None,
                'reason':'当前没有等待测量的任务，不能提交检查结果'}
    if not raw:
        return {'intent':'ambiguous','suggested_result':None,'reason':'识别文本为空'}
    if len(raw)>500:
        return {'intent':'ambiguous','suggested_result':None,'reason':'文本过长，请简短报告单项检查结果'}
    hypotheticals=['如果','假如','假设','是不是','会不会','可能','应该','万一','比如','举例','先别','不要提交','如何','怎么','为什么','?','？']
    if any(x in raw for x in hypotheticals):
        return {'intent':'question','suggested_result':None,
                'reason':'语句可能是假设或提问，禁止当作实际测量事实'}
    if any(x in raw for x in ['没测','未测','没看清','不清楚','无法','不能测','不知道','不确定','未完成','测不了','还没测']):
        return {'intent':'measurement','suggested_result':'unknown',
                'reason':'识别为无法确认，需核对任务卡后提交'}
    # Explicit contradictions and colloquial nuances are not silently accepted.
    norm=raw.lower()
    # Mask multi-word phrases before searching single-word variants.
    for phrase in ('没有异常','无异常','没问题'):
        norm=norm.replace(phrase,'[GOOD]')
    for phrase in ('不正常','有问题','不合格','没通过','未通过'):
        norm=norm.replace(phrase,'[BAD]')
    bad='[BAD]' in norm or 'abnormal' in norm or '异常' in norm
    good='[GOOD]' in norm or '正常' in norm or '合格' in norm or '通过' in norm or ('normal' in norm and 'abnormal' not in norm)
    if bad and good:
        return {'intent':'ambiguous','suggested_result':None,
                'reason':'一句话中同时包含正常和异常，必须人工复述确认'}
    if bad:
        outcome='abnormal'
    elif good:
        outcome='normal'
    else:
        return {'intent':'ambiguous','suggested_result':None,
                'reason':'未识别到明确的正常、异常或无法确认状态'}
    return {'intent':'measurement','suggested_result':outcome,
            'reason':'仅为语义提取建议；还需核对任务卡与操作员确认'}
