"""自动探测本机局域网 IP，打印可以发给好友的网址。

换任何 Wi-Fi 都不用手改：路由规则会选出真正用于上网的那块网卡的 IP。
用法：
    .venv\\Scripts\\python.exe lan_url.py          # 打印网址
    .venv\\Scripts\\python.exe lan_url.py --file   # 同时写入 runtime/lan_url.txt
"""
from __future__ import annotations

import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORT = 8000


def detect_lan_ip() -> str:
    """用 UDP connect 触发系统选路，拿到真实联网网卡的 IP（不产生实际流量）。"""
    candidates = []
    for target in ("223.5.5.5", "8.8.8.8", "114.114.114.114"):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.5)
            s.connect((target, 80))
            ip = s.getsockname()[0]
            s.close()
            if ip and not ip.startswith("127.") and ip not in candidates:
                candidates.append(ip)
        except OSError:
            pass

    # 兜底：从主机名解析拿所有非回环地址
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127.") and ip not in candidates:
                candidates.append(ip)
    except OSError:
        pass

    def score(ip: str) -> tuple:
        # 优先 192.168 / 10 / 172.16-31 这类私有网段；避免虚拟网卡的 169.254
        if ip.startswith("192.168."):
            return (0, ip)
        if ip.startswith("10."):
            return (1, ip)
        if ip.startswith("172.") and 16 <= int(ip.split(".")[1]) <= 31:
            return (2, ip)
        return (3, ip)

    return sorted(candidates, key=score)[0] if candidates else ""


def main() -> int:
    ip = detect_lan_ip()
    https = "--https" in sys.argv
    scheme = "https" if https else "http"
    print("=" * 68)
    print(" 智能体访问地址（本机已监听 0.0.0.0，同网络均可访问）")
    print("=" * 68)
    print(f"  你自己：      {scheme}://127.0.0.1:{PORT}/")
    if ip:
        print(f"  平板/好友：   {scheme}://{ip}:{PORT}/")
        print(f"  健康检查：    {scheme}://{ip}:{PORT}/api/health")
        if https:
            print("  首次打开会提示证书不受信任：点「高级」→「继续前往」即可。")
            print("  必须用 HTTPS，否则平板/笔记本的浏览器会禁用麦克风。")
        else:
            print("  条件：对方必须和你的电脑连同一个路由器，且防火墙已放行 8000。")
            print("  需要语音输入请改用 start_https_windows.bat 启动。")
        if "--file" in sys.argv:
            out = ROOT / "runtime" / "lan_url.txt"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(f"{scheme}://{ip}:{PORT}/\n", encoding="utf-8")
            print(f"  已写入：      {out}")
    else:
        print("  [!] 没探测到局域网 IP，请检查是否已连接 Wi-Fi，或用 ipconfig 手动查 IPv4。")
    print("=" * 68)
    return 0 if ip else 1


if __name__ == "__main__":
    raise SystemExit(main())
