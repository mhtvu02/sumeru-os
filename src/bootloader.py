"""纯 Python 手写 x86 实模式引导扇区生成器.

不依赖 nasm/as/gcc。直接在字节层面构造 16-bit 实模式指令，
实现一个可交互的极简 CLI 内核（BIOS 图形模式 + int 16h 键盘）。

引导扇区布局：
  0x000-0x1FD : 指令与数据
  0x1FE-0x1FF : 0x55 0xAA 引导签名
加载地址 0x7C00，总长 512 字节。
"""

import struct

from config import LOAD_ADDR, OS_NAME, OS_VERSION


class Asm:
    """极简字节汇编器：管理标号与近跳转(E9/0F8x)重定位。"""

    def __init__(self):
        self.buf = bytearray()
        self.labels = {}
        self.relocs = []  # (patch_pos, label, kind)
        self.addr16 = []  # (patch_pos, label) 绝对地址重定位

    def label(self, name):
        self.labels[name] = len(self.buf)

    def emit(self, *bs):
        for v in bs:
            if isinstance(v, str):
                self.buf.extend(v.encode("ascii"))
            else:
                self.buf.append(v & 0xFF)

    def offset(self, name):
        return self.labels[name]

    def jmp(self, name):
        self.emit(0xE9)
        p = len(self.buf)
        self.emit(0, 0)
        self.relocs.append((p, name, "rel16"))

    def je(self, name):
        self.emit(0x0F, 0x84)
        p = len(self.buf)
        self.emit(0, 0)
        self.relocs.append((p, name, "rel16"))

    def jne(self, name):
        self.emit(0x0F, 0x85)
        p = len(self.buf)
        self.emit(0, 0)
        self.relocs.append((p, name, "rel16"))

    def lea_si(self, name):
        """mov si, imm16 —— 载入标号的绝对地址"""
        self.emit(0xBE)
        p = len(self.buf)
        self.emit(0, 0)
        self.addr16.append((p, name))

    def resolve(self, origin=LOAD_ADDR):
        for p, name, kind in self.relocs:
            rel = self.labels[name] - (p + 2)
            self.buf[p] = rel & 0xFF
            self.buf[p + 1] = (rel >> 8) & 0xFF
        for p, name in self.addr16:
            addr = origin + self.labels[name]
            self.buf[p] = addr & 0xFF
            self.buf[p + 1] = (addr >> 8) & 0xFF


def _cstr(a, name, text):
    """定义一个以 0 结尾、回车换行转义的字符串标号。"""
    a.label(name)
    for ch in text:
        if ch == "\\":
            a.emit(0x5C)
        else:
            a.emit(ord(ch))
    a.emit(0)


def build_boot_sector() -> bytes:
    a = Asm()

    # ---- 初始化段寄存器与栈 ----
    a.label("start")
    a.emit(0xFA)                       # cli
    a.emit(0x31, 0xC0)                 # xor ax,ax
    a.emit(0x8E, 0xD8)                 # mov ds,ax
    a.emit(0x8E, 0xC0)                 # mov es,ax
    a.emit(0x8E, 0xD0)                 # mov ss,ax
    a.emit(0xBC, 0x00, 0x7C)           # mov sp,0x7C00
    a.emit(0xFB)                       # sti
    a.emit(0xFC)                       # cld

    # ---- 清屏 (int10h AH=00 AL=03 -> 80x25 文本) ----
    a.emit(0xB4, 0x00)                 # mov ah,0
    a.emit(0xB0, 0x03)                 # mov al,3
    a.emit(0xCD, 0x10)                 # int 10h

    # ---- 打印横幅 ----
    a.lea_si("banner")
    a.emit(0xE8)                       # call print
    cp = len(a.buf); a.emit(0, 0); a.relocs.append((cp, "print", "rel16"))

    # ---- 主循环 ----
    a.label("main")
    a.lea_si("prompt")
    a.emit(0xE8)
    cp = len(a.buf); a.emit(0, 0); a.relocs.append((cp, "print", "rel16"))

    # 读键 int16h AH=00
    a.emit(0xB4, 0x00)                 # mov ah,0
    a.emit(0xCD, 0x16)                 # int 16h -> AL = 扫描码字符

    # 保存 AL 到内存
    a.emit(0xA2)                       # mov [imm16], al
    a.emit(0, 0)
    keypad = len(a.buf) - 2
    a.addr16.append((keypad, "keybuf"))

    # 回显字符 int10h AH=0E
    a.emit(0xB4, 0x0E)                 # mov ah,0e
    a.emit(0xBB, 0x07, 0x00)           # mov bx,0007
    a.emit(0xCD, 0x10)                 # int 10h

    # 换行 CRLF
    a.emit(0xB4, 0x0E)
    a.emit(0xB0, 0x0D)
    a.emit(0xCD, 0x10)
    a.emit(0xB0, 0x0A)
    a.emit(0xCD, 0x10)

    # 命令派发：读回 keybuf
    a.emit(0xA0)                       # mov al,[imm16]
    a.emit(0, 0)
    a.addr16.append((len(a.buf) - 2, "keybuf"))

    # cmp al,'h' -> help
    a.emit(0x3C, ord('h'))
    a.je("cmd_help")
    # cmp al,'v' -> version
    a.emit(0x3C, ord('v'))
    a.je("cmd_ver")
    # cmp al,'c' -> clear
    a.emit(0x3C, ord('c'))
    a.je("cmd_clear")
    # cmp al,'q' -> halt
    a.emit(0x3C, ord('q'))
    a.je("cmd_halt")
    # 未知命令
    a.lea_si("unknown")
    a.emit(0xE8)
    cp = len(a.buf); a.emit(0, 0); a.relocs.append((cp, "print", "rel16"))
    a.jmp("main")

    a.label("cmd_help")
    a.lea_si("help")
    a.emit(0xE8)
    cp = len(a.buf); a.emit(0, 0); a.relocs.append((cp, "print", "rel16"))
    a.jmp("main")

    a.label("cmd_ver")
    a.lea_si("ver")
    a.emit(0xE8)
    cp = len(a.buf); a.emit(0, 0); a.relocs.append((cp, "print", "rel16"))
    a.jmp("main")

    a.label("cmd_clear")
    a.emit(0xB4, 0x00)
    a.emit(0xB0, 0x03)
    a.emit(0xCD, 0x10)
    a.jmp("main")

    a.label("cmd_halt")
    a.emit(0xFA)                       # cli
    a.label("halt_loop")
    a.emit(0xF4)                       # hlt
    a.jmp("halt_loop")

    # ---- print 子程序：DS:SI 指向以 0 结尾的串 ----
    a.label("print")
    a.label("print_loop")
    a.emit(0xAC)                       # lodsb
    a.emit(0x84, 0xC0)                 # test al,al
    a.je("print_done")
    a.emit(0xB4, 0x0E)                 # mov ah,0e
    a.emit(0xBB, 0x07, 0x00)           # mov bx,0007
    a.emit(0xCD, 0x10)                 # int 10h
    a.jmp("print_loop")
    a.label("print_done")
    a.emit(0xC3)                       # ret

    # ---- 数据区 ----
    _cstr(a, "banner", "%s OS %s - MOSS ONLINE\r\nresident intelligence kernel ready\r\n" % (OS_NAME, OS_VERSION))
    _cstr(a, "prompt", "sumeru>")
    _cstr(a, "help", "CMD: h=help v=ver c=clear q=halt\r\n")
    _cstr(a, "ver", "%s %s / codeflow kernel\r\n" % (OS_NAME, OS_VERSION))
    _cstr(a, "unknown", "? unknown command\r\n")
    a.label("keybuf")
    a.emit(0x00)

    a.resolve(LOAD_ADDR)

    sector = bytearray(a.buf)
    if len(sector) > 510:
        raise RuntimeError("引导扇区代码过大: %d 字节(>510)" % len(sector))
    sector.extend(b"\x00" * (510 - len(sector)))   # 填充到 510
    sector.extend(b"\x55\xAA")                      # 引导签名
    assert len(sector) == 512
    return bytes(sector)


def write_boot_sector(path: str) -> bytes:
    sector = build_boot_sector()
    with open(path, "wb") as f:
        f.write(sector)
    return sector
