"""SUMERU 0.5.0 回归测试（标准库 unittest，无第三方依赖）。

运行：
  python -m unittest discover -s tests -v
  python build.py test
"""

import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

import codeflow
import config
from agent import (Agent, AuditLog, DelegationError, get_agent,
                   register_agent, reset_registry, revoke_capability)
from control import ControlEngine, guard
from moss import Moss, make_dag, validate_plan_spec


class StubAdapter:
    name = "windows"

    def sysinfo(self):
        return {"platform": "windows", "machine": "x86_64"}


class CodeFlowTests(unittest.TestCase):
    def test_roundtrip_and_wrong_key(self):
        data = ("须弥纳芥子 " * 20).encode("utf-8")
        blob = codeflow.encode(data, config.CODEFLOW_KEY)
        self.assertEqual(codeflow.decode(blob, config.CODEFLOW_KEY), data)
        self.assertNotEqual(
            codeflow.decode(blob, config.CODEFLOW_KEY + "-wrong"), data)


class AgentTests(unittest.TestCase):
    def setUp(self):
        reset_registry()

    def test_default_boundaries(self):
        self.assertTrue(get_agent("user").allows("exec"))
        self.assertFalse(get_agent("moss").allows("exec"))
        self.assertFalse(get_agent("guest").allows("llm"))

    def test_delegation_attenuation(self):
        register_agent("bot", "helper", ["ls", "os"], delegate_of="user")
        self.assertEqual(get_agent("bot").delegation_chain(), ["user", "bot"])
        with self.assertRaises(DelegationError):
            register_agent("evil", "helper", ["exec"], delegate_of="moss")
        with self.assertRaises(DelegationError):
            register_agent("orphan", "helper", ["ls"], delegate_of="nobody")

    def test_delegation_cycle_rejected(self):
        register_agent("a", "helper", ["ls"], delegate_of="user")
        with self.assertRaises(DelegationError):
            register_agent("user", "owner", ["ls"], delegate_of="a")

    def test_scoped_capability(self):
        register_agent("scoped", "worker", ["ls:."], delegate_of="user")
        a = get_agent("scoped")
        self.assertTrue(a.allows("ls", "."))
        self.assertTrue(a.allows("ls", "subdir"))
        self.assertFalse(a.allows("ls", ".."))
        with self.assertRaises(DelegationError):
            register_agent("wide", "worker", ["ls:.."], delegate_of="scoped")

    def test_revocation_propagates(self):
        register_agent("parent", "p", ["ls", "os"], delegate_of="user")
        register_agent("child", "c", ["ls", "os"], delegate_of="parent")
        self.assertTrue(revoke_capability("parent", "os"))
        self.assertFalse(get_agent("parent").allows("os"))
        self.assertFalse(get_agent("child").allows("os"))
        self.assertTrue(get_agent("child").allows("ls"))

    def test_restore_revoked_capability(self):
        register_agent("rest", "worker", ["ls", "os"], delegate_of="user")
        a = get_agent("rest")
        self.assertTrue(a.revoke("os"))
        self.assertFalse(a.allows("os"))
        self.assertTrue(a.restore("os"))
        self.assertTrue(a.allows("os"))

    def test_temp_token_keeps_scope(self):
        register_agent("scoped2", "worker", ["ls:."], delegate_of="user")
        a = get_agent("scoped2")
        a.grant_temp(["ls"])
        self.assertTrue(a.allows("ls", "."))
        self.assertFalse(a.allows("ls", ".."))
        a.clear_temp()


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sumeru-test-")
        self.path = os.path.join(self.tmp, "audit.log")
        self.head = self.path + ".head"

    def tearDown(self):
        for p in (self.path, self.head):
            try:
                os.remove(p)
            except OSError:
                pass
        try:
            os.rmdir(self.tmp)
        except OSError:
            pass

    def test_chain_verify(self):
        log = AuditLog(path=self.path)
        for i in range(3):
            log.record("user", "ls %d" % i, True, delegation=["user"])
        ok, stats = AuditLog(path=self.path).verify()
        self.assertTrue(ok)
        self.assertEqual(stats["hashed"], 3)

    def test_tamper_detected(self):
        log = AuditLog(path=self.path)
        log.record("user", "ls .", True)
        log.record("user", "sysinfo", True)
        with open(self.path, "r", encoding="utf-8") as f:
            lines = f.readlines()
        item = json.loads(lines[0])
        item["cmd"] = "exec malware"
        lines[0] = json.dumps(item, ensure_ascii=False) + "\n"
        with open(self.path, "w", encoding="utf-8") as f:
            f.writelines(lines)
        ok, stats = AuditLog(path=self.path).verify()
        self.assertFalse(ok)
        self.assertIn("hash", stats["reason"])

    def test_truncation_detected(self):
        log = AuditLog(path=self.path)
        log.record("user", "os", True)
        log.record("user", "sysinfo", True)
        with open(self.path, "r", encoding="utf-8") as f:
            first = f.readline()
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(first)
        ok, stats = AuditLog(path=self.path).verify()
        self.assertFalse(ok)
        self.assertIn("truncated", stats["reason"])


class ControlTests(unittest.TestCase):
    def test_guard_variants(self):
        for cmd in ("rm -rf /tmp", "rm -fr /tmp", "mkfs.ext4 /dev/sda",
                    "shutdown -h now", "powershell Remove-Item x -Recurse -Force"):
            blocked, _ = guard(cmd)
            self.assertTrue(blocked, cmd)
        self.assertFalse(guard("rm onefile.txt")[0])

    def test_choke_point_and_scoped_resource(self):
        calls = []

        def dispatch(cmd):
            calls.append(cmd)
            return "OK"

        a = Agent("scoped", "worker", ["ls:."])
        e = ControlEngine(dispatch, StubAdapter(), lang="en", agent=a,
                          audit=AuditLog(path=None))
        self.assertFalse(e.dispatch_atom("ls ..").ok)
        self.assertTrue(e.dispatch_atom("ls .").ok)
        self.assertTrue(e.dispatch_atom("ls sub").ok)
        self.assertFalse(e.dispatch_atom("exec echo hi").ok)

    def test_failure_modes_still_work(self):
        state = {"n": 0}

        def flaky(cmd):
            state["n"] += 1
            return "OK" if state["n"] >= 2 else "unknown command: " + cmd

        e = ControlEngine(flaky, StubAdapter(), lang="en")
        self.assertTrue(e.run(e.retry("os", times=3, backoff=0)).ok)
        fb = ControlEngine(lambda c: "unknown command" if c == "bad"
                           else "OK", StubAdapter(), lang="en")
        self.assertTrue(fb.run(fb.fallback("bad", "os")).ok)


class MossTests(unittest.TestCase):
    def test_inspect_plan_is_dag(self):
        plan = Moss("zh").plan("帮我全面检查系统")
        self.assertFalse(plan.get("empty"))
        self.assertEqual(len(plan["dag"]), 3)
        self.assertTrue(all(not n["deps"] for n in plan["dag"]))

    def test_retry_intent_precedence(self):
        plan = Moss("zh").plan("多次尝试")
        self.assertEqual(plan.get("spec"), "retry os 3")

    def test_keyword_false_positive(self):
        m = Moss("en")
        self.assertEqual(m.understand("also check this")["kind"], "unknown")
        self.assertEqual(m.understand("the cost is high")["kind"], "unknown")

    def test_plan_whitelist(self):
        self.assertTrue(validate_plan_spec("seq os|sysinfo|ls .")[0])
        self.assertFalse(validate_plan_spec("seq os|exec rm -rf /")[0])
        self.assertFalse(validate_plan_spec("seq agent list")[0])
        self.assertFalse(validate_plan_spec("seq os; shutdown")[0])
        self.assertFalse(validate_plan_spec("seq os|ls ..")[0])
        self.assertTrue(validate_plan_spec("seq os|sysinfo|ls")[0])

    def test_dag_builder(self):
        nodes = make_dag(["os", "sysinfo", "ls ."], parallel=True)
        self.assertEqual([n["deps"] for n in nodes], [[], [], []])
        chain = make_dag(["os", "sysinfo"])
        self.assertEqual(chain[1]["deps"], ["n1"])


class CliSmokeTests(unittest.TestCase):
    def setUp(self):
        reset_registry()
        from osctl import CliController, detect_adapter
        self.tmp = tempfile.mkdtemp(prefix="sumeru-cli-")
        self.ctrl = CliController(detect_adapter(), "zh",
                                  audit_path=os.path.join(self.tmp, "audit.log"))

    def tearDown(self):
        for name in ("audit.log", "audit.log.head"):
            try:
                os.remove(os.path.join(self.tmp, name))
            except OSError:
                pass
        try:
            os.rmdir(self.tmp)
        except OSError:
            pass

    def test_cli_scoped_agent(self):
        out = self.ctrl.dispatch("agent create scoped worker ls:. delegate agent")
        self.assertIn("scoped", out)
        self.ctrl.dispatch("agent switch scoped")
        self.assertIn("无权", self.ctrl.dispatch("ls .."))
        self.assertNotIn("无权", self.ctrl.dispatch("ls .")[:40])

    def test_cli_audit_verify_and_stats(self):
        self.ctrl.dispatch("os")
        self.assertIn("完整", self.ctrl.dispatch("audit verify"))
        self.assertIn("总数", self.ctrl.dispatch("audit stats"))

    def test_cli_mission_dry_run_dag(self):
        out = self.ctrl.dispatch("mission --dry-run 全面检查系统")
        self.assertIn("dag", out)
        self.assertIn("deps=-", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
