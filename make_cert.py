"""自动生成 HTTPS 自签证书（含当前局域网 IP），供比赛现场让平板/笔记本使用麦克风。

每次启动都会检查：如果证书里的 IP 和当前不一致就重新生成，无需手动维护。
依赖 cryptography（requirements.txt 已含 dashscope 等，cryptography 通常随环境具备）。
"""
from __future__ import annotations

import ipaddress
import socket
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CERT_DIR = ROOT / "certs"
CERT = CERT_DIR / "cert.pem"
KEY = CERT_DIR / "key.pem"


def detect_lan_ip() -> str:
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
    return "127.0.0.1"


def cert_contains_ip(ip: str) -> bool:
    if not CERT.exists():
        return False
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes
        cert = x509.load_pem_x509_certificate(CERT.read_bytes())
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        return ipaddress.ip_address(ip) in san.get_values_for_type(x509.IPAddress)
    except Exception:
        return False


def generate(ip: str) -> bool:
    """优先用 cryptography 生成；失败则退回 openssl 命令行。"""
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        subject = issuer = x509.Name([
            x509.NameAttribute(NameOID.COMMON_NAME, "railway-agent-local"),
        ])
        now = datetime.now(timezone.utc)
        cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1))
            .not_valid_after(now + timedelta(days=3650))
            .add_extension(
                x509.SubjectAlternativeName([
                    x509.DNSName("localhost"),
                    x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
                    x509.IPAddress(ipaddress.ip_address(ip)),
                ]),
                critical=False,
            )
            .sign(key, hashes.SHA256())
        )
        CERT_DIR.mkdir(parents=True, exist_ok=True)
        KEY.write_bytes(key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        ))
        CERT.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        return True
    except Exception as exc:
        print(f"  [警告] cryptography 生成失败：{type(exc).__name__}: {exc}，改用 openssl")
        CERT_DIR.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
             "-keyout", str(KEY), "-out", str(CERT), "-days", "3650",
             "-subj", "/CN=railway-agent-local",
             "-addext", f"subjectAltName=DNS:localhost,IP:127.0.0.1,IP:{ip}"],
            capture_output=True, text=True,
        )
        return result.returncode == 0


def main_for(ip: str) -> int:
    """按指定 IP 确保证书有效（供 launch.py 调用，避免两处探测结果不一致）。"""
    ip = ip or detect_lan_ip()
    if cert_contains_ip(ip):
        print(f"  证书已就绪，覆盖当前 IP {ip}")
        return 0
    print(f"  生成 HTTPS 证书（覆盖 127.0.0.1 / {ip}）...")
    if generate(ip):
        print("  证书已生成：certs/cert.pem + certs/key.pem")
        return 0
    print("  [错误] 证书生成失败，HTTPS 无法启动。")
    return 1


def main() -> int:
    return main_for(detect_lan_ip())


if __name__ == "__main__":
    raise SystemExit(main())
