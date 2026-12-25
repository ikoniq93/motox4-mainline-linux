#!/usr/bin/env python3
import subprocess
from pathlib import Path

linux_dir = Path("/home/edward/moto-x4-build/linux")
win_root = Path("/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4")

# Reset a5xx_gpu.c and a5xx_catalog.c to clean motox4-cpufreq HEAD (which already includes Patch 0002!)
subprocess.run(
    ["git", "checkout", "--", "drivers/gpu/drm/msm/adreno/a5xx_gpu.c", "drivers/gpu/drm/msm/adreno/a5xx_catalog.c"],
    cwd=linux_dir,
    check=True,
)

# Verify Patch 0002 (UCHE_DBG_ECO_CNTL_2 for adreno_is_a508) is present in a5xx_gpu.c
gpu_p = linux_dir / "drivers/gpu/drm/msm/adreno/a5xx_gpu.c"
gt = gpu_p.read_text()
assert "if (adreno_is_a508(adreno_gpu) || adreno_is_a509(adreno_gpu)" in gt, "Patch 0002 missing!"

# Keep only inactive_period = 250 in a5xx_catalog.c (no bogus 0x12 UCHE_CACHE_INVALIDATE write or A530 WFI quirks)
cat_p = linux_dir / "drivers/gpu/drm/msm/adreno/a5xx_catalog.c"
ct = cat_p.read_text()
old_cat = "\t\t.gmem = (SZ_128K + SZ_8K),\n\t\t.inactive_period = 80,"
new_cat = "\t\t.gmem = (SZ_128K + SZ_8K),\n\t\t.inactive_period = 250,"
assert old_cat in ct
cat_p.write_text(ct.replace(old_cat, new_cat, 1))

# Update patches/0003 cleanly
diff = subprocess.run(
    ["git", "diff", "drivers/gpu/drm/msm/adreno/a5xx_gpu.c", "drivers/gpu/drm/msm/adreno/a5xx_catalog.c"],
    cwd=linux_dir,
    capture_output=True,
    text=True,
    check=True,
).stdout
(win_root / "patches/0003-drm-msm-a5xx-a508-inactive-period.patch").write_text(diff)

print("Building clean msm.ko incrementally...")
subprocess.run(
    ["make", "-j12", "ARCH=arm64", "CROSS_COMPILE=aarch64-linux-gnu-", "modules"],
    cwd=linux_dir,
    check=True,
)

src = linux_dir / "drivers/gpu/drm/msm/msm.ko"
stripped = Path("/home/edward/moto-x4-build/msm-stripped.ko")
out_zst = win_root / "build/msm.ko.zst"
subprocess.run(["aarch64-linux-gnu-strip", "--strip-debug", "-o", str(stripped), str(src)], check=True)
subprocess.run(["zstd", "-19", "-f", "-o", str(out_zst), str(stripped)], check=True)
print(f"Built clean {out_zst}: {out_zst.stat().st_size} bytes")

# Sync into initramfs staging as well so future boot.img builds stay in sync
krel = (linux_dir / "include/config/kernel.release").read_text().strip()
initrd_msm = Path(f"/home/edward/moto-x4-build/rootfs-bulletproof/lib/modules/{krel}/kernel/drivers/gpu/drm/msm/msm.ko.zst")
if initrd_msm.exists():
    initrd_msm.write_bytes(out_zst.read_bytes())
    print("Synced msm.ko.zst into initramfs staging!")
