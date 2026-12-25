#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
B="$WS/device-dump/lineage22_boot_b.img"
A="$WS/build/motox4-linux7.3-slot-a.img"

echo "=== 1. Compare boot headers ==="
echo "--- lineage22_boot_b.img ---"
unpack_bootimg --boot_img "$B" --out /tmp/ub_b | head -n 25
echo "--- motox4-linux7.3-slot-a.img ---"
unpack_bootimg --boot_img "$A" --out /tmp/ub_a | head -n 25

echo "=== 2. Check bytes after kernel+ramdisk in lineage22_boot_b.img ==="
python3 - <<'PY'
import struct
for name, path in [("lineage22_boot_b", "/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4/device-dump/lineage22_boot_b.img"),
                   ("original_boot_a", "/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4/device-dump/original_boot_a.img"),
                   ("linux73_slot_a", "/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4/build/motox4-linux7.3-slot-a.img")]:
    with open(path, "rb") as f:
        hdr = f.read(4096)
        magic, ksize, kaddr, rsize, raddr, ssize, saddr, taddr, psize, hv, osv = struct.unpack("<8s10I", hdr[:48])
        def align(x, p): return ((x + p - 1) // p) * p
        end_payload = psize + align(ksize, psize) + align(rsize, psize) + align(ssize, psize)
        f.seek(0, 2)
        total = f.tell()
        f.seek(end_payload)
        tail = f.read(min(4096, total - end_payload))
        nonzero_tail = [i for i, b in enumerate(tail) if b != 0]
        print(f"{name}: total={total} end_payload={end_payload} ksize={ksize} rsize={rsize} osv=0x{osv:08x} tail_first64={tail[:64]!r}")
        # Also search for AVB0 or signatures in remainder
        f.seek(end_payload)
        rem = f.read()
        for sig in [b"AVB0", b"ANDROID", b"\xd0\x0d\xfe\xed", b"SignerVer"]:
            idx = rem.find(sig)
            if idx != -1:
                print(f"  found {sig!r} at end_payload + {idx} (abs {end_payload + idx})")
        # Find DTB magic d00dfeed inside kernel
        f.seek(psize)
        kdata = f.read(ksize)
        off = 0
        dtbs = []
        while True:
            idx = kdata.find(b"\xd0\x0d\xfe\xed", off)
            if idx == -1: break
            dtbs.append(idx)
            off = idx + 4
        print(f"  DTB magics inside kernel ({len(dtbs)}): {dtbs[:10]}")
PY

echo "=== 3. Check qcom,msm-id / board-id / pmic-id in downstream-payton.dts vs sdm630-motorola-payton-boe.dtb ==="
grep -E "msm-id|board-id|pmic-id|model =|compatible =" "$WS/device-dump/downstream-payton.dts" | head -n 15
echo "--- mainline dtb ---"
dtc -I dtb -O dts "$WS/build/sdm630-motorola-payton-boe.dtb" 2>/dev/null | head -n 30
