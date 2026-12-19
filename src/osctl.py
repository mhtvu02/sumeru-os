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
import time

from console import enable_utf8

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
    "usage_agent": {
        "zh": "用法: agent | agent list | agent tree | agent switch <名称> | agent create <名称> <角色> <all|动词[:作用域],...> [delegate <父主体>] | agent grant <名称> <动词[:作用域],...> | agent revoke <名称> <动词> | agent restore <名称> <动词>",
        "en": "Usage: agent | agent list | agent tree | agent switch <name> | agent create <name> <role> <all|verb[:scope],...> [delegate <parent>] | agent grant <name> <verb[:scope],...> | agent revoke <name> <verb> | agent restore <name> <verb>",
    },
    "agent_granted": {"zh": "已向主体 %s 授予 %d 项能力: %s", "en": "Granted capabilities to subject %s: %d (%s)"},
    "agent_grant_noop": {"zh": "主体 %s 已具备这些能力（或为全权主体）", "en": "Subject %s already has these capabilities (or is all-powerful)"},
    "agent_revoked": {"zh": "已撤销主体 %s 的权限: %s（含后代级联）", "en": "Revoked permission on subject %s: %s (cascade to descendants)"},
    "agent_revoke_noop": {"zh": "主体 %s 没有权限: %s", "en": "Subject %s has no permission: %s"},
    "agent_restored": {"zh": "已恢复主体 %s 的权限: %s", "en": "Restored permission on subject %s: %s"},
    "agent_restore_noop": {"zh": "主体 %s 没有被撤销的权限: %s", "en": "Subject %s has no revoked permission: %s"},
    "agent_delegation_denied": {"zh": "委托被拒绝: %s", "en": "Delegation denied: %s"},
    "agent_tree_title": {"zh": "主体委托树（缩进表示委托链）:", "en": "Subject delegation tree (indent = delegation chain):"},
    "agent_switched": {"zh": "已切换到主体: %s", "en": "Switched to subject: %s"},
    "agent_not_found": {"zh": "主体不存在: %s", "en": "Subject not found: %s"},
    "agent_created": {"zh": "已注册主体: %s (角色=%s)", "en": "Registered subject: %s (role=%s)"},
    "agent_list_title": {"zh": "已注册主体（当前=%s）:", "en": "Registered subjects (current=%s):"},
    "capabilities_title": {"zh": "当前主体 %s 可执行的命令:", "en": "Commands allowed for subject %s:"},
    "capabilities_all": {"zh": "ALL（全权）", "en": "ALL (full privileges)"},
    "audit_title": {"zh": "审计日志（最近 %d 条）:", "en": "Audit log (last %d):"},
    "usage_audit": {
        "zh": "用法: audit [n] | audit verify | audit stats | audit agent <名称> | audit cmd <前缀> | audit ok|deny",
        "en": "Usage: audit [n] | audit verify | audit stats | audit agent <name> | audit cmd <prefix> | audit ok|deny",
    },
    "audit_stats_title": {"zh": "审计统计:", "en": "Audit statistics:"},
    "audit_stats_line": {
        "zh": "  总数=%d  成功=%d  失败=%d  拒绝=%d",
        "en": "  total=%d  ok=%d  failed=%d  denied=%d",
    },
    "audit_stats_agents": {"zh": "  按主体: %s", "en": "  by subject: %s"},
    "audit_verify_ok": {
        "zh": "审计哈希链完整：已校验 %d 条，legacy 无哈希 %d 条。",
        "en": "Audit hash chain intact: %d verified, %d legacy entries without hash.",
    },
    "audit_verify_fail": {
        "zh": "审计哈希链被破坏：第 %s 条（%s）。",
        "en": "Audit hash chain broken at entry %s (%s).",
    },
    "usage_moss": {
        "zh": "用法: moss <问题>   （如 moss 你是谁 / moss 现在几点）",
        "en": "Usage: moss <question>   (e.g. moss who are you / moss what time)",
    },
    "usage_mission": {
        "zh": "用法: mission [--dry-run] <目标>   （如 mission 全面检查系统）",
        "en": "Usage: mission [--dry-run] <goal>   (e.g. mission do a full system check)",
    },
    "usage_llm": {
        "zh": "用法: llm | llm providers | llm set provider|model|key|base_url|timeout|header <值> | llm unset header <k> | llm test | llm ask <问题> | llm reset",
        "en": "Usage: llm | llm providers | llm set provider|model|key|base_url|timeout|header <v> | llm unset header <k> | llm test | llm ask <q> | llm reset",
    },
    "llm_set_ok": {"zh": "已设置: %s = %s", "en": "Set: %s = %s"},
    "llm_reset_ok": {"zh": "已重置 LLM 配置（环境变量仍生效）。", "en": "LLM config reset (env vars still apply)."},
    "llm_unknown_provider": {"zh": "未知 provider: %s（输入 llm providers 查看支持列表）", "en": "Unknown provider: %s (type 'llm providers' for the list)"},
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
            "  version         显示 SUMERU 版本\n"
            "  agent ...       主体身份 / 切换 / 注册 / 委托树（Agent 一等公民）\n"
            "                  create/grant/revoke/restore；能力可写 ls:. 限定作用域\n"
            "  audit [n]       查看审计日志（默认最近 20 条）\n"
            "  audit verify    校验审计哈希链是否被篡改\n"
            "  audit stats     审计统计（总数/成功/失败/拒绝/按主体）\n"
            "  capabilities    查看当前主体的可执行命令\n"
            "  moss <问>       与 MOSS 对话（人格 / 时间 / 能力）\n"
            "  mission <目标>  让 MOSS 分解目标并自主编排执行\n"
            "  status          MOSS 态势汇总（平台/主体/审计）\n"
            "  llm ...         Free-LLM 多厂商接入路由（配置/测试/提问，密钥脱敏）\n"
            "  exit            退出\n"
            "  ───────────────\n"
            "  也可直接用自然语言，MOSS 会理解你的意图（如『帮我看看系统信息』）"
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
            "  version         show SUMERU version\n"
            "  agent ...       subject identity / switch / register / delegation tree\n"
            "                  create/grant/revoke/restore; scoped caps like ls:.\n"
            "  audit [n]       view audit log (last 20 by default)\n"
            "  audit verify    verify the audit hash chain for tampering\n"
            "  audit stats     audit statistics (total/ok/failed/denied/by subject)\n"
            "  capabilities    view commands the current subject may run\n"
            "  moss <q>        talk to MOSS (identity / time / capabilities)\n"
            "  mission <goal>  let MOSS decompose a goal and orchestrate execution\n"
            "  status          MOSS situational summary (platform/subject/audit)\n"
            "  llm ...         Free-LLM multi-provider router (config/test/ask, key masked)\n"
            "  exit            quit\n"
            "  ---------------\n"
            "  You may also type plain natural language; MOSS will interpret your intent"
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
        self.shell = None  # 子类可设为 ["cmd","/c"] 等，内建命令需经 shell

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
        argv = list((self.shell or []) + list(argv))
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

    def __init__(self, adapter: Adapter, lang: str = "zh", audit_path: str = None):
        self.adapter = adapter
        self.lang = lang if lang in ("zh", "en") else "zh"
        from control import ControlEngine
        from agent import get_agent, AuditLog
        if audit_path is None:
            root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            audit_path = os.path.join(root, "build", "audit.log")
        self.audit = AuditLog(path=audit_path)
        self.current_agent_name = "user"
        # 引擎的分发器是 _execute（叶子执行器），所有动作统一经 choke point：
        # guard 黑名单 → 能力边界 → 执行 → 审计，确保 exec 等无法绕过安全检查。
        self.engine = ControlEngine(self._execute, self.adapter, lang=self.lang,
                                    agent=get_agent("user"), audit=self.audit)
        self.engine.register_defaults()

    def t(self, key: str, *args) -> str:
        """按当前语言取消息并格式化。"""
        template = MESSAGES[key][self.lang]
        return template % args if args else template

    def dispatch(self, line: str) -> str:
        """顶层入口：处理元命令；其余动作统一交由引擎 choke point
        （guard 黑名单 → 能力边界 → 执行 → 审计），确保不可绕过。"""
        parts = line.strip().split()
        if not parts:
            return ""
        cmd, args = parts[0].lower(), parts[1:]
        try:
            # ---- 元命令：不涉及受管控动作，直接处理 ----
            if cmd in ("help", "?"):
                return MESSAGES["help"][self.lang]
            if cmd == "lang":
                if not args or args[0].lower() not in ("zh", "en"):
                    return self.t("usage_lang")
                self.lang = args[0].lower()
                self.engine.lang = self.lang
                return self.t("lang_set")
            if cmd in ("version", "ver"):
                from config import OS_NAME, OS_VERSION
                return "%s %s / MOSS resident kernel / codeflow stream" % (
                    OS_NAME, OS_VERSION)
            if cmd == "plan":
                return self._mission("--dry-run " + " ".join(args))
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
            if cmd == "agent":
                return self._agent(args)
            if cmd == "audit":
                return self._audit(args)
            if cmd == "capabilities":
                return self._capabilities()
            if cmd == "moss":
                return self._moss(" ".join(args))
            if cmd == "mission":
                return self._mission(" ".join(args))
            if cmd == "status":
                return self._status()
            if cmd == "llm":
                return self._llm(args)
            if cmd in ("exit", "quit"):
                return EXIT_MARKER
            # ---- 已知动作命令：经 choke point（guard + 能力 + 审计）----
            if cmd in ("os", "sysinfo", "ls", "dir", "exec"):
                r = self.engine.dispatch_atom(line)
                if not r.ok:
                    return r.output or r.error or "FAIL"
                return r.output or "OK"
            # ---- 其余输入：先走 MOSS 自然语言理解（NL -> 命令/意图）----
            from moss import Moss
            u = Moss(self.lang).understand(line)
            if u["kind"] == "unknown":
                return u["narration"]
            return self._dispatch_resolved(u)
        except Exception as e:
            return self.t("error", e)

    def _dispatch_resolved(self, u: dict) -> str:
        """把 MOSS 解析出的意图落地执行，并前置旁白。"""
        kind, target = u["kind"], u["target"]
        narr = u.get("narration", "")
        if kind == "command":
            out = self.dispatch(target)
        elif kind == "intent":
            out = self._intent([target])
        elif kind == "lang":
            out = self.dispatch("lang " + target)
        elif kind == "meta":
            mapping = {
                "help": lambda: self.dispatch("help"),
                "version": lambda: self.dispatch("version"),
                "status": lambda: self._status(),
                "moss_intro": lambda: self._moss_intro(),
                "combinators": lambda: self._combinators(),
                "failure-modes": lambda: self._failure_modes(),
                "blacklist": lambda: self._blacklist(),
                "audit": lambda: self._audit([]),
                "audit_verify": lambda: self._audit(["verify"]),
                "audit_stats": lambda: self._audit(["stats"]),
                "capabilities": lambda: self._capabilities(),
                "agent": lambda: self._agent([]),
                "macro": lambda: self._macro(["list"]),
                "intent": lambda: self._intent(["list"]),
                "llm": lambda: self._llm([]),
                "exit": lambda: EXIT_MARKER,
            }
            fn = mapping.get(target)
            out = fn() if fn else narr
        else:
            out = narr
        if out == EXIT_MARKER:
            return EXIT_MARKER
        return (narr + "\n" + out) if (narr and out) else (out or narr)

    def _execute(self, line: str) -> str:
        """执行单条动作命令的实际逻辑（被引擎 choke point 调用）。"""
        parts = line.strip().split()
        if not parts:
            return ""
        cmd, args = parts[0].lower(), parts[1:]
        if cmd == "os":
            return self.t("os", self.adapter.name)
        if cmd == "sysinfo":
            d = self.adapter.sysinfo()
            labels = SYSINFO_LABELS[self.lang]
            width = max(len(labels.get(k, k)) for k in d) + 2
            return "\n".join(
                "%-*s %s" % (width, labels.get(k, k) + ":", v) for k, v in d.items()
            )
        if cmd in ("ls", "dir"):
            path = args[0] if args else "."
            return "\n".join(self.adapter.list_dir(path))
        if cmd == "exec":
            if not args:
                return self.t("usage_exec")
            rc, out, err = self.adapter.run(args)
            return "[exit=%d]\n%s%s" % (rc, out, err)
        return self.t("unknown", cmd)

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
            if r.ok:
                return r.output or "OK"
            return r.output or r.error or "FAIL"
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

    def _agent(self, args) -> str:
        from agent import (get_agent, list_agents, register_agent, grant_capability,
                           AGENT_REGISTRY, DelegationError)
        if not args:
            return get_agent(self.current_agent_name).describe(self.lang)
        sub = args[0].lower()
        if sub == "list":
            lines = [self.t("agent_list_title", self.current_agent_name)]
            for name in list_agents():
                a = AGENT_REGISTRY[name]
                cur = "  <= 当前" if self.lang == "zh" and name == self.current_agent_name else (
                    "  <= current" if name == self.current_agent_name else "")
                chain = " -> ".join(a.delegation_chain())
                lines.append("  %s [%s] chain=%s%s" % (name, a.role, chain, cur))
            return "\n".join(lines)
        if sub == "tree":
            lines = [self.t("agent_tree_title")]

            def walk(name, depth, seen):
                a = AGENT_REGISTRY.get(name)
                if not a or name in seen:
                    return
                seen.add(name)
                caps = "ALL" if a.capabilities is None else "%d caps" % len(a.capabilities)
                lines.append("  " + "  " * depth + "%s [%s, %s]" % (name, a.role, caps))
                for child in sorted(a.children(), key=lambda x: x.name):
                    walk(child.name, depth + 1, seen)

            roots = [n for n in list_agents()
                     if not AGENT_REGISTRY[n].delegate_of
                     or AGENT_REGISTRY[n].delegate_of not in AGENT_REGISTRY]
            for r in roots:
                walk(r, 0, set())
            return "\n".join(lines)
        if sub == "switch":
            if len(args) < 2:
                return self.t("usage_agent")
            name = args[1]
            a = get_agent(name)
            if not a:
                return self.t("agent_not_found", name)
            self.current_agent_name = name
            self.engine.set_agent(a)
            return self.t("agent_switched", name)
        if sub == "create":
            # agent create <name> <role> <all|v1,v2,...> [delegate <parent>]
            if len(args) < 4:
                return self.t("usage_agent")
            name, role, caps_spec = args[1], args[2], args[3]
            delegate_of = None
            rest = args[4:]
            if rest and rest[0].lower() == "delegate" and len(rest) > 1:
                delegate_of = rest[1]
            caps = None if caps_spec.lower() == "all" else [
                c.strip() for c in caps_spec.split(",") if c.strip()
            ]
            try:
                register_agent(name, role, caps, delegate_of=delegate_of)
            except DelegationError as e:
                return self.t("agent_delegation_denied", str(e))
            return self.t("agent_created", name, role)
        if sub == "grant":
            if len(args) < 3:
                return self.t("usage_agent")
            name = args[1]
            caps_spec = " ".join(args[2:])
            caps = [c.strip() for c in caps_spec.split(",") if c.strip()]
            try:
                added = grant_capability(name, caps)
            except DelegationError as e:
                return self.t("agent_delegation_denied", str(e))
            if not added:
                return self.t("agent_grant_noop", name)
            return self.t("agent_granted", name, added, ", ".join(caps))
        if sub == "revoke":
            if len(args) < 3:
                return self.t("usage_agent")
            name, verb = args[1], args[2].lower()
            a = get_agent(name)
            if not a:
                return self.t("agent_not_found", name)
            if not a.revoke(verb):
                return self.t("agent_revoke_noop", name, verb)
            return self.t("agent_revoked", name, verb)
        if sub == "restore":
            if len(args) < 3:
                return self.t("usage_agent")
            name, verb = args[1], args[2].lower()
            a = get_agent(name)
            if not a:
                return self.t("agent_not_found", name)
            if not a.restore(verb):
                return self.t("agent_restore_noop", name, verb)
            return self.t("agent_restored", name, verb)
        return self.t("usage_agent")

    def _audit(self, args) -> str:
        if args and args[0].lower() in ("stats", "stat"):
            st = self.audit.stats()
            agents = ", ".join("%s=%d" % (k, v)
                               for k, v in sorted(st["agents"].items()))
            return "\n".join([
                self.t("audit_stats_title"),
                self.t("audit_stats_line", st["total"], st["ok"],
                       st["failed"], st["denied"]),
                self.t("audit_stats_agents", agents or "-"),
            ])
        if args and args[0].lower() in ("verify", "chain"):
            ok, st = self.audit.verify()
            if ok:
                out = self.t("audit_verify_ok", st["hashed"], st["legacy"])
            else:
                out = self.t("audit_verify_fail", st.get("broken_at"), st.get("reason"))
            self.audit.record(self.current_agent_name, "audit verify", ok,
                              "verified" if ok else "tampered",
                              delegation=self.engine.agent.delegation_chain()
                              if self.engine.agent else [])
            return out
        n = 20
        filt_agent = None
        filt_cmd = None
        filt_ok = None
        i = 0
        while i < len(args):
            a = args[i].lower()
            if a == "agent" and i + 1 < len(args):
                filt_agent = args[i + 1]; i += 2; continue
            if a == "cmd" and i + 1 < len(args):
                filt_cmd = args[i + 1]; i += 2; continue
            if a in ("ok", "deny"):
                filt_ok = (a == "ok"); i += 1; continue
            if a.isdigit():
                n = max(1, min(200, int(a))); i += 1; continue
            i += 1
        recs = self.audit.filter(agent=filt_agent, cmd=filt_cmd, ok=filt_ok)
        lines = [self.t("audit_title", n)]
        shown = recs[-n:]
        if not shown:
            return lines[0] + "\n" + ("（无匹配记录）" if self.lang == "zh" else "(no matching records)")
        out_lines = []
        for r in shown:
            mark = "OK " if r["ok"] else "DENY" if r["note"].startswith(("denied", "拦截", "blocked", "危险")) else "FAIL"
            chain = " -> ".join(r["chain"]) if r.get("chain") else r["agent"]
            out_lines.append("[%s] %s %s  %s%s" % (
                r["t"], mark, chain, r["cmd"],
                ("  (%s)" % r["note"]) if r["note"] else ""))
        return lines[0] + "\n" + "\n".join(out_lines)

    def _capabilities(self) -> str:
        from agent import get_agent
        a = get_agent(self.current_agent_name)
        title = self.t("capabilities_title", self.current_agent_name)
        if a.capabilities is None:
            out = title + "\n  " + self.t("capabilities_all")
            if a.denied:
                out += "\n  denied: " + ", ".join(sorted(a.denied))
            return out
        lines = [title, "  " + (", ".join(sorted(a.capabilities)) or "(none)")]
        if a._temp_capabilities:
            lines.append("  temp: " + ", ".join(sorted(a._temp_capabilities)))
        if a.denied:
            lines.append("  denied: " + ", ".join(sorted(a.denied)))
        return "\n".join(lines)

    def _moss(self, question: str) -> str:
        from moss import Moss
        m = Moss(self.lang)
        if not question.strip():
            return self.t("usage_moss")
        q = question.lower()
        if any(k in question for k in ("你是谁", "介绍", "你叫什么", "自我介绍")) or \
                any(k in q for k in ("who are you", "introduce", "your name", "what are you")):
            return m.introduce()
        if any(k in question for k in ("几点", "时间", "现在时间")) or \
                any(k in q for k in ("time", "what time", "clock")):
            return m.line(m.say("time", time.strftime("%Y-%m-%d %H:%M:%S")))
        if any(k in question for k in ("能做什么", "能力", "会什么", "功能")) or \
                any(k in q for k in ("capabilities", "what can you do", "abilities")):
            return self._capabilities() + "\n" + m.line(
                "可输入 mission <目标> 让我自主编排执行。" if self.lang == "zh"
                else "Try 'mission <goal>' to let me orchestrate execution.")
        fallback = ("我是 MOSS。你可以用自然语言描述需求，或用 mission <目标> 让我分解执行；"
                    "输入 help 查看全部命令。" if self.lang == "zh" else
                    "I am MOSS. Describe your need in plain language, or use "
                    "'mission <goal>' and I will decompose and execute it; type 'help' for all commands.")
        return m.line(fallback)

    def _moss_intro(self) -> str:
        from moss import Moss
        return Moss(self.lang).introduce()

    def _mission(self, goal: str) -> str:
        from moss import Moss
        m = Moss(self.lang)
        goal = (goal or "").strip()
        dry = False
        if goal.startswith("--dry-run "):
            dry = True
            goal = goal[len("--dry-run "):].strip()
        elif goal.startswith("dry-run "):
            dry = True
            goal = goal[len("dry-run "):].strip()
        elif goal.startswith("dry "):
            dry = True
            goal = goal[len("dry "):].strip()
        if not goal.strip():
            return self.t("usage_mission")
        plan = m.plan(goal)
        lines = [plan["narration"]]
        if plan.get("empty"):
            self.audit.record(self.current_agent_name, "mission " + goal, False, "plan_empty", delegation=self.engine.agent.delegation_chain() if self.engine.agent else [])
            return plan["narration"]
        plan_desc = "intent=" + plan.get("intent") if "intent" in plan else ("spec=" + plan.get("spec") if "spec" in plan else ("steps=" + "|".join(plan.get("steps", []))))
        # Dry-run：仅展示计划，并写入 PLAN 审计
        if dry:
            self.audit.record(self.current_agent_name, "mission --dry-run " + goal, True, "PLAN " + plan_desc, delegation=self.engine.agent.delegation_chain() if self.engine.agent else [])
            if self.lang == "zh":
                lines.append("（预演模式：不执行任何命令，仍受 guard/capability 审计约束）")
            else:
                lines.append("(dry-run: no commands executed; still subject to guard/capability/audit rules)")
            if "intent" in plan:
                lines.append("  -> intent: " + plan["intent"])
            if "spec" in plan:
                lines.append("  -> spec: " + plan["spec"])
            if "steps" in plan:
                lines.append("  -> steps: " + " | ".join(plan["steps"]))
            if "dag" in plan:
                lines.append("  -> dag:")
                for node in plan["dag"]:
                    deps = ",".join(node.get("deps", [])) or "-"
                    lines.append("     %s: %s  (deps=%s)" % (
                        node["id"], node["cmd"], deps))
            return "\n".join(lines)
        # 计划执行前的最终白名单校验（防止 LLM/外部计划注入非白名单命令）
        from moss import validate_plan_spec
        if "spec" in plan:
            okv, reason = validate_plan_spec(plan["spec"])
            if not okv:
                self.audit.record(self.current_agent_name, "mission " + goal, False,
                                  "PLAN_REJECTED " + reason,
                                  delegation=self.engine.agent.delegation_chain()
                                  if self.engine.agent else [])
                return plan["narration"] + "\n" + (
                    "计划被安全策略拒绝: %s" % reason if self.lang == "zh"
                    else "Plan rejected by policy: %s" % reason)
        # 任务最小权限令牌：根据 plan 推断需要的 verb，临时授予后执行，结束清空
        temp_verbs = set()
        if "intent" in plan:
            temp_verbs.update(["intent"])  # intent 走 _intent（内部会 dispatch_atom）
        if "spec" in plan:
            # 组合子 DSL 里包含的原子命令动词
            for part in plan["spec"].replace("|", " ").replace("then", " ").replace("else", " ").split():
                if part.lower() in ("seq", "pipe", "parallel", "if", "retry", "fallback", "fb"):
                    continue
                v = part.strip().split(None, 1)[0].lower()
                if v in ("os", "sysinfo", "ls", "dir", "exec"):
                    temp_verbs.add(v)
        if "steps" in plan:
            for c in plan.get("steps", []):
                v = c.strip().split(None, 1)[0].lower()
                if v in ("os", "sysinfo", "ls", "dir", "exec"):
                    temp_verbs.add(v)
        if "dag" in plan:
            for node in plan.get("dag", []):
                v = node.get("cmd", "").strip().split(None, 1)[0].lower()
                if v in ("os", "sysinfo", "ls", "dir", "exec"):
                    temp_verbs.add(v)
        if not temp_verbs:
            temp_verbs = {"os", "sysinfo", "ls"}  # 兜底
        agent = self.engine.agent
        try:
            if agent is not None and agent.capabilities is not None and temp_verbs:
                agent.grant_temp(temp_verbs)
                self.audit.record(self.current_agent_name, "mission " + goal, True,
                                  "TEMP_GRANT " + ",".join(sorted(temp_verbs)),
                                  delegation=agent.delegation_chain())
            if "intent" in plan:
                out = self._intent([plan["intent"]])
                if out:
                    lines.append(out)
                lines.append(m.line(m.say("action_done")))
                return "\n".join(lines)
            if "dag" in plan and plan["dag"]:
                out = self._run_dag(plan["dag"], m)
                if out:
                    lines.append(out)
                lines.append(m.line(m.say("action_done")))
                return "\n".join(x for x in lines if x)
            if "spec" in plan:
                lines.append(m.line(m.say("step", m.combinator_text(plan["spec"]))))
                node = self.engine.parse_macro(plan["spec"])
                r = self.engine.run(node)
                out = r.output or ("OK" if r.ok else "FAIL")
                if out:
                    lines.append(out)
                lines.append(m.line(m.say("action_done")))
                return "\n".join(x for x in lines if x)
            if "steps" in plan and plan["steps"]:
                for cmd in plan.get("steps", []):
                    lines.append(m.line(m.say("step", m.step_text(cmd))))
                    out = self.dispatch(cmd)
                    if out and out != EXIT_MARKER:
                        lines.append(out)
                lines.append(m.line(m.say("action_done")))
                return "\n".join(x for x in lines if x)
            lines.append(m.line(m.say("action_done")))
            return "\n".join(x for x in lines if x)
        finally:
            if agent is not None:
                agent.clear_temp()

    def _run_dag(self, dag, m) -> str:
        """按依赖拓扑执行 DAG；同一层内无依赖的节点并发执行。"""
        from concurrent.futures import ThreadPoolExecutor
        remaining = list(dag)
        done = set()
        out_lines = []
        while remaining:
            ready = [n for n in remaining
                     if all(dep in done for dep in n.get("deps", []))]
            if not ready:
                out_lines.append("DAG cycle or missing dependency; aborted.")
                break
            with ThreadPoolExecutor(max_workers=min(4, len(ready))) as ex:
                results = list(ex.map(lambda n: self.dispatch(n["cmd"]), ready))
            for node, out in zip(ready, results):
                out_lines.append(m.line(m.say("step", m.step_text(node["cmd"]))))
                if out and out != EXIT_MARKER:
                    out_lines.append(out)
                done.add(node["id"])
            ready_ids = {n["id"] for n in ready}
            remaining = [n for n in remaining if n["id"] not in ready_ids]
        return "\n".join(out_lines)

    def _status(self) -> str:
        from moss import Moss
        from agent import get_agent
        m = Moss(self.lang)
        agent = get_agent(self.current_agent_name)
        return m.status_text(self.adapter, agent, self.audit, self.lang)

    def _llm(self, args) -> str:
        """Free-LLM Router：多厂商 LLM 接入（配置 / 测试 / 提问）。

        安全模型：作为元命令自行复刻能力检查 + 审计，但做脱敏处理——
        明文 API Key 绝不写入审计日志，`llm ask` 的提示词内容也不落盘。
        （不走通用 guard()，因为提示词可能含 rm -rf 等子串而被误拦。）
        """
        from agent import get_agent
        from llm_router import LLMConfig, PROVIDERS, chat, mask_key
        agent = get_agent(self.current_agent_name)
        zh = self.lang == "zh"
        chain = agent.delegation_chain() if agent else []

        # 能力边界：复刻 choke point 的越权拒绝 + 审计
        if not agent.allows("llm"):
            msg = self.engine.t("cap_denied", self.current_agent_name, "llm")
            self.audit.record(self.current_agent_name, "llm", False,
                              "拦截: 越权" if zh else "denied: capability",
                              delegation=chain)
            return msg

        cfg = LLMConfig()

        def _audit(masked_cmd, ok, note=""):
            self.audit.record(self.current_agent_name, masked_cmd, ok, note,
                              delegation=chain)

        if not args:
            _audit("llm", True)
            return cfg.render(self.lang)

        sub = args[0].lower()

        if sub == "providers":
            _audit("llm providers", True)
            title = ("支持的 LLM 接入方式（均为 OpenAI 兼容 /chat/completions）:"
                     if zh else "Supported LLM providers (all OpenAI-compatible):")
            lines = [title]
            for name, p in PROVIDERS.items():
                free = " [免费/free]" if p.get("free_tier") else ""
                lines.append("  %-10s base_url=%-42s model=%-22s %s%s" % (
                    name, p["base_url"] or "(自设/custom)",
                    p["model"] or "(自设/custom)", p["note"], free))
            return "\n".join(lines)

        if sub == "reset":
            cfg.reset()
            _audit("llm reset", True)
            return self.t("llm_reset_ok")

        if sub == "test":
            if not cfg.is_configured():
                _audit("llm test", False, "未配置/not configured")
                return cfg.render(self.lang)
            ok, text = chat(cfg, "ping",
                            system="Reply with exactly: PONG")
            _audit("llm test", ok)
            if zh:
                return ("[连通性测试成功] %s" % text) if ok else ("[连通性测试失败] %s" % text)
            return ("[connectivity OK] %s" % text) if ok else ("[connectivity FAIL] %s" % text)

        if sub == "ask":
            prompt = " ".join(args[1:])
            if not prompt.strip():
                return self.t("usage_llm")
            if not cfg.is_configured():
                _audit("llm ask", False, "未配置/not configured")
                return cfg.render(self.lang)
            ok, text = chat(cfg, prompt)
            # 审计只记录动作与提示词长度，不记录提示词内容（隐私）
            _audit("llm ask", ok, "len=%d" % len(prompt))
            return text

        if sub == "unset":
            if len(args) >= 3 and args[1].lower() == "header":
                cfg.unset_header(args[2])
                cfg.save()
                _audit("llm unset header %s" % args[2], True)
                return self.t("llm_set_ok", "header:" + args[2], "(removed)")
            return self.t("usage_llm")

        if sub == "set":
            if len(args) < 3:
                return self.t("usage_llm")
            field = args[1].lower()
            if field == "provider":
                name = args[2].lower()
                if name not in PROVIDERS:
                    return self.t("llm_unknown_provider", name)
                cfg.update(provider=name)
                cfg.save()
                _audit("llm set provider %s" % name, True)
                return self.t("llm_set_ok", "provider", name)
            if field == "model":
                val = " ".join(args[2:])
                cfg.update(model=val)
                cfg.save()
                _audit("llm set model %s" % val, True)
                return self.t("llm_set_ok", "model", val)
            if field == "base_url":
                val = " ".join(args[2:])
                cfg.update(base_url=val)
                cfg.save()
                _audit("llm set base_url %s" % val, True)
                return self.t("llm_set_ok", "base_url", val)
            if field == "key":
                val = " ".join(args[2:])
                cfg.update(api_key=val)
                cfg.save()
                _audit("llm set key ***", True)  # 明文密钥绝不写入审计
                return self.t("llm_set_ok", "api_key", mask_key(val))
            if field == "timeout":
                try:
                    n = max(1, min(300, int(args[2])))
                except ValueError:
                    return self.t("usage_llm")
                cfg.update(timeout=n)
                cfg.save()
                _audit("llm set timeout %d" % n, True)
                return self.t("llm_set_ok", "timeout", str(n))
            if field == "insecure":
                val = args[2].lower() in ("on", "true", "1", "yes")
                cfg.update(insecure=val)
                cfg.save()
                _audit("llm set insecure %s" % val, True)
                return self.t("llm_set_ok", "insecure", str(val))
            if field == "header":
                if len(args) < 4:
                    return self.t("usage_llm")
                k, v = args[2], " ".join(args[3:])
                cfg.update(headers={k: v})
                cfg.save()
                _audit("llm set header %s" % k, True)
                return self.t("llm_set_ok", "header:" + k, v)
            return self.t("usage_llm")

        return self.t("usage_llm")

    def help(self) -> str:
        return MESSAGES["help"][self.lang]


def interactive(lang: str = "zh"):
    from console import enable_utf8
    enable_utf8()
    ctrl = CliController(detect_adapter(), lang)
    print("%s  (platform=%s)" % (ctrl.t("title"), ctrl.adapter.name))
    print(ctrl.t("hint"))
    from moss import Moss
    print(Moss(lang).line(Moss(lang).say("boot")))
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
