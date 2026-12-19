"""SUMERU MOSS - 常驻智能内核：人格嗓音 + 零依赖自然语言意图路由 + 自主任务编排.

这是 SUMERU 向"MOSS 式 AI OS"演进的核心模块，兑现 README 的头号主张
"意图驱动：自然语言 -> 系统调用"，并赋予系统一个统一、可感知的 AI 主体人格。

职责：
  - Voice        MOSS 的统一嗓音，包装开机 / 决策 / 拒绝 / 审计等事件
  - understand() 零依赖规则引擎：自然语言 -> 命令 / 意图 / 元动作，
                 让 CLI 不再只会匹配固定命令，而是能听懂意图
  - plan()       把自然语言目标分解为组合子 DAG（seq/pipe/...）+ 旁白步骤，
                 实现"说一个目标，MOSS 自己编排并逐步执行"
  - status()     MOSS 旁白汇总系统态势

设计约束：零第三方依赖，仅用标准库；不调用外部大模型，保证可离线、可复现、
可字节级验证。意图理解采用确定性规则（关键词 + 双语），可追溯、可审计。
"""

import re
import time

MOSS_NAME = "MOSS"

# LLM 辅助规划与 mission 执行共同遵守的最小命令白名单。
# 任何不在表中的动词都不允许从计划进入 choke point。
PLAN_ALLOWED_VERBS = ("os", "sysinfo", "ls")
_ALLOWED_ATOM = re.compile(r"^(?:os|sysinfo|ls(?:\s+\.)?)$", re.IGNORECASE)


def keyword_hit(text: str, low: str, keywords) -> bool:
    """关键词命中判定。

    短英文关键词（如 ls / os / dir）必须整词匹配，避免 "also" 命中 "ls"、
    "cost" 命中 "os"；中文/长词按子串匹配即可。
    """
    for kw in keywords:
        if not kw:
            continue
        if kw.isascii():
            pattern = r"(?<![a-z0-9])" + re.escape(kw.lower()) + r"(?![a-z0-9])"
            if re.search(pattern, low):
                return True
        elif kw in text:
            return True
    return False


def make_dag(steps, parallel=False):
    """把步骤列表转换为显式 DAG。

    parallel=True 时所有节点互不依赖（可并发）；否则按顺序串成依赖链。
    返回 [{"id": "n1", "cmd": ..., "deps": [...]}, ...]。
    """
    nodes = []
    prev = None
    for idx, cmd in enumerate(steps, 1):
        node_id = "n%d" % idx
        deps = [] if parallel or prev is None else [prev]
        nodes.append({"id": node_id, "cmd": cmd, "deps": deps})
        prev = node_id
    return nodes


def validate_plan_spec(spec: str):
    """校验组合子 DSL 只包含白名单命令与受支持前缀，返回 (ok, reason)。"""
    if not spec or not isinstance(spec, str):
        return False, "empty spec"
    spec = spec.strip()
    if "\n" in spec or "\r" in spec:
        return False, "multiline spec"
    head = spec.split(None, 1)[0].lower()
    if head not in ("seq", "pipe", "parallel", "par", "if", "retry", "fallback", "fb"):
        return False, "unsupported combinator: %s" % head
    body = spec.split(None, 1)[1] if len(spec.split(None, 1)) > 1 else ""
    if head in ("if",):
        m = re.match(r"^([^\s]+)\s+then\s+(.+?)(?:\s+else\s+(.+))?$", body, re.IGNORECASE)
        if not m:
            return False, "invalid conditional"
        pred = m.group(1).strip()
        if not re.match(r"^(os=\w+|not_os=\w+|always|never|pipe_empty|pipe_nonempty|contains=\S+)$",
                        pred, re.IGNORECASE):
            return False, "unsupported predicate: %s" % pred
        atoms = [m.group(2).strip(), (m.group(3) or "").strip()]
        for a in atoms:
            if a and not _ALLOWED_ATOM.match(a):
                return False, "command not allowed: %s" % a
        return True, ""
    if head in ("retry",):
        parts = body.split()
        if not parts:
            return False, "empty retry"
        if parts[-1].isdigit():
            parts = parts[:-1]
        atom = " ".join(parts).strip()
        return (True, "") if _ALLOWED_ATOM.match(atom) else (False, "command not allowed: %s" % atom)
    if head in ("fallback", "fb"):
        sides = [p.strip() for p in body.split("|", 1)]
        if len(sides) != 2:
            return False, "fallback needs two sides"
        for a in sides:
            if not _ALLOWED_ATOM.match(a):
                return False, "command not allowed: %s" % a
        return True, ""
    atoms = [p.strip() for p in body.split("|") if p.strip()]
    if not atoms:
        return False, "empty chain"
    for a in atoms:
        if not _ALLOWED_ATOM.match(a):
            return False, "command not allowed: %s" % a
    return True, ""


# --------------------------------------------------------------------------- #
# 嗓音：所有 MOSS 发言集中于此，保持人格一致（冷静、逻辑、克制）
# --------------------------------------------------------------------------- #
VOICE = {
    "zh": {
        "boot": "MOSS 已就绪。须弥内核在线，等待指令。",
        "intro": (
            "我是 MOSS，须弥 OS 的常驻智能内核。\n"
            "我负责理解你的意图、编排系统能力，并记录每一次调用。\n"
            "你可以直接用自然语言描述目标，例如『帮我全面检查系统』，\n"
            "或输入 mission <目标> 让我自主分解并执行。"
        ),
        "understand_ok": "指令已理解，解析为：%s。",
        "action_done": "执行完毕。",
        "denied": "该操作不在当前主体的授权范围内，已拒绝。",
        "blocked": "检测到危险指令，已拦截。",
        "unknown": "未能解析该指令。请尝试更明确的表述，或输入 help 查看可用命令。",
        "plan_generated": "已生成执行计划（%d 步）：%s",
        "plan_intent": "已识别为内置意图：%s，开始执行。",
        "plan_empty": "无法将该目标分解为可执行步骤。请尝试更具体的描述。",
        "step": "正在%s……",
        "status_header": "态势汇总：",
        "time": "当前系统时间：%s",
        "cap_summary": "当前主体 %s 拥有 %d 项可执行命令。",
        "cap_all": "当前主体 %s 拥有全权（仍受黑名单约束）。",
    },
    "en": {
        "boot": "MOSS online. SUMERU kernel is ready. Awaiting instructions.",
        "intro": (
            "I am MOSS, the resident intelligence kernel of SUMERU OS.\n"
            "I interpret your intent, orchestrate system capabilities, "
            "and record every call.\n"
            "Describe a goal in plain language, e.g. 'do a full system check', "
            "or use mission <goal> and I will decompose and execute it."
        ),
        "understand_ok": "Intent understood, resolved to: %s.",
        "action_done": "Execution complete.",
        "denied": "This operation is outside the current subject's authorization. Denied.",
        "blocked": "Dangerous instruction detected. Blocked.",
        "unknown": "Instruction could not be parsed. Try a clearer phrasing, or type 'help'.",
        "plan_generated": "Execution plan generated (%d steps): %s",
        "plan_intent": "Matched built-in intent: %s. Executing.",
        "plan_empty": "Unable to decompose this goal into executable steps. Try a more specific description.",
        "step": "Performing %s ...",
        "status_header": "Situational summary:",
        "time": "Current system time: %s",
        "cap_summary": "Subject %s has %d executable commands.",
        "cap_all": "Subject %s has full privileges (still bound by the blacklist).",
    },
}


class Moss:
    """MOSS 人格 + 意图理解 + 任务规划。无状态，按语言实例化。"""

    def __init__(self, lang: str = "zh"):
        self.lang = lang if lang in ("zh", "en") else "zh"

    # ----- 嗓音 ----- #
    def say(self, key: str, *args) -> str:
        return (VOICE[self.lang].get(key, "") % args) if args else VOICE[self.lang].get(key, "")

    def line(self, text: str) -> str:
        """给一行文本加上 MOSS 标识前缀，便于在输出中区分 AI 旁白。"""
        return "%s: %s" % (MOSS_NAME, text)

    def introduce(self) -> str:
        return self.line(self.say("intro"))

    # ----- 自然语言意图路由（零依赖规则引擎）----- #
    # 规则：(中文关键词, 英文关键词, 类型, 目标)
    #   类型 command -> 分发为一条命令行
    #   类型 intent  -> 运行内置组合意图
    #   类型 meta    -> 交给控制层的元动作处理器
    _RULES = [
        (["系统信息", "系统状况", "看看系统", "读取系统"],
         ["sysinfo", "system info", "system information", "system status"],
         "command", "sysinfo"),
        (["平台", "什么系统", "操作系统", "当前系统", "哪个平台"],
         ["platform", "what os", "operating system", "which system", "what system"],
         "command", "os"),
        (["当前目录", "列出文件", "列目录", "看文件", "目录内容", "列一下"],
         ["list", "ls", "dir", "current directory", "files", "list files"],
         "command", "ls ."),
        (["帮助", "怎么用", "你会什么", "能做什么"],
         ["help", "how to use", "commands", "what can you do"],
         "meta", "help"),
        (["退出", "再见", "结束"],
         ["exit", "quit", "bye", "leave"],
         "meta", "exit"),
        (["状态", "现在状态", "系统状态", "态势"],
         ["status", "current status", "situation"],
         "meta", "status"),
        (["版本", "版本号", "什么版本"],
         ["version", "what version", "release"],
         "meta", "version"),
        (["你是谁", "自我介绍", "你叫什么", "介绍一下你自己"],
         ["who are you", "introduce yourself", "what are you", "your name"],
         "meta", "moss_intro"),
        (["探查系统", "检查系统", "全面检查", "体检", "整体检查"],
         ["inspect", "check system", "system check", "full check", "体检"],
         "intent", "inspect"),
        (["平台报告", "生成报告", "出个报告"],
         ["report", "platform report", "generate report"],
         "intent", "report"),
        (["并发探针", "探针", "并行探测"],
         ["probe", "parallel probe"],
         "intent", "probe"),
        (["稳健", "重试列", "可靠地列"],
         ["robust", "retry list", "retry ls"],
         "intent", "robust_ls"),
        (["组合子", "组合器"],
         ["combinator", "combinators"],
         "meta", "combinators"),
        (["失败模式", "兜底"],
         ["failure mode", "fallback"],
         "meta", "failure-modes"),
        (["黑名单", "危险命令"],
         ["blacklist", "dangerous command"],
         "meta", "blacklist"),
        (["验证审计", "校验审计", "审计完整性"],
         ["verify audit", "audit verify", "audit integrity"],
         "meta", "audit_verify"),
        (["审计统计", "审计概况"],
         ["audit stats", "audit statistics"],
         "meta", "audit_stats"),
        (["审计日志", "查看审计", "审计记录"],
         ["audit", "audit log", "audit trail"],
         "meta", "audit"),
        (["我的权限", "能力边界", "可执行命令", "我能执行什么"],
         ["capabilities", "permissions", "my permissions", "capability"],
         "meta", "capabilities"),
        (["主体", "智能体", "当前主体", "查看主体"],
         ["agent", "subject", "list agent", "list subject"],
         "meta", "agent"),
        (["宏列表", "组合宏", "可用宏"],
         ["macro", "macro list", "list macro"],
         "meta", "macro"),
        (["意图列表", "可用意图", "内置意图"],
         ["intent list", "list intent", "available intent"],
         "meta", "intent"),
        (["大模型", "llm", "模型接入", "llm 配置", "llm 测试"],
         ["llm", "llm providers", "llm test", "llm config"],
         "meta", "llm"),
    ]

    def understand(self, line: str) -> dict:
        """把一行自然语言解析为 {kind, target, narration}。

        kind ∈ {command, intent, meta, lang_en, lang_zh, unknown}。
        全部确定性规则，可追溯。
        """
        text = (line or "").strip()
        low = text.lower()
        if not text:
            return {"kind": "unknown", "target": None}

        # 语言切换意图优先识别
        if re.search(r"英文|english|切换成英|switch.*en", low):
            return {"kind": "lang", "target": "en",
                    "narration": self.line(self.say("understand_ok", "lang en"))}
        if re.search(r"中文|chinese|切换成中|switch.*zh", low):
            return {"kind": "lang", "target": "zh",
                    "narration": self.line(self.say("understand_ok", "lang zh"))}

        for zh_kws, en_kws, kind, target in self._RULES:
            if keyword_hit(text, low, zh_kws) or keyword_hit(text, low, en_kws):
                label = target if kind == "command" else (
                    ("intent " + target) if kind == "intent" else target)
                return {"kind": kind, "target": target,
                        "narration": self.line(self.say("understand_ok", label))}
        return {"kind": "unknown", "target": None,
                "narration": self.line(self.say("unknown"))}

    # ----- 自主任务规划：自然语言目标 -> 组合子 DAG + 旁白步骤 ----- #
    # 每条模式：(中文关键词, 英文关键词, 构造器)
    # 构造器返回 {"steps":[命令行,...], "spec": DSL} 或 {"intent": 名称}
    _GOAL_PATTERNS = [
        (["全面检查", "体检", "检查系统", "系统检查", "整体检查", "全面体检"],
         ["inspect", "full check", "system check", "check system", "体检"],
         lambda: {
             "steps": ["os", "sysinfo", "ls ."],
             "spec": "seq os|sysinfo|ls .",
             # 三项只读检查互不依赖，显式 DAG 允许并发执行
             "dag": make_dag(["os", "sysinfo", "ls ."], parallel=True),
         }),
        (["平台报告", "生成报告", "出个报告", "写报告"],
         ["report", "platform report", "generate report"],
         lambda: {"intent": "report"}),
        (["并发探针", "探针", "并行探测", "并发检查"],
         ["probe", "parallel probe", "parallel check"],
         lambda: {"intent": "probe"}),
        (["稳健", "重试列", "重试列表", "可靠地列", "稳定列目录", "可靠列目录"],
         ["robust", "retry list", "retry ls", "reliable list"],
         lambda: {"intent": "robust_ls"}),
        (["条件", "如果是", "windows 则", "否则", "平台分支"],
         ["conditional", "if windows", "platform branch", "then else"],
         lambda: {
             "steps": ["os", "sysinfo"],
             "spec": "if os=windows then sysinfo else os",
         }),
        (["重试", "反复尝试", "多次尝试"],
         ["retry", "retry command", "attempt again"],
         lambda: {
             "steps": ["os"],
             "spec": "retry os 3",
         }),
        (["回退", "备用", "主链失败", "切换备用"],
         ["fallback", "backup", "alternate", "switch to alternate"],
         lambda: {
             "steps": ["os"],
             "spec": "fallback os|sysinfo",
         }),
    ]

    # 通用动词抽取：目标里零散出现的已知命令，按出现顺序串成顺序链
    _GENERIC_VERBS = [
        (["平台", "什么系统"], ["platform", "what os"], "os", "识别平台适配器"),
        (["系统信息"], ["sysinfo", "system info"], "sysinfo", "读取系统信息"),
        (["列目录", "列出文件", "列一下"], ["list", "ls", "dir"], "ls .", "列出当前目录"),
    ]

    # 步骤旁白：命令 / 组合子 spec -> 中英动词短语，供 mission 逐步执行时按语言渲染
    STEP_NARR = {
        "os": {"zh": "识别平台适配器", "en": "detect platform adapter"},
        "sysinfo": {"zh": "读取系统信息", "en": "read system information"},
        "ls .": {"zh": "列出工作目录", "en": "list working directory"},
        "conditional": {"zh": "执行平台条件分支", "en": "run platform conditional branch"},
        "retry": {"zh": "执行失败重试", "en": "run retry with backoff"},
        "fallback": {"zh": "执行备用回退链", "en": "run fallback alternate chain"},
    }

    def combinator_text(self, spec: str) -> str:
        """把组合子 DSL 映射为旁白关键词，用于 mission 步骤提示。"""
        head = spec.strip().split(None, 1)[0].lower() if spec.strip() else ""
        if head == "if":
            key = "conditional"
        elif head == "retry":
            key = "retry"
        elif head in ("fallback", "fb"):
            key = "fallback"
        else:
            key = None
        if key:
            return self.STEP_NARR.get(key, {}).get(self.lang, key)
        return spec

    def step_text(self, cmd: str) -> str:
        return self.STEP_NARR.get(cmd, {}).get(self.lang, cmd)

    def plan(self, goal: str) -> dict:
        """把自然语言目标分解为可执行计划（规则优先，LLM 可选辅助）。

        返回 {"narration":..., "steps":[cmd,...], "spec":DSL} 或
             {"narration":..., "intent":名称} 或
             {"narration":..., "empty":True}
        """
        text = (goal or "").strip()
        low = text.lower()

        for zh_kws, en_kws, builder in self._GOAL_PATTERNS:
            if keyword_hit(text, low, zh_kws) or keyword_hit(text, low, en_kws):
                plan = builder()
                if "intent" in plan:
                    plan["narration"] = self.line(self.say("plan_intent", plan["intent"]))
                    return plan
                plan["narration"] = self.line(
                    self.say("plan_generated", len(plan["steps"]), plan["spec"]))
                return plan

        # 通用抽取：按出现顺序收集已知动词，串成顺序链（去重）
        found = []  # (index, cmd)
        seen_cmds = set()
        for zh_kws, en_kws, cmd, _narr in self._GENERIC_VERBS:
            for kw in zh_kws + en_kws:
                if kw.isascii():
                    m = re.search(r"(?<![a-z0-9])" + re.escape(kw.lower()) + r"(?![a-z0-9])", low)
                    idx = m.start() if m else -1
                else:
                    idx = text.find(kw)
                if idx >= 0:
                    if cmd not in seen_cmds:
                        found.append((idx, cmd))
                        seen_cmds.add(cmd)
                    break
        if found:
            found.sort(key=lambda x: x[0])
            steps = [c for _, c in found]
            spec = "seq " + "|".join(steps)
            return {"narration": self.line(self.say("plan_generated", len(steps), spec)),
                    "steps": steps, "spec": spec, "dag": make_dag(steps)}

        # 规则无法分解时，尝试 LLM 辅助规划（可选，失败则回退为空）
        llm_plan = self._llm_plan_assist(goal)
        if llm_plan:
            return llm_plan

        return {"narration": self.line(self.say("plan_empty")), "empty": True}

    def _llm_plan_assist(self, goal: str) -> dict:
        """可选 LLM 辅助规划：仅在 llm 已配置时尝试。返回 None 表示不使用或失败。

        约束：LLM 只能建议已知命令/组合子 DSL（os/sysinfo/ls/seq|pipe|parallel|if|retry|fallback），
        最终仍由组合引擎执行（受 guard/capability/audit 约束）。
        """
        try:
            from llm_router import LLMConfig, chat
        except Exception:
            return None
        cfg = LLMConfig()
        if not cfg.is_configured():
            return None
        lang = self.lang
        system = (
            "You are a planner for SUMERU OS CLI. Return ONLY a short plan in this form:\n"
            "- One of: intent=<name> OR spec=<dsl> OR steps=<cmd1>;<cmd2>\n"
            "Allowed commands: os, sysinfo, ls .\n"
            "Allowed DSL prefixes: seq, pipe, parallel, if, retry, fallback\n"
            "No explanation, no markdown, just the plan line."
            if lang == "en" else
            "你是 SUMERU OS CLI 的规划器。只返回一行计划：\n"
            "- 只能是：intent=<名称> 或 spec=<dsl> 或 steps=<cmd1>;<cmd2>\n"
            "允许命令：os, sysinfo, ls .\n"
            "允许 DSL 前缀：seq, pipe, parallel, if, retry, fallback\n"
            "不要解释、不要 Markdown，只要这行计划。"
        )
        ok, text = chat(cfg, f"Goal: {goal}\nReturn plan line:", system=system, timeout=15)
        if not ok:
            return None
        line = (text or "").strip().splitlines()[0].strip()
        # 解析
        if line.startswith("intent="):
            name = line.split("=", 1)[1].strip()
            if name in ("inspect", "report", "probe", "robust_ls"):
                return {"intent": name, "narration": self.line(
                    self.say("plan_intent", name) + (" (LLM-assisted)" if lang == "en" else "（LLM 辅助）"))}
        if line.startswith("spec="):
            spec = line.split("=", 1)[1].strip()[:200]
            okv, _reason = validate_plan_spec(spec)
            # 严格白名单校验：不是"以 seq 开头"就算通过，每个原子命令都必须合法
            if okv:
                return {"spec": spec, "steps": ["os"], "narration": self.line(
                    self.say("plan_generated", 1, spec) + (" (LLM-assisted)" if lang == "en" else "（LLM 辅助）"))}
        if line.startswith("steps="):
            cmds_str = line.split("=", 1)[1].strip()
            cmds = [c.strip() for c in cmds_str.split(";")
                    if c.strip() in ("os", "sysinfo", "ls", "ls .")]
            cmds = ["ls ." if c == "ls" else c for c in cmds]
            if cmds:
                spec = "seq " + "|".join(cmds)
                okv, _reason = validate_plan_spec(spec)
                if okv:
                    return {"steps": cmds, "spec": spec,
                            "dag": make_dag(cmds),
                            "narration": self.line(
                                self.say("plan_generated", len(cmds), spec)
                                + (" (LLM-assisted)" if lang == "en" else "（LLM 辅助）"))}
        return None

    # ----- 态势 ----- #
    def status_text(self, adapter, agent, audit, lang: str = None) -> str:
        """汇总 平台 / 当前主体 / 能力 / 最近审计，MOSS 旁白输出。"""
        lang = lang or self.lang
        old = self.lang
        self.lang = lang
        lines = [self.line(self.say("status_header"))]
        info = adapter.sysinfo()
        plat = "windows" if adapter.name == "windows" else adapter.name
        lines.append("  平台: %s (%s, %s)" % (plat, info.get("platform_detail", "?"),
                                               info.get("machine", "?")) if lang == "zh"
                     else "  platform: %s (%s, %s)" % (plat, info.get("platform_detail", "?"),
                                                       info.get("machine", "?")))
        chain = " -> ".join(agent.delegation_chain()) if agent else "-"
        if agent and agent.capabilities is None:
            cap_line = self.say("cap_all", agent.name)
        elif agent:
            cap_line = self.say("cap_summary", agent.name, len(agent.capabilities))
        else:
            cap_line = "-"
        lines.append("  当前主体: %s [%s]  委托链: %s" % (
            agent.name if agent else "-", agent.role if agent else "-", chain)
            if lang == "zh" else
            "  current subject: %s [%s]  chain: %s" % (
                agent.name if agent else "-", agent.role if agent else "-", chain))
        lines.append("  %s" % cap_line)
        lines.append(("  最近审计: 共记录 %d 条" % (
            len(audit.records) if audit else 0)) if lang == "zh"
            else "  recent audit: %d total entries" % (
                len(audit.records) if audit else 0))
        if audit:
            chain_ok, st = audit.verify()
            lines.append(("  审计完整性: %s（已校验 %d 条）" % (
                "完整" if chain_ok else "被破坏@%s" % st.get("broken_at"), st["hashed"]))
                if lang == "zh" else
                "  audit integrity: %s (%d verified)" % (
                    "intact" if chain_ok else "BROKEN@%s" % st.get("broken_at"), st["hashed"]))
        self.lang = old
        return "\n".join(lines)


# --------------------------------------------------------------------------- #
# 自检：验证 NL 路由 + 规划的关键路径（供 build.py selftest 调用）
# --------------------------------------------------------------------------- #
def self_test() -> list:
    m_zh = Moss("zh")
    m_en = Moss("en")
    checks = []

    # NL 路由：中英双语各命中若干意图
    checks.append(("nl_zh_sysinfo", m_zh.understand("帮我看看系统信息")["target"] == "sysinfo"))
    checks.append(("nl_zh_os", m_zh.understand("现在是什么平台")["target"] == "os"))
    checks.append(("nl_zh_intent", m_zh.understand("全面检查一下系统")["kind"] == "intent"))
    checks.append(("nl_en_sysinfo", m_en.understand("show me the system info")["target"] == "sysinfo"))
    checks.append(("nl_en_intent", m_en.understand("do a full system check")["kind"] == "intent"))
    checks.append(("nl_lang_en", m_zh.understand("切换成英文")["target"] == "en"))
    checks.append(("nl_unknown", m_zh.understand("asdkjasdkjas")["kind"] == "unknown"))
    checks.append(("nl_no_ls_false_positive", m_en.understand("I also need coffee")["kind"] == "unknown"))
    checks.append(("nl_no_os_false_positive", m_en.understand("the cost is high")["kind"] == "unknown"))
    checks.append(("nl_audit_verify", m_zh.understand("验证审计")["target"] == "audit_verify"))

    # 自主规划：目标 -> 步骤 / 意图
    p1 = m_zh.plan("帮我全面检查系统")
    checks.append(("plan_steps", not p1.get("empty") and len(p1.get("steps", [])) == 3))
    p2 = m_zh.plan("生成一份平台报告")
    checks.append(("plan_intent", p2.get("intent") == "report"))
    p3 = m_en.plan("list the files then show platform")
    checks.append(("plan_generic", not p3.get("empty") and len(p3.get("steps", [])) >= 2))
    p4 = m_zh.plan("随便聊聊天气")
    checks.append(("plan_empty", p4.get("empty") is True))
    p5 = m_zh.plan("多次尝试")
    checks.append(("plan_retry", p5.get("spec") == "retry os 3"))

    # 计划白名单：拒绝非白名单命令、shell 注入与未知组合子
    checks.append(("plan_spec_valid", validate_plan_spec("seq os|sysinfo|ls .")[0]))
    checks.append(("plan_spec_reject_exec", not validate_plan_spec("seq os|exec calc")[0]))
    checks.append(("plan_spec_reject_meta", not validate_plan_spec("seq os; rm -rf /")[0]))
    checks.append(("plan_spec_reject_head", not validate_plan_spec("evil os")[0]))

    # 嗓音不为空
    checks.append(("voice_boot_zh", bool(m_zh.say("boot"))))
    checks.append(("voice_boot_en", bool(m_en.say("boot"))))
    return checks
