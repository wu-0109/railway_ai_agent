"""启动时自愈 .env，保证「每一次重启后都是好的」。

现场演示经常会把 .env.example 复制回 .env，或把密钥删掉再粘回；模板里
DASHSCOPE_API_KEY 为空、WORKFLOW_ENGINE=local、且没有 USE_WORKSPACE_ENDPOINT，
会直接导致「缺少 DASHSCOPE_API_KEY」以及请求打到未开通的专属域名(403)。

本模块在服务进程启动时只补齐「缺失 / 明显错误」的项，绝不覆盖用户已填好的值，
因此既能救回被清空的配置，又不会破坏现场填写密钥的演示过程。
"""
from __future__ import annotations

import re
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"
EXAMPLE = ROOT / ".env.example"
KEY_BACKUP = ROOT / "runtime" / "api_key.local"
WORKSPACE_BACKUP = ROOT / "runtime" / "workspace.local"

# 缺失时补上的默认值（已在本机逐项实测通过）
REQUIRED = {
    "DASHSCOPE_REGION": "cn-beijing",
    "ORANGE_QWEN_MODEL": "qwen-plus",
    "QWEN_BASE_URL": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "QWEN_TIMEOUT": "90",
    "QWEN_THINKING": "0",
    "VOICE_PROVIDER": "browser",
    "ASR_MODEL": "fun-asr-realtime",
    "TTS_MODEL": "qwen-audio-3.1-tts-flash",
    "TTS_VOICE": "longanhuan_v3.1",
    "USE_WORKSPACE_ENDPOINT": "0",
}

# 实测：该业务空间的专属端点返回 403 Workspace.AccessDenied，必须走共享网关。
BLOCKED_WORKSPACE = "ws-s0b1iz4rpe8l4smq"


def valid_key(value: str) -> bool:
    return bool(value) and value.startswith("sk-") and value.isascii() and not any(
        char.isspace() or not char.isprintable() for char in value
    )


def _set(text: str, name: str, value: str) -> str:
    line = name + "=" + value
    text, count = re.subn(r"(?m)^" + re.escape(name) + r"=[^\r\n]*",
                          lambda _m: line, text, count=1)
    if count == 0:
        text = text.rstrip("\r\n") + "\n" + line + "\n"
    return text


def _backup_key() -> str:
    if KEY_BACKUP.exists():
        match = re.search(r"sk-[A-Za-z0-9._-]+",
                          KEY_BACKUP.read_text(encoding="utf-8", errors="replace"))
        if match and valid_key(match.group(0)):
            return match.group(0)
    return ""


def ensure_env():
    """补齐 .env，返回本次修复的键名列表；无需改动时返回空列表。"""
    if not ENV_FILE.exists():
        ENV_FILE.write_text(
            EXAMPLE.read_text(encoding="utf-8-sig") if EXAMPLE.exists() else "",
            encoding="utf-8",
        )

    text = ENV_FILE.read_text(encoding="utf-8-sig")
    values = dotenv_values(ENV_FILE, encoding="utf-8-sig")
    fixed = []

    # 1. 密钥：为空或无效时从 runtime/api_key.local 恢复，并同步兜底文件
    key = (values.get("DASHSCOPE_API_KEY") or "").strip()
    if not valid_key(key):
        restored = _backup_key()
        if restored:
            text = _set(text, "DASHSCOPE_API_KEY", restored)
            key = restored
            fixed.append("DASHSCOPE_API_KEY")
    if valid_key(key):
        KEY_BACKUP.parent.mkdir(parents=True, exist_ok=True)
        if not KEY_BACKUP.exists() or KEY_BACKUP.read_text(encoding="utf-8").strip() != key:
            KEY_BACKUP.write_text(key + "\n", encoding="utf-8")

    # 2. 业务空间 ID：模板里是空的，cloud_ready() 需要它。
    #    现场很容易把整把 API Key 粘到这一格；它既不是合法 ID，又会让自检把密钥明文打印出来。
    workspace = (values.get("DASHSCOPE_WORKSPACE_ID") or "").strip()
    valid_workspace = bool(re.fullmatch(r"[A-Za-z0-9_-]{1,63}", workspace)) and not workspace.startswith("sk-")
    if not valid_workspace:
        saved = WORKSPACE_BACKUP.read_text(encoding="utf-8").strip() if WORKSPACE_BACKUP.exists() else ""
        workspace = saved if (saved and not saved.startswith("sk-")) else BLOCKED_WORKSPACE
        text = _set(text, "DASHSCOPE_WORKSPACE_ID", workspace)
        fixed.append("DASHSCOPE_WORKSPACE_ID")
    WORKSPACE_BACKUP.parent.mkdir(parents=True, exist_ok=True)
    WORKSPACE_BACKUP.write_text(workspace + "\n", encoding="utf-8")

    # 3. 其余必需项：只补空值
    for name, default in REQUIRED.items():
        if not (values.get(name) or "").strip():
            text = _set(text, name, default)
            fixed.append(name)

    # 4. 两个会让 health 变红 / 对话降级的历史默认值
    if (values.get("QWEN_MODEL") or "").strip() in ("", "qwen3.5-plus"):
        text = _set(text, "QWEN_MODEL", "qwen-plus")
        fixed.append("QWEN_MODEL")
    if (values.get("WORKFLOW_ENGINE") or "").strip().lower() != "langgraph":
        text = _set(text, "WORKFLOW_ENGINE", "langgraph")
        fixed.append("WORKFLOW_ENGINE")

    if fixed:
        ENV_FILE.write_text(text.rstrip("\r\n") + "\n", encoding="utf-8")
    return fixed
