"""跨平台控制台编码修正。

Windows 上 Python 的输出流编码可能来自旧 locale（如 GBK），而终端实际使用
UTF-8，导致中文显示为乱码。这里统一把 Windows 控制台代码页设为 65001，
并把 stdin/stdout/stderr 重配为 UTF-8；管道场景同样安全。
"""

import os
import sys


def enable_utf8() -> None:
    if os.name == "nt":
        try:
            import ctypes

            k32 = ctypes.windll.kernel32
            k32.SetConsoleCP(65001)
            k32.SetConsoleOutputCP(65001)
        except Exception:
            pass
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def safe_print(text: str = "") -> None:
    """在任意终端下尽量完整输出中文。"""
    try:
        print(text)
    except UnicodeEncodeError:
        data = (text + "\n").encode(sys.stdout.encoding or "utf-8", errors="replace")
        sys.stdout.buffer.write(data)
