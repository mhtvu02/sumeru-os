"""SUMERU CLI Bridge - 跨平台 CLI 控制层（中英文双语）.

目标：把"任一操作系统"的本地能力统一抽象为一套 CLI 命令。
实现方式：运行时探测宿主平台，通过适配器把统一命令映射到各平台原生实现。

支持的宿主：Windows / Linux / macOS。
设计上把"被控系统"封装为 Adapter，上层命令与平台无关，
因此新增平台只需增加一个 Adapter，无需改动命令层。

语言：默认中文，可用 `lang en` / `lang zh` 在运行时切换。
"""

import os
import platform
import subprocess
import sys

EXIT_MARKER = "__EXIT__"

# 双语消息表：所有面向用户的文本集中于此
MESSAGES = {
    "title": {"zh": "SUMERU CLI 控制层", "en": "SUMERU CLI CONTROL LAYER"},
    "hint": {"zh": "输入 help 查看命令，exit 退出。", "en": "Type help for commands, exit to quit."},
    "bye": {"zh": "再见。", "en": "Bye."},
    "unknown": {
        "zh": "未知命令: %s（输入 help 查看帮助）",
        "en": "Unknown command: %s (try 'help')",
    },
    "error": {"zh": "错误: %s", "en": "Error: %s"},
    "os": {
        "zh": "检测到平台适配器: %s",
        "en": "Detected platform adapter: %s",
    },
    "usage_exec": {
        "zh": "用法: exec <程序> [参数...]",
        "en": "Usage: exec <program> [args...]",
    },
    "usage_lang": {
        "zh": "用法: lang zh|en",
        "en": "Usage: lang zh|en",
    },
    "usage_macro": {
        "zh": "用法: macro define <名称> <命令>|<命令>... ; macro list ; macro run <名称>",
        "en": "Usage: macro define <name> <cmd>|<cmd>... ; macro list ; macro run <name>",
    },
    "usage_intent": {
        "zh": "用法: intent <名称> 或 intent list",
        "en": "Usage: intent <name> or intent list",
    },
    "lang_set": {
        "zh": "语言已切换为: 中文",
        "en": "Language set to: English",
    },
    "help": {
        "zh": (
            "SUMERU CLI 控制层\n"
            "  help            显示帮助\n"
            "  lang zh|en      切换语言（中文/English）\n"
            "  os              显示当前平台适配器\n"
            "  sysinfo         显示系统信息\n"
            "  ls|dir [path]   列出目录\n"
            "  exec <prog>     执行外部程序\n"
            "  macro ...       定义/列出/运行 组合宏\n"
            "  intent ...      运行/列出 意图模板\n"
            "  combinators     列出六类组合子\n"
            "  failure-modes   查看失败模式与兜底策略\n"
            "  blacklist       查看危险命令黑名单\n"
            "  exit            退出"
        ),
        "en": (
            "SUMERU CLI CONTROL LAYER\n"
            "  help            show this help\n"
            "  lang zh|en      switch language (Chinese/English)\n"
            "  os              show current platform adapter\n"
            "  sysinfo         show system information\n"
            "  ls|dir [path]   list directory\n"
            "  exec <prog>     run an external program\n"
            "  macro ...       define/list/run combinator macros\n"
            "  intent ...      run/list intent templates\n"
            "  combinators     list the six combinator types\n"
            "  failure-modes   show failure modes and fallbacks\n"
            "  blacklist       show dangerous-command blacklist\n"
            "  exit            quit"
        ),
    },
}

SYSINFO_LABELS = {
    "zh": {
        "platform": "平台",
        "platform_detail": "平台详情",
        "machine": "架构",
        "python": "Python 版本",
        "cpu_count": "CPU 核心数",
        "os_release": "系统版本",
    },
    "en": {
        "platform": "Platform",
        "platform_detail": "Platform detail",
        "machine": "Machine",
        "python": "Python",
        "cpu_count": "CPU count",
        "os_release": "OS release",
    },
}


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
        return sorted(os.listdir(path))[:50]

    def run(self, argv):
        p = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=30)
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
    """统一 CLI 控制层：把宿主 OS 映射为一组与平台无关的命令（双语）。"""

    def __init__(self, adapter: Adapter, lang: str = "zh"):
        self.adapter = adapter
        self.lang = lang if lang in ("zh", "en") else "zh"
        from control import ControlEngine
        self.engine = ControlEngine(self.dispatch, self.adapter, lang=self.lang)
        self.engine.register_defaults()

    def t(self, key: str, *args) -> str:
        """按当前语言取消息并格式化。"""
        template = MESSAGES[key][self.lang]
        return template % args if args else template

    def dispatch(self, line: str) -> str:
        parts = line.strip().split()
        if not parts:
            return ""
        cmd, args = parts[0].lower(), parts[1:]
        try:
            if cmd in ("help", "?"):
                return MESSAGES["help"][self.lang]
            if cmd == "lang":
                if not args or args[0].lower() not in ("zh", "en"):
                    return self.t("usage_lang")
                self.lang = args[0].lower()
                self.engine.lang = self.lang
                return self.t("lang_set")
            if cmd == "sysinfo":
                d = self.adapter.sysinfo()
                labels = SYSINFO_LABELS[self.lang]
                width = max(len(labels.get(k, k)) for k in d) + 2
                return "\n".join(
                    "%-*s %s" % (width, labels.get(k, k) + ":", v) for k, v in d.items()
                )
            if cmd == "os":
                return self.t("os", self.adapter.name)
            if cmd in ("ls", "dir"):
                path = args[0] if args else "."
                return "\n".join(self.adapter.list_dir(path))
            if cmd == "exec":
                if not args:
                    return self.t("usage_exec")
                rc, out, err = self.adapter.run(args)
                return "[exit=%d]\n%s%s" % (rc, out, err)
            if cmd == "combinators":
                return self._combinators()
            if cmd == "failure-modes":
                return self._failure_modes()
            if cmd == "blacklist":
                return self._blacklist()
            if cmd == "macro":
                return self._macro(args)
            if cmd == "intent":
                return self._intent(args)
            if cmd in ("exit", "quit"):
                return EXIT_MARKER
            return self.t("unknown", cmd)
        except Exception as e:
            return self.t("error", e)

    def _combinators(self) -> str:
        if self.lang == "zh":
            return (
                "六类组合子:\n"
                "  Sequence  顺序   seq a|b|c\n"
                "  Pipe      管道   pipe a|b\n"
                "  Parallel  并行   parallel a|b|c\n"
                "  Conditional 条件  if <pred> then <cmd> else <cmd>\n"
                "  Retry     重试   retry <cmd> <times>\n"
                "  Fallback  回退   fallback <cmd>|<cmd>"
            )
        return (
            "Six combinators:\n"
            "  Sequence   seq a|b|c\n"
            "  Pipe       pipe a|b\n"
            "  Parallel   parallel a|b|c\n"
            "  Conditional  if <pred> then <cmd> else <cmd>\n"
            "  Retry      retry <cmd> <times>\n"
            "  Fallback   fallback <cmd>|<cmd>"
        )

    def _failure_modes(self) -> str:
        from control import FAILURE_MODES
        return "\n".join(
            "触发: %s\n  一线: %s\n  兜底: %s" % row for row in FAILURE_MODES[self.lang]
        ) if self.lang == "zh" else "\n".join(
            "Trigger: %s\n  Fix: %s\n  Fallback: %s" % row for row in FAILURE_MODES[self.lang]
        )

    def _blacklist(self) -> str:
        from control import BLACKLIST
        header = "危险命令黑名单（组合控制层自动拦截）:" if self.lang == "zh" else "Dangerous command blacklist (auto-blocked):"
        return header + "\n" + "\n".join("  - %s" % reason for _, reason in BLACKLIST)

    def _macro(self, args) -> str:
        if not args:
            return self.t("usage_macro")
        sub = args[0].lower()
        if sub == "define":
            if len(args) < 3:
                return self.t("usage_macro")
            name, spec = args[1], " ".join(args[2:])
            node = self.engine.parse_macro(spec)
            self.engine.define_macro(name, node)
            return self.engine.t("macro_defined", name, len(spec.split("|")))
        if sub == "list":
            names = list(self.engine.macros.keys())
            header = self.engine.t("macro_list")
            return header + ("\n  " + "\n  ".join(names) if names else "\n  (empty)")
        if sub == "run":
            if len(args) < 2:
                return self.t("usage_macro")
            name = args[1]
            node = self.engine.macros.get(name)
            if not node:
                return self.t("macro_not_found", name)
            r = self.engine.run(node)
            return r.output or ("OK" if r.ok else "FAIL")
        return self.t("usage_macro")

    def _intent(self, args) -> str:
        if not args:
            return self.t("usage_intent")
        name = args[0]
        if name == "list":
            header = self.engine.t("intent_list")
            return header + "\n  " + "\n  ".join(sorted(set(self.engine.intents.keys())))
        node = self.engine.intents.get(name)
        if not node:
            return self.t("intent_not_found", name)
        r = self.engine.run(node)
        return r.output or ("OK" if r.ok else "FAIL")

    def help(self) -> str:
        return MESSAGES["help"][self.lang]


def interactive(lang: str = "zh"):
    ctrl = CliController(detect_adapter(), lang)
    print("%s  (platform=%s)" % (ctrl.t("title"), ctrl.adapter.name))
    print(ctrl.t("hint"))
    while True:
        try:
            line = input("sumeru> ")
        except (EOFError, KeyboardInterrupt):
            break
        out = ctrl.dispatch(line)
        if out == EXIT_MARKER:
            break
        if out:
            print(out)
    print(ctrl.t("bye"))


if __name__ == "__main__":
    interactive()
