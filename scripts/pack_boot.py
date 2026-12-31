#!/usr/bin/env python3
"""把编译出的 Image.gz 打进原厂 boot.img（header v2）：保留原厂 ramdisk / dtb / vbmeta，重写 AVB footer。

用法:
  pack_boot.py <原厂boot.img> <Image.gz> <输出.img> [banner.txt]

说明:
  - 只替换 kernel；ramdisk / second / recovery_dtbo / dtb 原样保留
  - 保留原厂 AVB0 vbmeta blob（解锁 bootloader 后 MTK 不会重新校验其 hash），
    只把 AVB footer 指向新的数据结尾
  - 把 banner 明文写进镜像尾部 padding（方便 grep 检查）
  - 输出与原厂 boot 镜像等大（128 MiB 完整镜像，不裁剪）
"""
import hashlib
import os
import struct
import sys

PAGE = 2048
HDR_V2_SIZE = 1660
TOTAL_SIZE = None  # 自适应 stock 文件大小


def u32(d, o):
    return struct.unpack_from("<I", d, o)[0]


def u64(d, o):
    return struct.unpack_from("<Q", d, o)[0]


def pad(b, ps):
    return b + b"\x00" * ((-len(b)) % ps)


def parse_stock(d):
    if d[:8] != b"ANDROID!":
        raise SystemExit("not an android boot image")
    ps = u32(d, 36) or PAGE
    off = ps
    parts = {}
    for key, size_key in (("kernel", 8), ("ramdisk", 16), ("second", 24)):
        n = u32(d, size_key)
        parts[key] = d[off:off + n]
        off += (n + ps - 1) // ps * ps
    if u32(d, 1632):  # recovery_dtbo
        off = (off + ps - 1) // ps * ps
        n = u32(d, 1632)
        parts["recovery_dtbo"] = d[off:off + n]
        off += (n + ps - 1) // ps * ps
    if u32(d, 1648):  # dtb
        off = (off + ps - 1) // ps * ps
        n = u32(d, 1648)
        parts["dtb"] = d[off:off + n]
    return d, ps, parts


def main():
    global TOTAL_SIZE
    stock_path, kernel_path, out_path = sys.argv[1:4]
    banner_path = sys.argv[4] if len(sys.argv) > 4 else None

    d = open(stock_path, "rb").read()
    TOTAL_SIZE = len(d)
    stock, ps, parts = parse_stock(d)

    # 提取原厂 AVB footer 和 vbmeta blob（AVB footer 是大端）
    avbf = d[-64:]
    if avbf[:4] != b"AVBf":
        raise SystemExit("stock boot has no AVB footer")
    vbmeta_offset = struct.unpack_from(">Q", avbf, 20)[0]
    vbmeta_size = struct.unpack_from(">Q", avbf, 28)[0]
    vbmeta = d[vbmeta_offset:vbmeta_offset + vbmeta_size]
    print("stock vbmeta: offset=%d size=%d magic=%s" % (vbmeta_offset, vbmeta_size, vbmeta[:4]))
    if vbmeta[:4] != b"AVB0":
        raise SystemExit("stock vbmeta magic wrong")

    kernel = open(kernel_path, "rb").read()
    print("kernel: %s (%d bytes)" % (kernel_path, len(kernel)))

    # 重建 header v2
    header = bytearray(HDR_V2_SIZE)
    header[0:8] = b"ANDROID!"
    struct.pack_into("<I", header, 8, len(kernel))
    struct.pack_into("<I", header, 12, u32(stock, 12))
    struct.pack_into("<I", header, 16, len(parts["ramdisk"]))
    struct.pack_into("<I", header, 20, u32(stock, 20))
    struct.pack_into("<I", header, 24, len(parts.get("second", b"")))
    struct.pack_into("<I", header, 28, u32(stock, 28))
    struct.pack_into("<I", header, 32, u32(stock, 32))
    struct.pack_into("<I", header, 36, ps)
    struct.pack_into("<I", header, 40, u32(stock, 40))
    header[44:48] = stock[44:48]
    header[48:64] = stock[48:64]
    header[64:576] = stock[64:576]
    header[608:1152] = stock[608:1152]
    dtbo = parts.get("recovery_dtbo", b"")
    struct.pack_into("<I", header, 1632, len(dtbo))
    struct.pack_into("<Q", header, 1636, u64(stock, 1636) if dtbo else 0)
    struct.pack_into("<I", header, 1644, HDR_V2_SIZE)
    dtb = parts.get("dtb", b"")
    struct.pack_into("<I", header, 1648, len(dtb))
    struct.pack_into("<Q", header, 1652, u64(stock, 1652) if dtb else 0)

    sha = hashlib.sha1()
    for chunk in (kernel, parts["ramdisk"], parts.get("second", b"")):
        sha.update(chunk)
        sha.update(struct.pack("<I", len(chunk)))
    if u32(stock, 40) >= 1:
        sha.update(dtbo)
        sha.update(struct.pack("<I", len(dtbo)))
    if u32(stock, 40) >= 2:
        sha.update(dtb)
        sha.update(struct.pack("<I", len(dtb)))
    header[576:596] = sha.digest()

    # 组装数据区
    body = bytearray()
    body += pad(bytes(header), ps)
    body += pad(kernel, ps)
    body += pad(parts["ramdisk"], ps)
    body += pad(parts.get("second", b""), ps)
    if dtbo:
        body += pad(dtbo, ps)
    if dtb:
        body += pad(dtb, ps)
    data_end = len(pad(bytes(body), ps))  # original_image_size

    # vbmeta 放在数据后（对齐 page，与数据间隔一个 page 的零填充，复刻原厂布局）
    vbmeta_off = data_end + ps
    body = pad(bytes(body), ps)
    body += b"\x00" * ps  # gap
    body += pad(vbmeta, ps)

    # 零填充到 footer 前
    footer_pos = TOTAL_SIZE - 64
    if footer_pos < len(body) + 512:
        raise SystemExit("payload too large")
    pad_len = footer_pos - len(body)
    banner = None
    if banner_path and os.path.isfile(banner_path):
        banner = open(banner_path, "rb").read().rstrip(b"\n") + b"\n"
    if banner and pad_len >= len(banner):
        body += banner + b"\x00" * (pad_len - len(banner))
    else:
        body += b"\x00" * pad_len

    # 重建 AVB footer（保留 vbmeta 原样，只更新偏移）
    footer = bytearray(64)
    footer[0:4] = b"AVBf"
    struct.pack_into(">I", footer, 4, 1)
    struct.pack_into(">I", footer, 8, 0)
    struct.pack_into(">Q", footer, 12, data_end)
    struct.pack_into(">Q", footer, 20, vbmeta_off)
    struct.pack_into(">Q", footer, 28, len(vbmeta))
    img = bytes(body) + bytes(footer)

    open(out_path, "wb").write(img)
    print("wrote %s (%d bytes)" % (out_path, len(img)))
    print("data_end=%d vbmeta_off=%d vbmeta_size=%d" % (data_end, vbmeta_off, len(vbmeta)))
    print("footer(64): magic=%s original_image_size=%d" % (img[-64:-60], data_end))
    print("sha256=%s" % hashlib.sha256(img).hexdigest().upper())
    idx = img.find(b"Linux version")
    print("banner findable at offset:", idx)


if __name__ == "__main__":
    main()
