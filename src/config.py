"""SUMERU OS - 全局构建配置。

所有可变参数集中于此，便于在单一位置调整系统身份、体积与编码密钥。
"""

# 系统身份
OS_NAME = "SUMERU"
OS_CN = "须弥"
OS_VERSION = "0.1.0"
VOLUME_ID = "SUMERU_OS"          # ISO 卷标（ISO9660 规范：<=32 字节，大写）
PUBLISHER = "SUMERU KERNEL LABS"

# 代码流密钥：只有持有此密钥的同伴可还原内核源码
# 修改此值会使所有已生成的 .stream 文件失效
CODEFLOW_KEY = "sumeru::core::2026::nexus"

# 引导扇区加载地址（实模式）
LOAD_ADDR = 0x7C00

# 目标镜像
ISO_NAME = "SUMERU.iso"
IMG_NAME = "SUMERU.img"
