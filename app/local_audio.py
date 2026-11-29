"""Windows 本机录音，以及百炼未配置时的离线中文转写。"""
import base64
import io
import json
import os
import subprocess
import threading
import wave
from array import array
from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path

MODEL = Path(__file__).resolve().parent.parent / "runtime" / "vosk-model-small-cn-0.22"
capture_lock = threading.Lock()


def offline_ready():
    return (MODEL / "am" / "final.mdl").is_file() and find_spec("vosk") is not None


def record_wav():
    import sounddevice as sd

    if not capture_lock.acquire(blocking=False):
        raise RuntimeError("本机麦克风正在录音。")
    try:
        # Windows WASAPI devices often expose their native rate instead of 16 kHz.
        device = sd.query_devices(kind="input")
        rate = int(device["default_samplerate"])
        channels = min(int(device["max_input_channels"]), 2)
        with sd.RawInputStream(samplerate=rate, channels=channels, dtype="int16") as stream:
            pcm, _ = stream.read(rate * 5)
        samples = array("h", bytes(pcm))
        if channels == 2:
            samples = array("h", ((left + right) // 2 for left, right in zip(samples[::2], samples[1::2])))
        if rate != 16000:
            samples = array("h", (samples[index * rate // 16000] for index in range(len(samples) * 16000 // rate)))
        target = io.BytesIO()
        with wave.open(target, "wb") as audio:
            audio.setparams((1, 2, 16000, 0, "NONE", ""))
            audio.writeframes(samples.tobytes())
        return target.getvalue()
    except sd.PortAudioError as exc:
        raise RuntimeError("Windows 音频驱动无法读取默认麦克风。") from exc
    finally:
        capture_lock.release()


@lru_cache(maxsize=1)
def offline_model():
    from vosk import Model, SetLogLevel
    SetLogLevel(-1)
    # The Windows Vosk DLL cannot open non-ASCII paths. The launcher sets cwd
    # to the project folder, so the model can be opened by its relative path.
    path = str(MODEL)
    if os.name == "nt" and not path.isascii():
        path = os.path.relpath(MODEL)
    try:
        return Model(path)
    except Exception as exc:
        raise RuntimeError("无法加载离线中文模型。") from exc


def transcribe(wav):
    from vosk import KaldiRecognizer

    recognizer = KaldiRecognizer(offline_model(), 16000)
    parts = []
    with wave.open(io.BytesIO(wav), "rb") as audio:
        while data := audio.readframes(4000):
            if recognizer.AcceptWaveform(data):
                parts.append(json.loads(recognizer.Result()).get("text", ""))
    parts.append(json.loads(recognizer.FinalResult()).get("text", ""))
    return "".join(part.replace(" ", "") for part in parts)


def synthesize(text):
    if os.name != "nt":
        raise RuntimeError("本机文字转语音需要 Windows。")
    script = r"""
    $ErrorActionPreference = 'Stop'
    Add-Type -AssemblyName System.Speech
    $speech = [System.Speech.Synthesis.SpeechSynthesizer]::new()
    $voice = $speech.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.TwoLetterISOLanguageName -eq 'zh' } | Select-Object -First 1
    if (-not $voice) { throw 'No Chinese voice installed' }
    $speech.SelectVoice($voice.VoiceInfo.Name)
    $text = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::In.ReadToEnd()))
    $stream = [IO.MemoryStream]::new()
    $speech.SetOutputToWaveStream($stream)
    $speech.Speak($text)
    $speech.SetOutputToNull()
    [Console]::Write([Convert]::ToBase64String($stream.ToArray()))
    """
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
        input=base64.b64encode(text.encode("utf-8")), capture_output=True, check=True,
        timeout=20, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    return base64.b64decode(result.stdout, validate=True)
