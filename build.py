"""SUMERU OS 构建入口 (零外部依赖).

用法：
  python build.py build     构建 boot.bin / kernel.stream / SUMERU.iso / SUMERU.img
  python build.py verify    仅校验已有产物
  python build.py selftest  运行代码流自检
  python build.py ctl       进入跨平台 CLI 控制层
"""

import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

import config
import codeflow
import bootloader
import iso9660
from osctl import CliController, detect_adapter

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
    verify(detail=True)


def verify(detail=False):
    boot_path = os.path.join(BUILD, "boot.bin")
    iso_path = os.path.join(DIST, config.ISO_NAME)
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
    return ok and combo_ok


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    cmd = sys.argv[1]
    if cmd == "build":
        build()
    elif cmd == "verify":
        verify(detail=True)
    elif cmd == "selftest":
        selftest()
    elif cmd == "ctl":
        print(CliController(detect_adapter()).dispatch("help"))
    else:
        print("unknown command:", cmd)


if __name__ == "__main__":
    main()
