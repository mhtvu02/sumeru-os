"""CodeFlow - SUMERU OS 专有"代码流"编码器.

设计目标：
  1. 源码/内核字符串在磁盘上以不可读的字节流(.stream)形式存在；
  2. 只有持有正确密钥的实现(本文件 + config.CODEFLOW_KEY)可还原；
  3. 零第三方依赖，全部基于标准库 hashlib。

编码格式(v1):
  [MAGIC 4B][VER 1B][LEN 4B little][PAYLOAD]
  PAYLOAD[i] = plain[i] XOR keystream[key,i]
  keystream 由 SHA256(key || 8B counter) 级联生成，属于流式密钥。

注意：这是"混淆/专有封装"，并非用于对抗密码分析的强加密。
"""

import hashlib
import struct

MAGIC = b"SMRU"
VERSION = 1
_HEADER = 9  # 4 + 1 + 4


def _keystream(key: str, n: int) -> bytes:
    """按 counter 模式生成确定性密钥流。"""
    key_bytes = key.encode("utf-8")
    out = bytearray()
    counter = 0
    while len(out) < n:
        block = hashlib.sha256(key_bytes + struct.pack("<Q", counter)).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:n])


def encode(plain: bytes, key: str) -> bytes:
    """把明文编码成代码流。"""
    if isinstance(plain, str):
        plain = plain.encode("utf-8")
    ks = _keystream(key, len(plain))
    payload = bytes(p ^ k for p, k in zip(plain, ks))
    header = MAGIC + bytes([VERSION]) + struct.pack("<I", len(plain))
    return header + payload


def decode(stream: bytes, key: str) -> bytes:
    """把代码流还原成明文。校验魔数、版本与长度。"""
    if len(stream) < _HEADER:
        raise ValueError("代码流过短，无法读取头部")
    if stream[:4] != MAGIC:
        raise ValueError("代码流魔数不匹配：不是 SUMERU 代码流")
    if stream[4] != VERSION:
        raise ValueError("代码流版本不支持: %d" % stream[4])
    length = struct.unpack("<I", stream[5:9])[0]
    payload = stream[_HEADER:]
    if len(payload) < length:
        raise ValueError("代码流被截断：期望 %d 字节，实际 %d" % (length, len(payload)))
    payload = payload[:length]
    ks = _keystream(key, length)
    return bytes(p ^ k for p, k in zip(payload, ks))


def encode_file(src_path: str, dst_path: str, key: str) -> int:
    with open(src_path, "rb") as f:
        data = f.read()
    blob = encode(data, key)
    with open(dst_path, "wb") as f:
        f.write(blob)
    return len(blob)


def decode_file(stream_path: str, key: str) -> bytes:
    with open(stream_path, "rb") as f:
        return decode(f.read(), key)


def self_test(key: str) -> bool:
    samples = [
        b"",
        b"A",
        b"SUMERU OS codeflow selftest 1234567890",
        bytes(range(256)),
        ("须弥纳芥子 - " * 50).encode("utf-8"),
    ]
    for s in samples:
        blob = encode(s, key)
        assert decode(blob, key) == s, "编解码往返失败"
        assert blob[:4] == MAGIC, "魔数错误"
    # 错误密钥必须失败或产出不同结果
    blob = encode(b"secret", key)
    assert decode(blob, key + "x") != b"secret", "错误密钥不应还原明文"
    return True
