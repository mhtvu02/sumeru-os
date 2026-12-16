"""SUMERU Agent Model - AI 时代 OS 的"主体泛化"原语.

兑现 README 的核心主张：Agent 成为一等公民，拥有
  - 可审计的身份 (name + role)
  - 可声明 / 可撤销的能力边界 (capabilities: 允许的命令动词集合)
  - 可追溯的委托链 (delegate_of: 谁委托了它)

以及一份 append-only 的审计日志，记录"谁、何时、执行了什么、结果如何"。

这是"用户—进程"二元权限模型之外的第三极：用户 → Agent → 工具 的多级委托，
每一跳都留下身份与能力痕迹。零第三方依赖。
"""

import json
import os
import threading
import time


# 默认能力集：命令动词白名单。"*" 表示全权。
# 设计依据：不同信任等级的主体应看到不同的系统能力。
#   user   - 所有者，全权（含 exec 等危险动作，但仍受 guard 黑名单拦截）
#   moss   - 系统常驻智能内核，只读 + 编排 + 可选 LLM 调用，禁止直接 exec 任意程序
#   agent  - 智能体助手，与 moss 同级（只读 + 编排 + LLM），可由 user 委托派生
#   guest  - 不可信访客，仅能查看帮助与切换语言
_READ_ORCHESTRATE = [
    "help", "lang", "os", "sysinfo", "ls", "dir",
    "combinators", "failure-modes", "blacklist",
    "macro", "intent", "agent", "audit", "capabilities",
    "moss", "mission", "status", "llm",
]

DEFAULT_CAPABILITIES = {
    "user": "*",
    "moss": list(_READ_ORCHESTRATE),
    "agent": list(_READ_ORCHESTRATE),
    "guest": ["help", "lang"],
}

DEFAULT_ROLES = {
    "user": "owner",
    "moss": "moss",
    "agent": "assistant",
    "guest": "untrusted",
}


class Agent:
    """一个可审计、带能力边界的主体。"""

    def __init__(self, name, role, capabilities, delegate_of=None):
        self.name = name
        self.role = role
        # capabilities 为 "*" 或命令动词集合
        if capabilities == "*" or capabilities is None:
            self.capabilities = None  # None 表示全权
        else:
            self.capabilities = set(capabilities)
        self.delegate_of = delegate_of  # 委托方 agent 名，构成委托链
        self._temp_capabilities = set()  # 使命/临时令牌：只在本次任务期间临时授予，结束后清空

    def allows(self, verb):
        """该主体是否被允许调用命令动词 verb（含临时能力令牌）。"""
        if self.capabilities is None:
            return True
        if verb in self._temp_capabilities:
            return True
        return verb in self.capabilities

    def grant_temp(self, verbs):
        """临时授予能力（使命最小权限令牌）。"""
        if self.capabilities is None:
            return
        for v in verbs:
            if v:
                self._temp_capabilities.add(v)

    def clear_temp(self):
        """清空临时能力令牌（使命结束后回收）。"""
        self._temp_capabilities.clear()

    def delegation_chain(self):
        """返回委托链：从最初委托方到自身。"""
        chain = [self.name]
        cur = self.delegate_of
        seen = {self.name}
        while cur and cur not in seen:
            chain.append(cur)
            seen.add(cur)
            parent = AGENT_REGISTRY.get(cur) if 'AGENT_REGISTRY' in globals() else None
            cur = parent.delegate_of if parent else None
        chain.reverse()
        return chain

    def revoke(self, verb: str) -> bool:
        """撤销该主体的一项能力（不影响临时能力）。"""
        if self.capabilities is None:
            return False
        if verb in self.capabilities:
            self.capabilities.discard(verb)
            self._temp_capabilities.discard(verb)
            return True
        self._temp_capabilities.discard(verb)
        return False

    def describe(self, lang="zh"):
        caps = "ALL" if self.capabilities is None else ", ".join(sorted(self.capabilities))
        chain = " -> ".join(self.delegation_chain())
        if lang == "zh":
            return "主体: %s  角色: %s\n能力: %s\n委托链: %s" % (self.name, self.role, caps, chain)
        return "subject: %s  role: %s\ncapabilities: %s\ndelegation chain: %s" % (
            self.name, self.role, caps, chain)


# 主体注册表：name -> Agent
AGENT_REGISTRY = {}


def _build_default_registry():
    reg = {}
    for name, caps in DEFAULT_CAPABILITIES.items():
        reg[name] = Agent(name, DEFAULT_ROLES.get(name, name), caps)
    return reg


def reset_registry():
    """重建默认主体注册表（供测试 / 启动时调用）。"""
    AGENT_REGISTRY.clear()
    AGENT_REGISTRY.update(_build_default_registry())


def get_agent(name):
    return AGENT_REGISTRY.get(name)


def register_agent(name, role, capabilities, delegate_of=None):
    """注册（或覆盖）一个主体。返回该 Agent。"""
    a = Agent(name, role, capabilities, delegate_of=delegate_of)
    AGENT_REGISTRY[name] = a
    return a


def list_agents():
    return sorted(AGENT_REGISTRY.keys())


reset_registry()  # 模块导入即就绪


class AuditLog:
    """append-only 审计日志：记录每次受能力管控的动作。

    持久化为 JSONL（每行一条 JSON），位于 build/audit.log。
    若目录不可写则退化为纯内存，保证功能不崩。
    """

    def __init__(self, path=None, max_memory=1000):
        self.path = path
        self.max_memory = max_memory
        self.records = []
        self._lock = threading.Lock()
        self._load()

    def _load(self):
        if not self.path or not os.path.exists(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        self.records.append(json.loads(line))
                    except ValueError:
                        continue
            if len(self.records) > self.max_memory:
                self.records = self.records[-self.max_memory:]
        except OSError:
            pass

    def record(self, agent_name, command, ok, note="", delegation=None):
        entry = {
            "t": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "agent": agent_name,
            "cmd": command,
            "ok": bool(ok),
            "note": note,
            "chain": delegation or [],
        }
        with self._lock:
            self.records.append(entry)
            if len(self.records) > self.max_memory:
                self.records = self.records[-self.max_memory:]
            self._flush(entry)

    def _flush(self, entry):
        if not self.path:
            return
        try:
            d = os.path.dirname(self.path)
            if d:
                os.makedirs(d, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            pass  # 不可写时静默退化为内存日志

    def recent(self, n=20):
        with self._lock:
            return list(self.records[-n:])

    def filter(self, agent: str = None, cmd: str = None, ok: bool = None):
        """按主体 / 命令 / 执行结果过滤审计记录，返回匹配列表（不改变原表）。"""
        with self._lock:
            recs = list(self.records)
        if agent:
            recs = [r for r in recs if r.get("agent") == agent]
        if cmd:
            recs = [r for r in recs if r.get("cmd") == cmd]
        if ok is not None:
            recs = [r for r in recs if r.get("ok") == ok]
        return recs

    def render(self, n=20, lang="zh"):
        recs = self.recent(n)
        if not recs:
            return "（审计日志为空）" if lang == "zh" else "(audit log empty)"
        lines = []
        for r in recs:
            mark = "OK " if r["ok"] else "DENY" if r["note"].startswith(("denied", "拦截", "blocked", "危险")) else "FAIL"
            chain = " -> ".join(r["chain"]) if r.get("chain") else r["agent"]
            lines.append("[%s] %s %s  %s%s" % (
                r["t"], mark, chain, r["cmd"],
                ("  (%s)" % r["note"]) if r["note"] else ""))
        return "\n".join(lines)
