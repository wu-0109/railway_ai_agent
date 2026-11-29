import io
import os
import tempfile
import wave
from pathlib import Path
from unittest.mock import patch

# test_full_flow.py also sets isolated env first, but this module must be safe by itself.
os.environ.setdefault('WORKFLOW_ENGINE','local')
os.environ.pop('DASHSCOPE_API_KEY',None)

from fastapi.testclient import TestClient
from app.main import app
from app.voice import validate_wav,parse_measurement_text,asr_wav,tts_audio

client=TestClient(app)
TASK={'id':'T_MID','name':'读取虚构中段状态记录'}

def wav(duration=.6):
    b=io.BytesIO()
    with wave.open(b,'wb') as f:
        f.setnchannels(1);f.setsampwidth(2);f.setframerate(16000)
        f.writeframes(b'\x00\x00'*int(16000*duration))
    return b.getvalue()

def test_wav_validations():
    assert .59 < validate_wav(wav()) < .61
    import pytest
    with pytest.raises(ValueError):validate_wav(b'notwav')
    with pytest.raises(ValueError):validate_wav(wav(.1))
    with pytest.raises(ValueError):validate_wav(wav(16))

def test_voice_parser_strict():
    cases={
        '我已经测量，结果正常':'normal',
        '中段检查没有异常':'normal',
        '中段检查不正常':'abnormal',
        '检查异常':'abnormal',
        '还没测':'unknown',
        '我没看清':'unknown',
        '如果这里正常怎么办':'question',
        '正常还是异常？':'question',
        '中段信号正常但末端异常': 'ambiguous',
        '2DQJ落下、FBJ没有吸起':'ambiguous'
    }
    for text, expected in cases.items():
        result=parse_measurement_text(text,TASK)
        observed=result['suggested_result'] or result['intent']
        assert observed==expected,(text,result)

def test_parse_does_not_change_case():
    s=client.post('/api/cases',json={'scenario_id':'scenario-01'}).json()
    r=client.post(f'/api/cases/{s["id"]}/voice/parse',json={'text':'模拟中段检查异常'})
    assert r.status_code==200
    j=r.json();assert j['suggested_result']=='abnormal'
    assert not j['auto_submitted_to_diagnosis']
    state=client.get(f'/api/cases/{s["id"]}').json()
    assert not state['history']
    assert state['pending_task']['id']==s['pending_task']['id']
    r=client.post(f'/api/cases/{s["id"]}/voice/parse',json={'text':'如果结果正常怎么办？'})
    assert r.json()['suggested_result'] is None
    assert not client.get(f'/api/cases/{s["id"]}').json()['history']

def test_cloud_requires_config():
    response=client.post('/api/voice/asr',files={'audio':('a.wav',wav(),'audio/wav')})
    assert response.status_code==503
    response=client.post('/api/voice/tts',json={'text':'你好'})
    assert response.status_code==503

def test_audio_rejects_incompatible():
    response=client.post('/api/voice/asr',files={'audio':('x.wav',b'bad','audio/wav')})
    assert response.status_code==400

class FakeASR:
    def recognize_file(self,path,**kwargs):
        assert kwargs['sample_rate']==16000
        assert Path(path).read_bytes().startswith(b'RIFF')
        yield {'payload':{'output':{'sentence':{'text':'这是部分','sentence_end':False}}}}
        yield {'payload':{'output':{'sentence':{'text':'中段检查异常','sentence_end':True}}}}

class FakeTTS:
    def synthesize(self,text,**kwargs):
        assert kwargs['model']=='qwen-audio-3.1-tts-flash'
        assert kwargs['voice']=='longanhuan_v3.1'
        assert kwargs['format']=='mp3'
        return b'FAKE-MP3'

class FakeClient:
    audio=type('Audio',(),{'asr':FakeASR(),'tts':FakeTTS()})()

def test_cloud_api_shapes_with_mock_sdk():
    with patch('app.voice.dashscope_client',return_value=FakeClient()):
        assert asr_wav(wav())=='中段检查异常'
        assert tts_audio('请核对任务卡')==b'FAKE-MP3'
