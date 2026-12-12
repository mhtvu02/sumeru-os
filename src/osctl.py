"""SUMERU CLI Bridge - 跨平台 CLI 控制层.

目标：把"任一操作系统"的本地能力统一抽象为一套 CLI 命令。
实现方式：运行时探测宿主平台，通过适配器把统一命令映射到各平台原生实现。

支持的宿主：Windows / Linux / macOS。
设计上把"被控系统"封装为 Adapter，上层命令与平台无关，
因此新增平台只需增加一个 Adapter，无需改动命令层。
"""

import os
import platform
import shutil
import subprocess
import sys


def detect_platform() -> str:
    s = platform.system().lower()
    if s.startswith("win"):
        return "windows"
    if s.startswith("darwin"):
        return "macos"
    if s.startswith("linux"):
        return "linux"
    return "unknown"


class Adapter:
    """平台适配器基类：把宿主 OS 能力映射为统一方法。"""

    def __init__(self):
        self.name = "generic"
        self.os_name = platform.platform()

    def sysinfo(self):
        return {
            "platform": self.name,
            "platform_detail": self.os_name,
            "machine": platform.machine(),
            "python": platform.python_version(),
            "cpu_count": os.cpu_count(),
        }

    def list_dir(self, path="."):
        import os as _os
        return sorted(_os.listdir(path))[:50]

    def run(self, argv):
        import subprocess as sp
        p = sp.run(argv, capture_output=True, text=True, errors="replace", timeout=30)
        return p.returncode, (p.stdout or ""), (p.stderr or "")


class WindowsAdapter(Adapter):
    def __init__(self):
        super().__init__()
        self.name = "windows"
        self.shell = ["cmd", "/c"]

    def sysinfo(self):
        d = super().sysinfo()
        d["os_release"] = sys.getwindowsversion().major if hasattr(sys, "getwindowsversion") else "?"
        return d


class LinuxAdapter(Adapter):
    def __init__(self):
        super().__init__()
        self.name = "linux"


class DarwinAdapter(Adapter):
    def __init__(self):
        super().__init__()
        self.name = "darwin"


def detect_adapter() -> Adapter:
    p = sys.platform
    if p.startswith("win"):
        return WindowsAdapter()
    if p == "darwin":
        return DarwinAdapter()
    return LinuxAdapter()


class CliController:
    """统一 CLI 控制层：把宿主 OS 映射为一组与平台无关的命令。"""

    def __init__(self, adapter: Adapter):
        self.adapter = adapter

    def dispatch(self, line: str) -> str:
        parts = line.strip().split()
        if not parts:
            return ""
        cmd, args = parts[0].lower(), parts[1:]
        try:
            if cmd in ("help", "?"):
                return self._help()
            if cmd == "sysinfo":
                d = self.adapter.sysinfo()
                return "\n".join("%-14s %s" % (k + ":", v) for k, v in d.items())
            if cmd == "os":
                return "detected platform adapter: %s" % self.adapter.name
            if cmd in ("ls", "dir"):
                path = args[0] if args else "."
                return "\n".join(self.adapter.list_dir(path))
            if cmd == "exec":
                if not args:
                    return "usage: exec <program> [args...]"
                rc, out, err = self.adapter.run(args)
                return "[exit=%d]\n%s%s" % (rc, out, err)
            if cmd in ("exit", "quit"):
                return "__EXIT__"
            return "unknown command: %s (try 'help')" % cmd
        except Exception as e:
            return "error: %s" % e

    @staticmethod
    def _help():
        return (
            "SUMERU CLI CONTROL LAYER\n"
            "  help            显示帮助\n"
            "  os              显示当前平台适配器\n"
            "  sysinfo         显示系统信息\n"
            "  ls|dir [path]   列出目录\n"
            "  exec <prog>     执行外部程序\n"
            "  exit            退出"
        )


def interactive():
    ctrl = CliController(detect_adapter())
    print("SUMERU CLI CONTROL LAYER  (platform=%s)" % ctrl.adapter.name)
    print("输入 help 查看命令，exit 退出。")
    while True:
        try:
            line = input("sumeru> ")
        except (EOFError, KeyboardInterrupt):
            break
        out = ctrl.dispatch(line)
        if out == "__EXIT__":
            break
        if out:
            print(out)
    print("bye.")


if __name__ == "__main__":
    interactive()
