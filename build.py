"""SUMERU OS 构建入口 (零外部依赖).

用法：
  python build.py build       构建 boot.bin / kernel.stream / SUMERU.iso / SUMERU.img
  python build.py verify      仅校验已有产物
  python build.py selftest    运行代码流 + 组合引擎 + Agent 自检
  python build.py test        运行 tests/ 标准库 unittest 回归测试
  python build.py ctl [zh|en] 进入跨平台 CLI 控制层（交互 REPL）
  python build.py rebuild     清理后重新构建
  python build.py clean       清理 build/ 与 dist/
"""

import json
import os
import shutil
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from console import enable_utf8

enable_utf8()

import config
import codeflow
import bootloader
import iso9660
from osctl import CliController, detect_adapter, interactive

ROOT = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(ROOT, "build")
DIST = os.path.join(ROOT, "dist")


def _w(path, data):
    with open(path, "wb") as f:
        f.write(data)


def build():
    os.makedirs(BUILD, exist_ok=True)
    os.makedirs(DIST, exist_ok=True)

    # 1) 代码流：把"内核清单"编码为乱码流
    manifest = (
        "SUMERU OS %s\n"
        "codeflow kernel manifest\n"
        "commands: h v c q\n"
        "boot: no-emulation el-torito\n"
    ) % config.OS_VERSION
    stream = codeflow.encode(manifest.encode("utf-8"), config.CODEFLOW_KEY)
    stream_path = os.path.join(BUILD, "kernel.stream")
    _w(stream_path, stream)

    # 2) 引导扇区
    sector = bootloader.build_boot_sector()
    boot_path = os.path.join(BUILD, "boot.bin")
    _w(boot_path, sector)

    # 3) README 放入光盘
    readme = (
        "SUMERU OS - minimal bootable kernel\n"
        "Version: %s\n"
        "Boot: BIOS / El Torito no-emulation\n"
        "CLI keys: h=help v=version c=clear q=halt\n"
        "Source code stored as codeflow stream (kernel.stream).\n"
    ) % config.OS_VERSION

    # 4) 打包 ISO
    iso = iso9660.ISOBuilder(
        volume_id=config.VOLUME_ID,
        system_id="SUMERU KERNEL",
        publisher=config.PUBLISHER,
    )
    iso.add_file("README.TXT", readme.encode("ascii"))
    iso.add_file("KERNEL.STREAM", stream)
    image, layout = iso.build(sector)
    iso_path = os.path.join(DIST, config.ISO_NAME)
    _w(iso_path, image)

    # 5) 裸引导镜像(可直接 dd 到 U 盘)
    img_path = os.path.join(DIST, config.IMG_NAME)
    _w(img_path, sector)

    print("[OK] build complete")
    print("  boot sector : %d bytes" % len(sector))
    print("  code stream : %d bytes" % len(stream))
    print("  ISO image   : %d bytes (%d sectors)" % (len(image), layout["total_sectors"]))
    print("  ISO path    : %s" % iso_path)
    print("  IMG path    : %s" % img_path)
    return verify(detail=True)


def verify(detail=False):
    boot_path = os.path.join(BUILD, "boot.bin")
    iso_path = os.path.join(DIST, config.ISO_NAME)
    if not os.path.exists(boot_path) or not os.path.exists(iso_path):
        print("[SKIP] 产物不存在，请先运行 build（boot.bin / %s 缺失）" % config.ISO_NAME)
        return False
    errs = []

    sector = open(boot_path, "rb").read()
    if len(sector) != 512:
        errs.append("boot.bin 大小不是 512: %d" % len(sector))
    if sector[-2:] != b"\x55\xAA":
        errs.append("boot.bin 缺少引导签名 55 AA: %s" % sector[-2:].hex())

    image = open(iso_path, "rb").read()
    S = 2048
    def sector_at(lba):
        return image[lba * S:(lba + 1) * S]

    pvd = sector_at(16)
    if pvd[1:6] != b"CD001" or pvd[0] != 1:
        errs.append("PVD 头无效")
    if sector_at(17)[0] != 0 or sector_at(17)[1:6] != b"CD001":
        errs.append("Boot Record VD 无效")
    if sector_at(18)[0] != 255:
        errs.append("Terminator 无效")
    cat = sector_at(19)
    if cat[0] != 1 or cat[30:32] != b"\x55\xAA":
        errs.append("Boot Catalog Validation 无效")
    if cat[32] != 0x88:
        errs.append("Boot Catalog 初始项不可引导")
    cs = 0
    for i in range(0, 32, 2):
        cs = (cs + struct.unpack("<H", cat[i:i + 2])[0]) & 0xFFFF
    if cs != 0:
        errs.append("Boot Catalog 校验和错误: %04X" % cs)
    boot_lba = struct.unpack("<I", cat[40:44])[0]
    # no-emulation: BIOS 仅加载该光盘扇区的前 512 字节，签名位于偏移 510-511
    boot_img = sector_at(boot_lba)
    if boot_img[510:512] != b"\x55\xAA":
        errs.append("ISO 中引导镜像签名错误(偏移510): %s" % boot_img[510:512].hex())

    # 代码流往返
    st = codeflow.decode_file(os.path.join(BUILD, "kernel.stream"), config.CODEFLOW_KEY)
    if not st.startswith(b"SUMERU OS"):
        errs.append("代码流还原失败")

    if errs:
        print("[FAIL] verify failed:")
        for e in errs:
            print("  -", e)
        return False
    print("[OK] verify passed: 引导签名 / ISO 描述符 / El Torito 校验和 / 代码流往返 均正确")
    if detail:
        print("  卷标=%s  volume_id=%s" % (config.OS_CN, config.VOLUME_ID))
    return True


def selftest():
    ok = codeflow.self_test(config.CODEFLOW_KEY)
    print("[OK] codeflow selftest passed" if ok else "[FAIL] codeflow selftest failed")
    from control import ControlEngine
    stub_adapter = type("StubAdapter", (), {"name": "stub"})()
    checks = ControlEngine(lambda c: "OK", stub_adapter).self_test()
    for name, passed in checks:
        print("  %-12s %s" % (name, "PASS" if passed else "FAIL"))
    combo_ok = all(passed for _, passed in checks)
    print("[OK] combinator selftest passed" if combo_ok else "[FAIL] combinator selftest failed")

    # Agent 模型自检：注册表 / 能力边界 / 委托链 / 审计持久化往返
    a_ok = True
    try:
        from agent import (reset_registry, register_agent, get_agent, AuditLog,
                           DelegationError)
        reset_registry()
        a_ok &= get_agent("user").allows("exec")
        a_ok &= not get_agent("guest").allows("exec")
        register_agent("sub", "worker", ["ls"], delegate_of="agent")
        a_ok &= get_agent("sub").delegation_chain() == ["agent", "sub"]
        # 不放大：agent 无 exec，不能委托出 exec
        try:
            register_agent("bad", "worker", ["exec"], delegate_of="agent")
            a_ok = False
        except DelegationError:
            pass
        # 级联撤销：父主体失去 ls，后代同步失去
        register_agent("p", "parent", ["ls", "os"])
        register_agent("c", "child", ["ls"], delegate_of="p")
        get_agent("p").revoke("ls")
        a_ok &= not get_agent("c").allows("ls")
        # 全权主体也可显式撤销，且临时令牌不能覆盖
        get_agent("user").revoke("exec")
        a_ok &= not get_agent("user").allows("exec")
        get_agent("user").grant_temp(["exec"])
        a_ok &= not get_agent("user").allows("exec")
        get_agent("user").restore("exec")
        a_ok &= get_agent("user").allows("exec")
        # 资源作用域能力：ls 只允许 src，exec 只允许 echo
        register_agent("scoped", "helper", ["ls:src", "exec:echo"], delegate_of="user")
        a_ok &= get_agent("scoped").allows("ls", "src/agent.py")
        a_ok &= not get_agent("scoped").allows("ls", ".")
        a_ok &= get_agent("scoped").allows("exec", "echo")
        a_ok &= not get_agent("scoped").allows("exec", "calc")
        # 父主体显式撤销某项能力，不影响子主体申请其他未撤销能力
        get_agent("user").revoke("exec")
        register_agent("narrow", "helper", ["ls"], delegate_of="user")
        a_ok &= get_agent("narrow").allows("ls")
        get_agent("user").restore("exec")
        # 审计哈希链：读取往返 + 篡改检测 + 尾部截断检测
        p = os.path.join(BUILD, "selftest.audit.log")
        for f in (p, p + ".head"):
            if os.path.exists(f):
                os.remove(f)
        log = AuditLog(path=p)
        log.record("sub", "ls .", True, delegation=["agent", "sub"])
        log.record("sub", "os", True, delegation=["agent", "sub"])
        log.record("sub", "sysinfo", True, delegation=["agent", "sub"])
        a_ok &= AuditLog(path=p).recent(1)[0]["cmd"] == "sysinfo"
        a_ok &= AuditLog(path=p).verify()[0]
        lines = open(p, "r", encoding="utf-8").read().splitlines()
        rec = json.loads(lines[0])
        rec["cmd"] = "rm -rf /"
        lines[0] = json.dumps(rec, ensure_ascii=False)
        with open(p, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        a_ok &= not AuditLog(path=p).verify()[0]
        # 恢复原始记录后，删除最后一行应被尾部锚点检出
        lines = open(p, "r", encoding="utf-8").read().splitlines()
        rec = json.loads(lines[0])
        rec["cmd"] = "ls ."
        lines[0] = json.dumps(rec, ensure_ascii=False)
        with open(p, "w", encoding="utf-8") as f:
            f.write("\n".join(lines[:-1]) + "\n")
        a_ok &= not AuditLog(path=p).verify()[0]
        for f in (p, p + ".head"):
            if os.path.exists(f):
                os.remove(f)
        print("  %-12s %s" % ("agent", "PASS" if a_ok else "FAIL"))
    except Exception as e:
        a_ok = False
        print("  %-12s FAIL (%s)" % ("agent", e))
    print("[OK] agent selftest passed" if a_ok else "[FAIL] agent selftest failed")

    # MOSS 自检：NL 意图路由 / 自主规划 / 嗓音 / 常驻主体
    m_ok = True
    try:
        from moss import self_test as moss_self_test
        from agent import reset_registry, get_agent
        reset_registry()
        for name, passed in moss_self_test():
            print("  %-12s %s" % (name, "PASS" if passed else "FAIL"))
            m_ok &= passed
        moss_agent_ok = get_agent("moss") is not None and not get_agent("moss").allows("exec")
        m_ok &= moss_agent_ok
        print("  %-12s %s" % ("moss_agent", "PASS" if moss_agent_ok else "FAIL"))
    except Exception as e:
        m_ok = False
        print("  %-12s FAIL (%s)" % ("moss", e))
    print("[OK] moss selftest passed" if m_ok else "[FAIL] moss selftest failed")

    # Free-LLM Router 自检：配置往返 / 环境覆盖 / 未配置拒绝 / 密钥脱敏（不联网）
    l_ok = True
    try:
        from llm_router import self_test as llm_self_test
        from agent import reset_registry, get_agent
        reset_registry()
        for name, passed in llm_self_test():
            print("  %-22s %s" % (name, "PASS" if passed else "FAIL"))
            l_ok &= passed
        # moss 主体应获得 llm 能力，guest 不应
        moss_llm_ok = get_agent("moss").allows("llm")
        guest_no_llm = not get_agent("guest").allows("llm")
        l_ok &= moss_llm_ok and guest_no_llm
        print("  %-22s %s" % ("moss_allows_llm", "PASS" if moss_llm_ok else "FAIL"))
        print("  %-22s %s" % ("guest_no_llm", "PASS" if guest_no_llm else "FAIL"))
    except Exception as e:
        l_ok = False
        print("  %-22s FAIL (%s)" % ("llm", e))
    print("[OK] llm selftest passed" if l_ok else "[FAIL] llm selftest failed")

    # CLI 控制层自检：离线验证 guard 黑名单 / 能力越权 / MOSS 自然语言理解，不联网
    c_ok = True
    try:
        reset_registry()
        ctrl = CliController(detect_adapter(), "zh",
                             audit_path=os.path.join(BUILD, "selftest_ctl.audit.log"))
        # 基础命令可执行（user 全权）
        c_ok &= bool(ctrl.dispatch("help"))
        c_ok &= ("platform" in ctrl.dispatch("os").lower() or "平台" in ctrl.dispatch("os"))
        c_ok &= bool(ctrl.dispatch("sysinfo"))
        c_ok &= bool(ctrl.dispatch("ls ."))
        # guard 黑名单：exec rm -rf 被拦截，不触及真实文件系统
        r = ctrl.engine.dispatch_atom("exec rm -rf /tmp")
        c_ok &= (not r.ok)
        # guest 无 llm 能力 -> 越权拒绝
        c_ok &= not get_agent("guest").allows("llm")
        ctrl.current_agent_name = "guest"
        ctrl.engine.set_agent(get_agent("guest"))
        out = ctrl.dispatch("llm ask hi")
        c_ok &= ("无权" in out or "denied" in out.lower() or "拒绝" in out)
        # moss 无 exec 能力 -> 越权拒绝
        c_ok &= not get_agent("moss").allows("exec")
        ctrl.current_agent_name = "moss"
        ctrl.engine.set_agent(get_agent("moss"))
        out = ctrl.dispatch("exec echo hi")
        c_ok &= ("无权" in out or "denied" in out.lower() or "拒绝" in out)
        # 回到 user，MOSS 自然语言理解 -> sysinfo
        ctrl.current_agent_name = "user"
        ctrl.engine.set_agent(get_agent("user"))
        out = ctrl.dispatch("帮我看看系统信息")
        c_ok &= ("sysinfo" in out or "系统信息" in out or "Platform" in out or "平台" in out)
        # 清理自检产生的审计日志
        p = os.path.join(BUILD, "selftest_ctl.audit.log")
        for f in (p, p + ".head"):
            if os.path.exists(f):
                os.remove(f)
        print("  %-12s %s" % ("ctl", "PASS" if c_ok else "FAIL"))
    except Exception as e:
        c_ok = False
        print("  %-12s FAIL (%s)" % ("ctl", e))

    return ok and combo_ok and a_ok and m_ok and l_ok and c_ok


def run_tests():
    """运行标准库 unittest 回归测试（tests/）。"""
    import unittest
    start = os.path.join(ROOT, "tests")
    suite = unittest.defaultTestLoader.discover(start, pattern="test_*.py")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.wasSuccessful():
        print("[OK] unittest passed (%d tests)" % result.testsRun)
        return True
    print("[FAIL] unittest failed")
    return False


def clean():
    for d in (BUILD, DIST):
        if os.path.isdir(d):
            shutil.rmtree(d)
            print("[OK] removed", d)
    print("[OK] clean complete")


def rebuild():
    clean()
    return build()


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    cmd = sys.argv[1]
    ok = True
    if cmd == "build":
        ok = build()
    elif cmd == "verify":
        ok = verify(detail=True)
    elif cmd == "selftest":
        ok = selftest()
    elif cmd in ("test", "unittest"):
        ok = run_tests()
    elif cmd == "ctl":
        lang = sys.argv[2] if len(sys.argv) > 2 else "zh"
        interactive(lang if lang in ("zh", "en") else "zh")
    elif cmd == "clean":
        clean()
    elif cmd == "rebuild":
        ok = rebuild()
    else:
        print("unknown command:", cmd)
        ok = False
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
