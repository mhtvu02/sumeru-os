"""纯 Python ISO 9660 + El Torito 可引导光盘镜像生成器.

零第三方依赖。生成结构：
  LBA 16 : Primary Volume Descriptor (PVD)
  LBA 17 : Boot Record Volume Descriptor (El Torito)
  LBA 18 : Volume Descriptor Set Terminator
  LBA 19 : Boot Catalog (Validation + Initial Entry)
  LBA 20 : 引导镜像(512B 引导扇区补到 2048)
  LBA 21 : Type-L 路径表
  LBA 22 : 根目录区
  LBA 23+: 文件内容

支持 no-emulation 模式，可从光盘/U盘被 BIOS 引导。
"""

import struct

SECTOR = 2048

# 固定录制时间：2026-12-13 03:10:00 GMT+8 -> GMT 19:10:00
_rec_date = bytes([126 - 100, 12, 13, 19, 10, 0, 0])  # year since 1900


def _pad(data: bytes, size: int, fill=b"\x00") -> bytes:
    return data + fill * ((size - len(data) % size) % size)


def _both_endian(v: int, width: int) -> bytes:
    return v.to_bytes(width, "little") + v.to_bytes(width, "big")


def _dir_record(lba: int, size: int, flags: int, ident: bytes) -> bytes:
    """构造一个 ISO9660 目录记录。"""
    ident_field = ident if ident else b"\x00"
    rec_len = 33 + len(ident_field)
    if rec_len % 2:
        rec_len += 1
    r = bytearray(rec_len)
    r[0] = rec_len
    r[1] = 0
    r[2:6] = struct.pack("<I", lba)
    r[6:10] = struct.pack("<I", lba)[::-1]
    r[10:14] = struct.pack("<I", size)
    r[14:18] = struct.pack("<I", size)[::-1]
    r[18:25] = _rec_date
    r[25] = flags
    r[26] = 0
    r[27] = 0
    r[28:32] = _both_endian(1, 2)
    r[32] = len(ident_field)
    r[33:33 + len(ident_field)] = ident_field
    return bytes(r)


def _iso_name(name: str) -> bytes:
    """转换为 ISO9660 文件标识：大写 + ;1 版本。"""
    base = name.upper().replace("_", "_").encode("ascii")
    return base + b";1"


class ISOBuilder:
    def __init__(self, volume_id: str, system_id: str, publisher: str):
        self.volume_id = volume_id.encode("ascii")[:32]
        self.system_id = system_id.encode("ascii")[:32]
        self.publisher = publisher.encode("ascii")[:128]
        self.files = []  # (name, data_bytes)

    def add_file(self, name: str, data: bytes):
        ident = _iso_name(name)
        if len(ident) > 110:
            raise ValueError("文件名过长: %s" % name)
        self.files.append((ident, data))

    def _layout(self):
        """返回 LBA 分配表。"""
        n = len(self.files)
        layout = {
            "pvd": 16,
            "bootrec": 17,
            "term": 18,
            "catalog": 19,
            "bootimg": 20,
            "path": 21,
            "rootdir": 22,
        }
        lba = 23
        file_lbas = []
        for _, data in self.files:
            file_lbas.append(lba)
            lba += max(1, (len(data) + SECTOR - 1) // SECTOR)
        layout["file_lbas"] = file_lbas
        layout["total_sectors"] = lba
        return layout

    def build_pvd(self, layout, root_lba: int, root_size: int, path_size: int) -> bytes:
        p = bytearray(SECTOR)
        p[0] = 1
        p[1:6] = b"CD001"
        p[6] = 1
        p[7] = 0
        p[8:8 + len(self.system_id)] = self.system_id
        p[40:40 + len(self.volume_id)] = self.volume_id
        total = layout["total_sectors"]
        p[80:88] = _both_endian(total, 4)
        p[120:124] = _both_endian(1, 2)
        p[124:128] = _both_endian(1, 2)
        p[128:132] = _both_endian(SECTOR, 2)
        p[132:140] = _both_endian(path_size, 4)
        p[140:144] = struct.pack("<I", layout["path"])
        p[144:148] = b"\x00" * 4
        root_rec = _dir_record(root_lba, root_size, 2, b"")
        p[148:148 + len(root_rec)] = root_rec
        p[182:182 + len(self.publisher)] = self.publisher
        p[318:318 + len(self.publisher)] = self.publisher  # data preparer
        p[454:454 + len(self.publisher)] = self.publisher  # application
        p[883] = 1  # file structure version
        return bytes(p)

    def build_boot_record(self, catalog_lba: int) -> bytes:
        b = bytearray(SECTOR)
        b[0] = 0
        b[1:6] = b"CD001"
        b[6] = 1
        ident = b"EL TORITO SPECIFICATION"
        b[8:8 + len(ident)] = ident
        b[40:44] = struct.pack("<I", catalog_lba)
        return bytes(b)

    def build_terminator(self) -> bytes:
        t = bytearray(SECTOR)
        t[0] = 255
        t[1:6] = b"CD001"
        t[6] = 1
        return bytes(t)

    def build_catalog(self, boot_lba: int) -> bytes:
        cat = bytearray(64)
        # Validation entry
        cat[0] = 1
        cat[1] = 0  # BIOS platform
        msg = b"SUMERU BOOT CATALOG     "
        cat[4:4 + len(msg)] = msg
        cat[30] = 0x55
        cat[31] = 0xAA
        checksum = 0
        for i in range(0, 32, 2):
            checksum = (checksum + struct.unpack("<H", cat[i:i + 2])[0]) & 0xFFFF
        fix = (0x0000 - checksum) & 0xFFFF
        cat[28:30] = struct.pack("<H", fix)
        # Initial/Default entry
        cat[32] = 0x88       # bootable
        cat[33] = 0x00       # no emulation
        cat[34:36] = b"\x00\x00"  # load segment -> 0x7C00
        cat[37] = 0
        cat[38:40] = struct.pack("<H", 1)  # load 1 sector (512B)
        cat[40:44] = struct.pack("<I", boot_lba)
        return bytes(cat) + b"\x00" * (SECTOR - 64)

    def build_path_table(self, root_lba: int) -> bytes:
        # root entry: id len=1, id=0x00, parent=1
        entry = bytearray(8)
        entry[0] = 1
        entry[2:6] = struct.pack("<I", root_lba)
        entry[6:8] = struct.pack("<H", 1)
        entry += b"\x00"  # id
        if len(entry) % 2:
            entry += b"\x00"
        return bytes(entry)

    def build_root_dir(self, layout) -> bytes:
        d = bytearray()
        rl = layout["rootdir"]
        # "." and ".." both point to root
        d += _dir_record(rl, SECTOR, 2, b"\x01")
        d += _dir_record(rl, SECTOR, 2, b"\x00")
        for (ident, data), lba in zip(self.files, layout["file_lbas"]):
            d += _dir_record(lba, len(data), 0, ident)
        return bytes(_pad(bytes(d), SECTOR))

    def build(self, boot_sector: bytes) -> bytes:
        layout = self._layout()
        root_dir = self.build_root_dir(layout)
        path_table = self.build_path_table(layout["rootdir"])
        pvd = self.build_pvd(layout, layout["rootdir"], len(root_dir), len(path_table))
        boot_rec = self.build_boot_record(layout["catalog"])
        term = self.build_terminator()
        catalog = self.build_catalog(layout["bootimg"])
        boot_img = _pad(boot_sector, SECTOR)

        total = layout["total_sectors"]
        image = bytearray(SECTOR * total)
        image[SECTOR * layout["pvd"]:SECTOR * (layout["pvd"] + 1)] = pvd
        image[SECTOR * layout["bootrec"]:SECTOR * (layout["bootrec"] + 1)] = boot_rec
        image[SECTOR * layout["term"]:SECTOR * (layout["term"] + 1)] = term
        image[SECTOR * layout["catalog"]:SECTOR * (layout["catalog"] + 1)] = catalog
        image[SECTOR * layout["bootimg"]:SECTOR * (layout["bootimg"] + 1)] = boot_img
        image[SECTOR * layout["path"]:SECTOR * (layout["path"] + 1)] = _pad(path_table, SECTOR)
        image[SECTOR * layout["rootdir"]:SECTOR * (layout["rootdir"] + 1)] = root_dir
        for (_, data), lba in zip(self.files, layout["file_lbas"]):
            off = SECTOR * lba
            image[off:off + len(data)] = data

        return bytes(image), layout
