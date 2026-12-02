"""一体化启动器：自动识别当前网络 -> 生成对应证书 -> 启动 HTTPS -> 打印可分享网址。

双击「一键启动.bat」即可。所有中文提示都放在本文件里（UTF-8），
避免批处理文件被 Windows 按 GBK 解码后出现乱码。
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORT = 8000
CERT_DIR = ROOT / "certs"
KEY = CERT_DIR / "key.pem"
CERT = CERT_DIR / "cert.pem"

os.chdir(ROOT)
sys.path.insert(0, str(ROOT))


def say(msg: str = "") -> None:
    print(msg, flush=True)


def detect_lan_ip() -> str:
    """优先复用 lan_url.py 的选路逻辑（会挑真正上网的网卡）。"""
    try:
        from lan_url import detect_lan_ip as _detect
        ip = _detect()
        if ip:
            return ip
    except Exception:
        pass
    for target in ("223.5.5.5", "8.8.8.8", "114.114.114.114"):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.5)
            s.connect((target, 80))
            ip = s.getsockname()[0]
            s.close()
            if ip and not ip.startswith("127."):
                return ip
        except OSError:
            pass
    return ""


def ensure_deps() -> bool:
    try:
        import langgraph  # noqa: F401
        import langgraph.checkpoint.sqlite  # noqa: F401
        import uvicorn  # noqa: F401
        return True
    except ImportError:
        say("  首次运行：正在补装 LangGraph 依赖，请稍候 ...")
        req = ROOT / "requirements-langgraph.txt"
        if not req.exists():
            say("  [错误] 找不到 requirements-langgraph.txt，无法自动补装。")
            return False
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", "-r", str(req)], cwd=ROOT
        )
        if result.returncode != 0:
            say("  [错误] 依赖安装失败，请检查网络后重试。")
            return False
        say("  依赖补装完成。")
        return True


def ensure_cert(ip: str) -> bool:
    try:
        import make_cert
        return make_cert.main_for(ip) == 0 and CERT.exists() and KEY.exists()
    except Exception as exc:
        say(f"  [错误] 证书生成异常：{type(exc).__name__}: {exc}")
        return False


def port_in_use(port: int) -> bool:
    s = socket.socket()
    s.settimeout(0.4)
    try:
        s.connect(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def free_port(port: int) -> bool:
    if not port_in_use(port):
        return True
    say("  8000 端口已被占用，正在关闭旧服务 ...")
    try:
        out = subprocess.run(
            ["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True
        ).stdout
        pids = set()
        for line in out.splitlines():
            parts = line.split()
            if (len(parts) >= 5 and parts[1].endswith(f":{port}")
                    and parts[3].upper() == "LISTENING" and parts[-1].isdigit()):
                pids.add(parts[-1])
        for pid in pids:
            info = subprocess.run(
                ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                capture_output=True, text=True,
            ).stdout.lower()
            if "python" in info:
                subprocess.run(["taskkill", "/PID", pid, "/F"], capture_output=True)
                say(f"  已关闭旧进程 PID {pid}")
    except Exception as exc:
        say(f"  [提示] 关闭旧进程时跳过：{type(exc).__name__}")
    return not port_in_use(port)


def main() -> int:
    say("=" * 72)
    say("  铁路信号智能体 · 一键启动（自动识别网络 + HTTPS 语音可用）")
    say("=" * 72)

    if not ensure_deps():
        return 1

    ip = detect_lan_ip()
    if not ip:
        say("  [警告] 未探测到局域网 IP，请确认电脑已连上 Wi-Fi。")
        ip = "127.0.0.1"

    if not ensure_cert(ip):
        return 1

    if not free_port(PORT):
        say("  [错误] 8000 端口仍被占用，请手动关闭占用程序后重试。")
        return 1

    local_url = f"https://127.0.0.1:{PORT}/"
    share_url = f"https://{ip}:{PORT}/" if ip != "127.0.0.1" else ""

    say("")
    say("-" * 72)
    say(f"  你自己打开：  {local_url}")
    if share_url:
        say(f"  发给好友：    {share_url}")
        say(f"  健康检查：    {share_url}api/health")
    say("-" * 72)
    say("  发给好友前确认四件事：")
    say("   1. 对方设备与你的电脑连同一个路由器/Wi-Fi")
    say("   2. 你的电脑防火墙已放行 8000 端口")
    say("   3. 对方首次打开提示证书不受信任时，点 高级 -> 继续前往")
    say("   4. 浏览器询问麦克风权限时点 允许")
    say("  这个黑窗口不要关；关掉服务就停了。按 Ctrl+C 停止。")
    say("=" * 72)

    out = ROOT / "runtime" / "share_url.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(share_url or local_url, encoding="utf-8")
    say(f"  本次网址已保存到：{out}")
    say("")

    try:
        import uvicorn
        uvicorn.run(
            "app.main:app",
            host="0.0.0.0",
            port=PORT,
            ssl_keyfile=str(KEY),
            ssl_certfile=str(CERT),
            log_level="info",
        )
    except KeyboardInterrupt:
        say("  服务已停止。")
    except Exception as exc:
        say(f"  [错误] 服务启动失败：{type(exc).__name__}: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
