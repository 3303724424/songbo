"""uvicorn 入口：``uvicorn app.main:app --reload``。

启动前会先探测端口。uvicorn 自带的报错是这样的：

    INFO:     Application startup complete.
    ERROR:    [Errno 10048] error while attempting to bind on address ('127.0.0.1', 8005)

它先打出"应用启动完成"再报绑定失败，很容易被误读成应用报错；而 10048 本身
也不告诉你是谁占的。这里在 import 阶段（uvicorn 绑定端口之前）做一次
只读 connect 探测，把人话提示打出来再退出。

探测只 connect 不 bind，不会干扰 uvicorn 自己的绑定。
需要绕过时设 ``SONGBO_SKIP_PORT_CHECK=1``。
"""

from __future__ import annotations

import os
import socket
import sys


def _listener_pid(port: int) -> str | None:
    """从 netstat 里找出监听该端口的 PID（只用于提示，失败就返回 None）。"""
    try:
        import subprocess

        out = subprocess.run(
            ["netstat", "-ano"], capture_output=True, text=True, timeout=5
        ).stdout
    except Exception:
        return None
    for line in out.splitlines():
        if "LISTENING" not in line or f":{port}" not in line:
            continue
        parts = line.split()
        if parts and parts[-1].isdigit():
            return parts[-1]
    return None


def _check_port(argv: list[str]) -> None:
    if os.environ.get("SONGBO_SKIP_PORT_CHECK") == "1":
        return
    if "--port" not in argv:
        return
    # --reload 时 uvicorn 的父进程会先建 socket 再拉起子进程 import 本模块，
    # 探测有可能撞上"自己"，被误判成端口被占。这个时序是 uvicorn 内部实现细节，
    # 不值得赌，所以 reload 模式直接跳过；该模式请用 run.ps1 -Task dev，
    # 它在启动前已经做过一次端口检查。
    if "--reload" in argv:
        return
    try:
        port = int(argv[argv.index("--port") + 1])
    except (ValueError, IndexError):
        return

    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.settimeout(0.5)
    try:
        occupied = probe.connect_ex(("127.0.0.1", port)) == 0
    except OSError:
        occupied = False
    finally:
        probe.close()
    if not occupied:
        return

    pid = _listener_pid(port)
    who = f"（占用进程 PID {pid}）" if pid else ""
    sys.stderr.write(
        f"\n[启动失败] 端口 {port} 已被占用{who}\n"
        f"  最常见原因：上一次的 uvicorn 没有退干净。\n"
        f"  两种处理：\n"
        f"    1) 释放端口：  .\\scripts\\run.ps1 -Task stop -Port {port}\n"
        f"    2) 换一个端口：… --port {port + 1}\n"
        f"  确认端口其实空闲、想跳过检查：set SONGBO_SKIP_PORT_CHECK=1\n\n"
    )
    # 这里在 import 阶段，uvicorn 会把 SystemExit 一路抛成 traceback，
    # 反而把提示淹掉。直接退出，只留上面那段人话。
    sys.stderr.flush()
    os._exit(1)


_check_port(sys.argv)

from .api import create_app  # noqa: E402

app = create_app()


if __name__ == "__main__":  # pragma: no cover
    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=False)
