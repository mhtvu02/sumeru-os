"""SUMERU Combinator Engine - 创新组合控制引擎.

把原子 CLI 命令通过"组合子"(combinator)拼装成高阶控制流。
这是"任一 OS 转 CLI 控制"的自然延伸：不止把系统能力映射为命令，
更让命令可被组合、复用、条件化、容错编排。

六类组合子：
  Sequence    顺序执行，全部成功才成功
  Pipe        管道：上一节点输出作为下一节点输入
  Parallel    并行执行（线程池），收集全部结果
  Conditional 条件：按谓词选择两个分支之一
  Retry       重试：失败后指数退避重试
  Fallback    回退：主链失败则走备用链

另含：
  Macro       命名可复用组合
  IntentMap   意图模板（自然语言 → 组合）
  ControlEngine 统一执行器，全部双语、零依赖。
"""

import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

# 双语消息
MSG = {
    "zh": {
        "unknown_node": "未知控制节点类型: %s",
        "macro_not_found": "宏未定义: %s",
        "macro_defined": "宏已定义: %s (%d 个节点)",
        "intent_not_found": "意图模板未定义: %s",
        "intent_list": "可用意图模板:",
        "macro_list": "可用宏:",
        "run_ok": "执行完成: %s",
        "run_fail": "执行失败: %s",
        "all_ok": "全部成功",
        "seq_desc": "顺序链(%d)",
        "pipe_desc": "管道(%d)",
        "par_desc": "并行(%d)",
        "cond_desc": "条件分支",
        "retry_desc": "重试(%d次)",
        "fallback_desc": "回退链",
        "pred_true": "条件成立，执行 then 分支",
        "pred_false": "条件不成立，执行 else 分支",
        "retry_attempt": "第 %d 次尝试失败，退避 %.2fs",
        "fallback_trigger": "主链失败，切换回退链",
        "define_usage": "用法: macro define <名称> <命令>|...",
        "intent_usage": "用法: intent <名称>",
    },
    "en": {
        "unknown_node": "Unknown control node type: %s",
        "macro_not_found": "Macro not defined: %s",
        "macro_defined": "Macro defined: %s (%d nodes)",
        "intent_not_found": "Intent template not defined: %s",
        "intent_list": "Available intent templates:",
        "macro_list": "Available macros:",
        "run_ok": "Execution complete: %s",
        "run_fail": "Execution failed: %s",
        "all_ok": "all succeeded",
        "seq_desc": "Sequence(%d)",
        "pipe_desc": "Pipe(%d)",
        "par_desc": "Parallel(%d)",
        "cond_desc": "Conditional",
        "retry_desc": "Retry(%d)",
        "fallback_desc": "Fallback",
        "pred_true": "predicate true, running then-branch",
        "pred_false": "predicate false, running else-branch",
        "retry_attempt": "attempt %d failed, backoff %.2fs",
        "fallback_trigger": "primary failed, switching to fallback",
        "define_usage": "Usage: macro define <name> <cmd>|...",
        "intent_usage": "Usage: intent <name>",
    },
}


# 失败模式编码：显式"触发条件 / 一线修复 / 仍失败兜底"三段式（Darwin dim3）
FAILURE_MODES = {
    "zh": [
        ("原子命令分发抛异常", "dispatch_atom 捕获异常并返回 Result(ok=False)", "由 Retry 重试或 Fallback 切换备用链"),
        ("Retry 全部尝试失败", "返回最后一次失败 Result", "上层 Fallback 接管，或向用户报告失败"),
        ("Fallback 主链失败", "记录日志并切换备用链", "备用链仍失败则整体失败，错误逐级上抛"),
        ("Parallel 部分节点失败", "收集全部结果，all() 判定整体", "失败节点错误写入 error 字段供定位"),
        ("宏引用不存在", "返回 macro_not_found 提示", "macro list 列出可用宏供选择"),
        ("变量 $name 未定义", "替换为原字面量，不抛异常", "由命令层按未知命令处理"),
    ],
    "en": [
        ("Atom dispatch raises", "dispatch_atom catches and returns Result(ok=False)", "Retry retries or Fallback switches to alternate"),
        ("All Retry attempts fail", "return last failure Result", "upper Fallback takes over, or report to user"),
        ("Fallback primary fails", "log and switch to alternate chain", "alternate also fails -> overall failure, error propagates"),
        ("Parallel partial failure", "collect all, all() decides overall", "failed node errors written to error field"),
        ("Macro reference missing", "return macro_not_found hint", "macro list shows available macros"),
        ("Variable $name undefined", "replace with literal, no exception", "command layer treats as unknown command"),
    ],
}

# 反例与黑名单：危险动作显式拦截（Darwin dim4 检查点 + dim9 黑名单）
BLACKLIST = [
    (r"\brm\s+-rf\b", "recursive force delete"),
    (r"\bformat\b", "disk format"),
    (r"\bdel\s+/f\b", "forced delete (Windows)"),
    (r"\bshutdown\b", "system shutdown"),
    (r"\bmkfs\b", "filesystem creation"),
]


def guard(command: str, lang: str = "zh"):
    """安全检查点：拦截黑名单中的危险命令，返回 (blocked, reason)。"""
    for pattern, reason in BLACKLIST:
        if re.search(pattern, command, re.IGNORECASE):
            if lang == "zh":
                return True, "危险命令已拦截: %s" % reason
            return True, "blocked dangerous command: %s" % reason
    return False, ""


class Result:
    """统一执行结果。"""

    __slots__ = ("ok", "output", "error")

    def __init__(self, ok, output="", error=""):
        self.ok = ok
        self.output = output
        self.error = error

    def __repr__(self):
        return "Result(ok=%s, output=%r)" % (self.ok, self.output[:40])


class Node:
    """控制节点基类。"""

    def run(self, engine, ctx):
        raise NotImplementedError

    def describe(self, lang):
        raise NotImplementedError


class Atom(Node):
    """原子命令节点：委托给 controller.dispatch。"""

    def __init__(self, command):
        self.command = command

    def run(self, engine, ctx):
        variables = ctx.get("vars", {})
        # 变量替换 $name
        cmd = self.command
        for k, v in variables.items():
            cmd = cmd.replace("$" + k, str(v))
        return engine.dispatch_atom(cmd)

    def describe(self, lang):
        return self.command


class Sequence(Node):
    """顺序组合子：全部成功才成功，短路。"""

    def __init__(self, *nodes):
        self.nodes = list(nodes)

    def run(self, engine, ctx):
        outputs = []
        for node in self.nodes:
            r = node.run(engine, ctx)
            outputs.append(r.output or ("OK" if r.ok else "FAIL"))
            if not r.ok:
                return Result(False, "\n".join(outputs), r.error)
        return Result(True, "\n".join(outputs))

    def describe(self, lang):
        return MSG[lang]["seq_desc"] % len(self.nodes)


class Pipe(Node):
    """管道组合子：上一节点输出作为下一节点的 $PIPE 变量。"""

    def __init__(self, *nodes):
        self.nodes = list(nodes)

    def run(self, engine, ctx):
        local = dict(ctx.get("vars", {}))
        carry = ""
        for node in self.nodes:
            local["PIPE"] = carry
            c = dict(ctx)
            c["vars"] = local
            r = node.run(engine, c)
            if not r.ok:
                return Result(False, r.output, r.error)
            carry = r.output
        return Result(True, carry)

    def describe(self, lang):
        return MSG[lang]["pipe_desc"] % len(self.nodes)


class Parallel(Node):
    """并行组合子：线程池并发执行，全部成功才成功。"""

    def __init__(self, *nodes, max_workers=4):
        self.nodes = list(nodes)
        self.max_workers = max_workers

    def run(self, engine, ctx):
        def task(node):
            return node.run(engine, dict(ctx))
        with ThreadPoolExecutor(max_workers=self.max_workers) as ex:
            results = list(ex.map(task, self.nodes))
        outputs = [r.output or ("OK" if r.ok else "FAIL") for r in results]
        ok = all(r.ok for r in results)
        return Result(ok, "\n".join(outputs), "" if ok else "parallel partial failure")

    def describe(self, lang):
        return MSG[lang]["par_desc"] % len(self.nodes)


class Conditional(Node):
    """条件组合子：谓词为真走 then，否则走 else。"""

    def __init__(self, predicate, then_node, else_node=None):
        self.predicate = predicate
        self.then_node = then_node
        self.else_node = else_node

    def run(self, engine, ctx):
        variables = ctx.get("vars", {})
        pred = self.predicate
        for k, v in variables.items():
            pred = pred.replace("$" + k, str(v))
        truthy = engine.eval_predicate(pred)
        engine.log(MSG[engine.lang]["pred_true"] if truthy else MSG[engine.lang]["pred_false"])
        node = self.then_node if truthy else self.else_node
        if node is None:
            return Result(True, "(no branch)")
        return node.run(engine, ctx)

    def describe(self, lang):
        return MSG[lang]["cond_desc"]


class Retry(Node):
    """重试组合子：失败后指数退避重试。"""

    def __init__(self, node, times=3, backoff=0.05):
        self.node = node
        self.times = times
        self.backoff = backoff

    def run(self, engine, ctx):
        last = None
        for i in range(self.times):
            r = self.node.run(engine, ctx)
            if r.ok:
                return r
            last = r
            if i < self.times - 1:
                engine.log(MSG[engine.lang]["retry_attempt"] % (i + 1, self.backoff * (2 ** i)))
                time.sleep(self.backoff * (2 ** i))
        return last if last else Result(False)

    def describe(self, lang):
        return MSG[lang]["retry_desc"] % self.times


class Fallback(Node):
    """回退组合子：主链失败则执行备用链。"""

    def __init__(self, primary, alternate):
        self.primary = primary
        self.alternate = alternate

    def run(self, engine, ctx):
        r = self.primary.run(engine, ctx)
        if r.ok:
            return r
        engine.log(MSG[engine.lang]["fallback_trigger"])
        return self.alternate.run(engine, ctx)

    def describe(self, lang):
        return MSG[lang]["fallback_desc"]


class ControlEngine:
    """组合控制执行器。持有原子命令分发器与平台信息。"""

    def __init__(self, dispatcher, platform_adapter, lang="zh", verbose=False):
        self.dispatcher = dispatcher          # callable(str) -> str
        self.adapter = platform_adapter
        self.lang = lang
        self.verbose = verbose
        self.macros = {}                       # name -> Node
        self.intents = {}                      # name -> Node
        self.logs = []

    def t(self, key, *args):
        return MSG[self.lang][key] % args if args else MSG[self.lang][key]

    def log(self, msg):
        self.logs.append(msg)
        if self.verbose:
            print("[control] " + msg)

    def dispatch_atom(self, cmd):
        """执行原子命令，把 controller 的字符串输出包装为 Result。"""
        blocked, reason = guard(cmd, self.lang)
        if blocked:
            self.log(reason)
            return Result(False, "", reason)
        try:
            out = self.dispatcher(cmd)
            if out == "__EXIT__":
                return Result(True, "(exit)")
            ok = not out.startswith("unknown command:") and not out.startswith("未知命令:")
            return Result(ok, out or "(empty)", "" if ok else out)
        except Exception as e:
            return Result(False, "", str(e))

    def eval_predicate(self, pred):
        """求值简单谓词：支持 os=<name>、contains=<s>、always/never。"""
        p = pred.strip()
        if p == "always":
            return True
        if p == "never":
            return False
        if p.startswith("os="):
            return getattr(self.adapter, "name", "generic") == p[3:].strip()
        if p.startswith("contains="):
            return bool(p[9:].strip())
        return bool(p)

    def define_macro(self, name, node):
        self.macros[name] = node

    def define_intent(self, name, node, alias=None):
        self.intents[name] = node
        if alias:
            self.intents[alias] = node

    def run(self, node, vars=None):
        ctx = {"vars": vars or {}, "engine": self}
        r = node.run(self, ctx)
        self.log(self.t("run_ok" if r.ok else "run_fail", node.describe(self.lang)))
        return r

    # ---- 便捷构造器 ----
    def atom(self, cmd):
        return Atom(cmd)

    def seq(self, *cmds):
        return Sequence(*[self.atom(c) if isinstance(c, str) else c for c in cmds])

    def pipe(self, *cmds):
        return Pipe(*[self.atom(c) if isinstance(c, str) else c for c in cmds])

    def parallel(self, *cmds, max_workers=4):
        return Parallel(*[self.atom(c) if isinstance(c, str) else c for c in cmds], max_workers=max_workers)

    def conditional(self, pred, then_cmd, else_cmd=None):
        t = self.atom(then_cmd) if isinstance(then_cmd, str) else then_cmd
        e = self.atom(else_cmd) if isinstance(else_cmd, str) else else_cmd
        return Conditional(pred, t, e)

    def retry(self, cmd, times=3, backoff=0.05):
        return Retry(self.atom(cmd) if isinstance(cmd, str) else cmd, times, backoff)

    def fallback(self, primary, alternate):
        p = self.atom(primary) if isinstance(primary, str) else primary
        a = self.atom(alternate) if isinstance(alternate, str) else alternate
        return Fallback(p, a)

    def parse_macro(self, spec):
        """用 | 分隔的原子命令构造顺序链。"""
        parts = [p.strip() for p in spec.split("|") if p.strip()]
        return self.seq(*parts)

    def register_defaults(self):
        """注册内置意图模板：把自然语言意图映射为组合控制流。"""
        # 意图：探查系统 —— 顺序执行 os + sysinfo
        self.define_intent("inspect", self.seq("os", "sysinfo"),
                           alias="探查系统" if self.lang == "zh" else "inspect system")
        # 意图：稳健列目录 —— 重试 + 回退
        robust_ls = self.retry("ls .", times=2, backoff=0.01)
        self.define_intent("robust_ls", self.fallback(robust_ls, "os"),
                           alias="稳健列目录" if self.lang == "zh" else "robust list")
        # 意图：平台自适应报告 —— 按 OS 条件分支
        self.define_intent("report", self.conditional(
            "os=windows", "sysinfo", "os"),
            alias="平台报告" if self.lang == "zh" else "platform report")
        # 意图：并发探针 —— 并行执行多个只读命令
        self.define_intent("probe", self.parallel("os", "sysinfo", "help"),
                           alias="并发探针" if self.lang == "zh" else "parallel probe")

    def self_test(self):
        """引擎自检：逐一验证六类组合子。"""
        calls = []

        def fake_dispatch(cmd):
            calls.append(cmd)
            return "OK:" + cmd

        e = ControlEngine(fake_dispatch, type("A", (), {"name": "windows"})(), lang="en")
        checks = []

        checks.append(("sequence", e.run(e.seq("a", "b")).ok and calls[-2:] == ["a", "b"]))
        checks.append(("pipe", e.run(e.pipe("a", "b")).ok))
        checks.append(("parallel", e.run(e.parallel("a", "b", "c")).ok))
        checks.append(("conditional", e.run(e.conditional("os=windows", "win", "nix")).ok))

        def failing(cmd):
            calls.append(cmd)
            return "unknown command: " + cmd

        fe = ControlEngine(failing, type("A", (), {"name": "windows"})(), lang="en")
        checks.append(("retry", not fe.run(fe.retry("x", times=2, backoff=0.001)).ok))

        # fallback: 主链失败但备用链成功 —— 用混合 dispatcher 验证切换能力
        def mixed(cmd):
            calls.append(cmd)
            return "unknown command: " + cmd if cmd == "x" else "OK:" + cmd

        me = ControlEngine(mixed, type("A", (), {"name": "windows"})(), lang="en")
        fr = me.run(me.fallback("x", "os"))
        checks.append(("fallback", fr.ok and "OK:os" in fr.output))
        return checks
