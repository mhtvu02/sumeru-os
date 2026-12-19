"""SUMERU Agent Model - AI 时代 OS 的"主体泛化"原语.

兑现 README 的核心主张：Agent 成为一等公民，拥有
  - 可审计的身份 (name + role)
  - 可声明 / 可撤销的能力边界 (capabilities: 允许的命令动词集合)
  - 可追溯且不可放大的委托链 (delegate_of: 谁委托了它)

以及一份 append-only、带哈希链的审计日志，记录"谁、何时、执行了什么、
结果如何"。哈希链让事后篡改、删除或重排新记录可被 `audit verify` 检出。

这是"用户—进程"二元权限模型之外的第三极：用户 → Agent → 工具 的多级委托，
每一跳都留下身份与能力痕迹，且子主体权限不得高于委托方（attenuation）。
零第三方依赖。
"""

import fnmatch
import hashlib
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

# 资源是路径的命令动词：作用域按目录包含关系判断。
PATH_VERBS = {"ls", "dir", "cat", "read", "write", "rm", "cp", "mv"}


def cap_verb(cap):
    """提取能力项的动词部分。"""
    return (cap or "").split(":", 1)[0].strip().lower()


def cap_scope(cap):
    """提取能力项的资源作用域；无冒号表示该动词不限资源。"""
    if not cap or ":" not in cap:
        return None
    return cap.split(":", 1)[1].strip()


def normalize_cap(cap):
    """规范化能力项：动词小写，保留作用域原样。"""
    cap = (cap or "").strip()
    if not cap or cap == "*":
        return "*"
    verb = cap_verb(cap)
    scope = cap_scope(cap)
    return verb if scope is None else "%s:%s" % (verb, scope)


def _norm_path(path):
    try:
        return os.path.normcase(os.path.realpath(os.path.abspath(path)))
    except (OSError, ValueError):
        return os.path.normcase(str(path))


def _path_within(path, scope):
    """path 是否位于 scope 目录内（含自身）。"""
    p = _norm_path(path)
    s = _norm_path(scope)
    if p == s:
        return True
    try:
        return os.path.commonpath([p, s]) == s
    except ValueError:
        return False


def scope_covers(verb, parent_scope, child_scope):
    """父作用域是否覆盖子作用域（用于委托衰减）。"""
    if parent_scope in (None, "*", ""):
        return True
    if child_scope in (None, ""):
        return False
    if verb in PATH_VERBS:
        return _path_within(child_scope, parent_scope)
    return (child_scope == parent_scope
            or fnmatch.fnmatchcase(child_scope, parent_scope))


def scope_allows(verb, scope, resource):
    """在给定作用域下是否允许访问 resource；resource=None 表示只做动词级检查。"""
    if scope in (None, "*", ""):
        return True
    if resource is None or resource == "":
        return True
    if verb in PATH_VERBS:
        return _path_within(resource, scope)
    return resource == scope or fnmatch.fnmatchcase(resource, scope)


def capability_subset(child_cap, parent):
    """child_cap 是否被 parent 的现有能力覆盖（委托衰减核心判定）。"""
    if parent is None:
        return True
    child_cap = normalize_cap(child_cap)
    if child_cap == "*":
        return parent.capabilities is None and not parent.denied
    verb = cap_verb(child_cap)
    child_scope = cap_scope(child_cap)
    if not parent.allows(verb):
        return False
    if parent.capabilities is None:
        return True
    for pcap in parent.capabilities:
        if cap_verb(pcap) != verb:
            continue
        parent_scope = cap_scope(pcap)
        if parent_scope is None:
            return True
        if child_scope is not None and scope_covers(verb, parent_scope, child_scope):
            return True
    return False


class DelegationError(Exception):
    """委托链校验失败：父主体不存在、成环、或子主体权限被放大。"""


class Agent:
    """一个可审计、带能力边界的主体。"""

    def __init__(self, name, role, capabilities, delegate_of=None):
        self.name = name
        self.role = role
        # capabilities 为 "*" 或能力项集合；None 表示全权。
        # 能力项支持资源作用域，如 "ls:." / "exec:echo"。
        if capabilities == "*" or capabilities is None:
            self.capabilities = None
        else:
            self.capabilities = set(normalize_cap(c) for c in capabilities if c)
        # denied 对全权主体同样生效：所有主体都应可被显式撤销某项能力
        self.denied = set()
        self.delegate_of = delegate_of  # 委托方 agent 名，构成委托链
        self._temp_capabilities = set()  # 使命最小权限令牌，结束即回收
        self._revoked_capabilities = set()  # 供 restore 恢复的已撤销能力项

    def allows(self, verb, resource=None):
        """该主体是否被允许调用命令动词 verb（可选资源作用域）。

        安全优先级：显式撤销 > 临时令牌 > 基础能力。
        resource=None 表示只做动词级检查（用于能力列表与规划预检）；
        执行时传入具体路径/程序名，则进一步校验资源作用域。
        """
        verb = (verb or "").lower()
        if verb in self.denied:
            return False
        if self.capabilities is None:
            return True
        candidates = [c for c in self.capabilities if cap_verb(c) == verb]
        candidates += [c for c in self._temp_capabilities if cap_verb(c) == verb]
        if verb in self._temp_capabilities:
            candidates.append(verb)
        if not candidates:
            return False
        if resource is None:
            return True
        for cap in candidates:
            if scope_allows(verb, cap_scope(cap), resource):
                return True
        return False

    def grant_temp(self, verbs):
        """临时授予能力（使命最小权限令牌）。已被撤销的能力不可被临时放行。

        若主体原本只拥有某动词的受限作用域（如 ls:.），临时令牌沿用这些
        作用域，而不会放行为无限制的 ls，避免 mission 绕过能力边界。
        """
        for v in verbs:
            if not v:
                continue
            norm = normalize_cap(v)
            verb = cap_verb(norm)
            if verb in self.denied:
                continue
            scoped = [c for c in (self.capabilities or set()) if cap_verb(c) == verb]
            if norm == verb and scoped and all(cap_scope(c) is not None for c in scoped):
                self._temp_capabilities.update(scoped)
            else:
                self._temp_capabilities.add(norm)

    def clear_temp(self):
        """清空临时能力令牌（使命结束后回收）。"""
        self._temp_capabilities.clear()

    def is_subset_of(self, parent):
        """不放大原则：本主体的基础能力必须是父主体能力的子集。"""
        if parent is None:
            return self.capabilities is None
        if self.capabilities is None:
            return parent.capabilities is None and not parent.denied
        return all(capability_subset(c, parent) for c in self.capabilities)

    def delegation_chain(self):
        """返回委托链：从最初委托方到自身。"""
        chain = [self.name]
        cur = self.delegate_of
        seen = {self.name}
        while cur and cur not in seen:
            chain.append(cur)
            seen.add(cur)
            parent = AGENT_REGISTRY.get(cur)
            cur = parent.delegate_of if parent else None
        chain.reverse()
        return chain

    def children(self):
        return [a for a in AGENT_REGISTRY.values() if a.delegate_of == self.name]

    def revoke(self, verb: str, propagate: bool = True) -> bool:
        """撤销一项能力；默认向所有后代主体级联撤销（防止子主体保留父权限）。

        对全权主体也有效：会加入 denied，而临时令牌无法覆盖 denied。
        """
        changed = False
        verb = (verb or "").lower()
        if self.capabilities is None:
            if verb not in self.denied:
                self.denied.add(verb)
                changed = True
        else:
            for cap in list(self.capabilities):
                if cap_verb(cap) == verb:
                    self.capabilities.discard(cap)
                    self._revoked_capabilities.add(cap)
                    changed = True
        if verb in self._temp_capabilities:
            self._temp_capabilities.discard(verb)
            changed = True
        for cap in list(self._temp_capabilities):
            if cap_verb(cap) == verb:
                self._temp_capabilities.discard(cap)
                changed = True
        if changed and propagate:
            for child in self.children():
                child.revoke(verb, propagate=True)
        return changed

    def restore(self, verb: str) -> bool:
        """恢复被显式撤销的能力（全权主体撤销 denied；受限主体恢复能力项）。"""
        verb = (verb or "").lower()
        if verb in self.denied:
            self.denied.discard(verb)
            return True
        restored = {c for c in self._revoked_capabilities if cap_verb(c) == verb}
        if not restored:
            return False
        parent = get_agent(self.delegate_of) if self.delegate_of else None
        for cap in restored:
            if parent is not None and not capability_subset(cap, parent):
                continue  # 父主体已失去该权限，不允许恢复越权能力
            if self.capabilities is not None:
                self.capabilities.add(cap)
            self._revoked_capabilities.discard(cap)
        return any(c in (self.capabilities or set()) for c in restored)

    def describe(self, lang="zh"):
        if self.capabilities is None:
            caps = "ALL" if not self.denied else "ALL - " + ", ".join(sorted(self.denied))
        else:
            caps = ", ".join(sorted(self.capabilities))
        chain = " -> ".join(self.delegation_chain())
        if lang == "zh":
            return "主体: %s  角色: %s\n能力: %s\n委托链: %s" % (
                self.name, self.role, caps or "(none)", chain)
        return "subject: %s  role: %s\ncapabilities: %s\ndelegation chain: %s" % (
            self.name, self.role, caps or "(none)", chain)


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


def _assert_no_cycle(name, delegate_of):
    cur_name = delegate_of
    seen = set()
    while cur_name and cur_name not in seen:
        if cur_name == name:
            raise DelegationError("delegate cycle detected: %s" % name)
        seen.add(cur_name)
        cur = AGENT_REGISTRY.get(cur_name)
        cur_name = cur.delegate_of if cur else None


def register_agent(name, role, capabilities, delegate_of=None, enforce=True):
    """注册（或覆盖）一个主体。返回该 Agent。

    enforce=True 时执行两条委托约束：
      1. 委托方必须存在，且委托链不得成环；
      2. 子主体权限不得高于委托方（capability attenuation）。
    """
    parent = None
    if delegate_of:
        parent = AGENT_REGISTRY.get(delegate_of)
        if not parent:
            raise DelegationError("delegator not found: %s" % delegate_of)
        _assert_no_cycle(name, delegate_of)
    a = Agent(name, role, capabilities, delegate_of=delegate_of)
    if enforce and delegate_of and not a.is_subset_of(parent):
        raise DelegationError("capability escalation denied: %s > %s" % (name, delegate_of))
    AGENT_REGISTRY[name] = a
    return a


def unregister_agent(name):
    """移除主体；若仍有后代则拒绝，避免产生悬空委托链。"""
    a = AGENT_REGISTRY.get(name)
    if not a:
        return False
    if a.children():
        return False
    del AGENT_REGISTRY[name]
    return True


def list_agents():
    return sorted(AGENT_REGISTRY.keys())


def revoke_capability(name, verb):
    """撤销主体能力并级联到后代（供 CLI / 测试调用的稳定接口）。"""
    a = get_agent(name)
    if a is None:
        return False
    return a.revoke(verb)


def grant_capability(name, capabilities):
    """向主体追加能力项；委托主体仍受父能力覆盖约束。返回新增数量。"""
    a = get_agent(name)
    if a is None:
        raise DelegationError("agent not found: %s" % name)
    if a.capabilities is None:
        return 0
    parent = get_agent(a.delegate_of) if a.delegate_of else None
    added = 0
    for cap in capabilities:
        norm = normalize_cap(cap)
        if parent is not None and not capability_subset(norm, parent):
            raise DelegationError(
                "capability escalation denied: '%s' > %s" % (norm, a.delegate_of))
        if norm not in a.capabilities:
            a.capabilities.add(norm)
            added += 1
    return added


reset_registry()  # 模块导入即就绪


def _canonical_entry(entry, prev):
    """审计哈希的规范化输入：字段排序 + 紧凑 JSON，排除 hash 自身。"""
    base = {k: v for k, v in entry.items() if k != "hash"}
    base["prev"] = prev
    return json.dumps(base, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))


def _entry_hash(entry, prev):
    return hashlib.sha256(_canonical_entry(entry, prev).encode("utf-8")).hexdigest()


class AuditLog:
    """append-only 审计日志，带 SHA-256 哈希链。

    持久化为 JSONL（每行一条 JSON），位于 build/audit.log。
    新记录携带 seq / prev / hash；`verify()` 可验证新记录的完整性。
    旧版本无哈希记录仍可读取，但会标记为 legacy。
    """

    def __init__(self, path=None, max_memory=1000):
        self.path = path
        self.head_path = (path + ".head") if path else None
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
                        item = json.loads(line)
                        if isinstance(item, dict):
                            self.records.append(item)
                    except ValueError:
                        continue
        except OSError:
            pass

    def record(self, agent_name, command, ok, note="", delegation=None,
               decision="allow"):
        with self._lock:
            last = self.records[-1] if self.records else None
            prev = last.get("hash", "") if last else ""
            seq = ((last.get("seq") or 0) + 1) if last else 1
            if not last or not last.get("seq"):
                seq = len(self.records) + 1
            entry = {
                "t": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "seq": seq,
                "agent": agent_name,
                "cmd": command,
                "ok": bool(ok),
                "note": note,
                "chain": delegation or [],
                "decision": decision,
                "prev": prev,
            }
            entry["hash"] = _entry_hash(entry, prev)
            self.records.append(entry)
            self._flush(entry)
            self._flush_head()
        return entry

    def _flush_head(self):
        """写入尾部锚点，用于发现整段日志被截断。"""
        if not self.head_path:
            return
        try:
            with open(self.head_path, "w", encoding="utf-8") as f:
                json.dump({"count": len(self.records),
                           "seq": self.records[-1].get("seq", len(self.records)),
                           "hash": self.records[-1].get("hash", "")}, f)
        except OSError:
            pass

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

    def filter(self, agent: str = None, cmd: str = None, ok: bool = None,
               decision: str = None):
        """按主体 / 命令前缀 / 执行结果 / 决策过滤审计记录，返回匹配列表。"""
        with self._lock:
            recs = list(self.records)
        if agent:
            recs = [r for r in recs if r.get("agent") == agent]
        if cmd:
            recs = [r for r in recs if str(r.get("cmd", "")).startswith(cmd)]
        if ok is not None:
            recs = [r for r in recs if r.get("ok") == ok]
        if decision:
            recs = [r for r in recs if r.get("decision") == decision]
        return recs

    def verify(self):
        """验证哈希链与尾部锚点。返回 (ok, stats)。

        stats: hashed / legacy / broken_at / reason
        """
        with self._lock:
            recs = list(self.records)
        hashed = [r for r in recs if r.get("hash")]
        legacy = len(recs) - len(hashed)
        stats = {"hashed": len(hashed), "legacy": legacy,
                 "broken_at": None, "reason": ""}
        # 首条带哈希记录作为链锚点（兼容旧版无哈希前缀）
        prev = hashed[0].get("prev", "") if hashed else ""
        for r in hashed:
            if r.get("prev", "") != prev:
                stats["broken_at"] = r.get("seq")
                stats["reason"] = "prev mismatch"
                return False, stats
            if _entry_hash(r, prev) != r.get("hash"):
                stats["broken_at"] = r.get("seq")
                stats["reason"] = "hash mismatch"
                return False, stats
            prev = r["hash"]
        if self.head_path and os.path.exists(self.head_path):
            try:
                with open(self.head_path, "r", encoding="utf-8") as f:
                    head = json.load(f)
                if isinstance(head.get("count"), int) and head["count"] > len(recs):
                    stats["broken_at"] = len(recs)
                    stats["reason"] = "truncated (head=%d, records=%d)" % (
                        head["count"], len(recs))
                    return False, stats
            except (OSError, ValueError):
                pass
        return True, stats

    def stats(self):
        """审计统计：总数 / 成功 / 失败 / 拒绝 / 各主体次数。"""
        with self._lock:
            recs = list(self.records)
        ok = sum(1 for r in recs if r.get("ok"))
        denied = sum(1 for r in recs if r.get("decision") == "deny"
                     or str(r.get("note", "")).startswith(
                         ("denied", "拦截", "blocked", "危险")))
        agents = {}
        for r in recs:
            name = r.get("agent") or "?"
            agents[name] = agents.get(name, 0) + 1
        return {"total": len(recs), "ok": ok, "failed": len(recs) - ok,
                "denied": denied, "agents": agents}

    def render(self, n=20, lang="zh"):
        recs = self.recent(n)
        if not recs:
            return "（审计日志为空）" if lang == "zh" else "(audit log empty)"
        lines = []
        for r in recs:
            mark = "OK " if r["ok"] else "DENY" if r["note"].startswith(("denied", "拦截", "blocked", "危险")) else "FAIL"
            chain = " -> ".join(r["chain"]) if r.get("chain") else r["agent"]
            seq = ("#%s " % r["seq"]) if r.get("seq") else ""
            lines.append("[%s] %s%s %s  %s%s" % (
                r["t"], seq, mark, chain, r["cmd"],
                ("  (%s)" % r["note"]) if r["note"] else ""))
        return "\n".join(lines)
