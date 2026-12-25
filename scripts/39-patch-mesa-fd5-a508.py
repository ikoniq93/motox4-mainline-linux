#!/usr/bin/env python3
import os
import shutil
import struct
from pathlib import Path

so_path = Path("/usr/lib/libgallium-24.2.8.so")
orig_path = Path("/usr/lib/libgallium-24.2.8.so.orig")
tmp_path = Path("/usr/lib/libgallium-24.2.8.so.new")

if not orig_path.exists():
    shutil.copy2(so_path, orig_path)
    print(f"Backed up original {so_path} -> {orig_path}")

buf = bytearray(orig_path.read_bytes())

def find_pkt4_pairs(low16, high16, window=32):
    """Find (off_movz, off_movk, reg_num) constructing (high16 << 16) | low16."""
    matches = []
    movz_pat = 0x52800000 | (low16 << 5)
    movk_pat = 0x72a00000 | (high16 << 5)
    for off in range(0, len(buf) - 4, 4):
        w, = struct.unpack_from("<I", buf, off)
        if (w & 0xffffffe0) == movz_pat:
            rd = w & 0x1f
            for off2 in range(off + 4, min(len(buf), off + window), 4):
                w2, = struct.unpack_from("<I", buf, off2)
                if w2 == (movk_pat | rd):
                    matches.append((off, off2, rd))
                    break
    return matches

patched_count = 0

# 1. REG_A5XX_RB_MODE_CNTL (0x0cc6 -> PKT4 = 0x480cc601): set hbb=1 (bit 1 -> | 0x2)
for off_z, off_k, rd in find_pkt4_pairs(0xc601, 0x480c):
    found_val = False
    for vo in range(max(0, off_z - 16), min(len(buf), off_k + 28), 4):
        vw, = struct.unpack_from("<I", buf, vo)
        # MOVZ Wv, #0x44 (fd5_emit) or MOVZ Wv, #0x04 (fd5_blitter)
        if (vw & 0xffffffe0) == (0x52800000 | (0x44 << 5)):
            rv = vw & 0x1f
            new_vw = 0x52800000 | (0x46 << 5) | rv
            struct.pack_into("<I", buf, vo, new_vw)
            print(f"[RB_MODE_CNTL 3D ] 0x{vo:06x}: 0x0044 -> 0x0046 (hbb=1)")
            patched_count += 1
            found_val = True
            break
        elif (vw & 0xffffffe0) == (0x52800000 | (0x04 << 5)):
            rv = vw & 0x1f
            new_vw = 0x52800000 | (0x06 << 5) | rv
            struct.pack_into("<I", buf, vo, new_vw)
            print(f"[RB_MODE_CNTL 2D ] 0x{vo:06x}: 0x0004 -> 0x0006 (hbb=1)")
            patched_count += 1
            found_val = True
            break
    if not found_val:
        print(f"WARNING: RB_MODE_CNTL PKT4 at 0x{off_z:06x} had unexpected value pattern")

# 2. REG_A5XX_TPL1_MODE_CNTL (0x0f02 -> PKT4 = 0x400f0201): set hbb=1 (bit 7 -> | 0x80)
for off_z, off_k, rd in find_pkt4_pairs(0x0201, 0x400f):
    found_val = False
    for vo in range(max(0, off_z - 16), min(len(buf), off_k + 28), 4):
        vw, = struct.unpack_from("<I", buf, vo)
        # MOVZ Wv, #0x544 (fd5_emit) or MOVZ Wv, #0x344 (fd5_blitter)
        if (vw & 0xffffffe0) == (0x52800000 | (0x544 << 5)):
            rv = vw & 0x1f
            new_vw = 0x52800000 | (0x5c4 << 5) | rv
            struct.pack_into("<I", buf, vo, new_vw)
            print(f"[TPL1_MODE_CNTL 3D] 0x{vo:06x}: 0x0544 -> 0x05c4 (hbb=1)")
            patched_count += 1
            found_val = True
            break
        elif (vw & 0xffffffe0) == (0x52800000 | (0x344 << 5)):
            rv = vw & 0x1f
            new_vw = 0x52800000 | (0x3c4 << 5) | rv
            struct.pack_into("<I", buf, vo, new_vw)
            print(f"[TPL1_MODE_CNTL 2D] 0x{vo:06x}: 0x0344 -> 0x03c4 (hbb=1)")
            patched_count += 1
            found_val = True
            break
    if not found_val:
        print(f"WARNING: TPL1_MODE_CNTL PKT4 at 0x{off_z:06x} had unexpected value pattern")

# 3. REG_A5XX_RB_DBG_ECO_CNTL (0x0cc4 -> PKT4 = 0x400cc401) with 0x00100000:
# Turn into PKT7(CP_NOP, 1) = 0x70100001 so kernel's 1-SP BIT(9) DP2 clock-gating fix is preserved!
for off_z, off_k, rd in find_pkt4_pairs(0xc401, 0x400c):
    for vo in range(max(0, off_z - 16), min(len(buf), off_k + 28), 4):
        vw, = struct.unpack_from("<I", buf, vo)
        if (vw & 0xffffffe0) == 0x52a00200:  # MOVZ Wv, #0x10, lsl #16 (0x00100000)
            struct.pack_into("<I", buf, off_z, 0x52800020 | rd)  # MOVZ Wd, #0x0001
            struct.pack_into("<I", buf, off_k, 0x72ae0200 | rd)  # MOVK Wd, #0x7010, lsl #16
            print(f"[RB_DBG_ECO_CNTL ] 0x{off_z:06x}: PKT4(0x0cc4,1) -> PKT7(CP_NOP,1) (preserves kernel BIT(9) 1-SP fix)")
            patched_count += 1
            break

# 4. REG_A5XX_VPC_DBG_ECO_CNTL (0x0e60 -> PKT4 = 0x400e6001) with 0x00000400:
# Turn into PKT7(CP_NOP, 1) = 0x70100001 so kernel's BIT(23)|BIT(10) (0x00800400) LMLOADKILL_DISABLE is preserved!
for off_z, off_k, rd in find_pkt4_pairs(0x6001, 0x400e):
    for vo in range(max(0, off_z - 16), min(len(buf), off_k + 28), 4):
        vw, = struct.unpack_from("<I", buf, vo)
        if (vw & 0xffffffe0) == (0x52800000 | (0x400 << 5)):  # MOVZ Wv, #0x400
            struct.pack_into("<I", buf, off_z, 0x52800020 | rd)  # MOVZ Wd, #0x0001
            struct.pack_into("<I", buf, off_k, 0x72ae0200 | rd)  # MOVK Wd, #0x7010, lsl #16
            print(f"[VPC_DBG_ECO_CNTL] 0x{off_z:06x}: PKT4(0x0e60,1) -> PKT7(CP_NOP,1) (preserves kernel LMLOADKILL_DISABLE)")
            patched_count += 1
            break

assert patched_count >= 6, f"Expected at least 6 patched sites, got {patched_count}"
tmp_path.write_bytes(buf)
os.chmod(tmp_path, 0o755)
os.replace(tmp_path, so_path)
print(f"Successfully patched {patched_count} register sites in {so_path}!")
