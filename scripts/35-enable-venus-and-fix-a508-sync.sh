#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="/home/edward/moto-x4-build"
LINUX="$BUILD/linux"
MODSTAGE="$BUILD/modstage-cpufreq"
ROOT_INITRD="$BUILD/rootfs-bulletproof"

cd "$LINUX"

# 1. Patch a5xx_gpu.c & a5xx_catalog.c for A508 WFI/token-end syncs, UCHE invalidate on init/resume, and inactive_period=250
python3 - <<'PY'
from pathlib import Path

gpu_p = Path("drivers/gpu/drm/msm/adreno/a5xx_gpu.c")
gt = gpu_p.read_text()

old_me = """\t/* Specify workarounds for various microcode issues */
\tif (adreno_is_a505(adreno_gpu) || adreno_is_a506(adreno_gpu) ||
\t    adreno_is_a530(adreno_gpu)) {"""

new_me = """\t/* Specify workarounds for various microcode issues */
\tif (adreno_is_a505(adreno_gpu) || adreno_is_a506(adreno_gpu) ||
\t    adreno_is_a508(adreno_gpu) || adreno_is_a530(adreno_gpu)) {"""

if new_me not in gt:
    assert old_me in gt, "old_me not found in a5xx_gpu.c"
    gt = gt.replace(old_me, new_me, 1)

old_flush = """\tOUT_RING(ring, 0x00000000);
\tOUT_RING(ring, 0x00000000);

\ta5xx_flush(gpu, ring, true);"""

new_flush = """\tOUT_RING(ring, 0x00000000);
\tOUT_RING(ring, 0x00000000);

\t/*
\t * On SDM630/660 and MSM8998, GX stays powered across GPU runtime suspend
\t * while the SMMU has active mappings, so RBBM_SW_RESET_CMD does not clear
\t * UCHE SRAM tags. Invalidate the entire UCHE before executing userspace IBs.
\t */
\tOUT_PKT4(ring, REG_A5XX_UCHE_CACHE_INVALIDATE_MIN, 5);
\tOUT_RING(ring, 0x00000000);
\tOUT_RING(ring, 0x00000000);
\tOUT_RING(ring, 0x00000000);
\tOUT_RING(ring, 0x00000000);
\tOUT_RING(ring, 0x00000012);
\tOUT_PKT7(ring, CP_WAIT_FOR_IDLE, 0);

\ta5xx_flush(gpu, ring, true);"""

if "REG_A5XX_UCHE_CACHE_INVALIDATE_MIN" not in gt:
    assert old_flush in gt, "old_flush not found in a5xx_gpu.c"
    gt = gt.replace(old_flush, new_flush, 1)

gpu_p.write_text(gt)

cat_p = Path("drivers/gpu/drm/msm/adreno/a5xx_catalog.c")
ct = cat_p.read_text()

old_cat = """\t\t.revn = 508,
\t\t.fw = {
\t\t\t[ADRENO_FW_PM4] = "a530_pm4.fw",
\t\t\t[ADRENO_FW_PFP] = "a530_pfp.fw",
\t\t},
\t\t.gmem = (SZ_128K + SZ_8K),
\t\t.inactive_period = 80,
\t\t.cpu_latency_us = 424,
\t\t.quirks = ADRENO_QUIRK_LMLOADKILL_DISABLE,"""

new_cat = """\t\t.revn = 508,
\t\t.fw = {
\t\t\t[ADRENO_FW_PM4] = "a530_pm4.fw",
\t\t\t[ADRENO_FW_PFP] = "a530_pfp.fw",
\t\t},
\t\t.gmem = (SZ_128K + SZ_8K),
\t\t.inactive_period = 250,
\t\t.cpu_latency_us = 424,
\t\t.quirks = ADRENO_QUIRK_TWO_PASS_USE_WFI |
\t\t\t  ADRENO_QUIRK_LMLOADKILL_DISABLE,"""

if new_cat not in ct:
    assert old_cat in ct, "old_cat not found in a5xx_catalog.c"
    ct = ct.replace(old_cat, new_cat, 1)
    cat_p.write_text(ct)

dts_p = Path("arch/arm64/boot/dts/qcom/sdm630-motorola-payton.dtsi")
dt = dts_p.read_text()

venus_node = """
&venus {
\tfirmware-name = "qcom/sdm630/motorola/payton/venus.mbn";
\tstatus = "okay";
};
"""

if "&venus {" not in dt:
    dt = dt.rstrip() + "\n" + venus_node
    dts_p.write_text(dt)

print("Patched a5xx_gpu.c, a5xx_catalog.c, and sdm630-motorola-payton.dtsi cleanly!")
PY

# Save upstream-ready patches
git diff drivers/gpu/drm/msm/adreno/a5xx_gpu.c drivers/gpu/drm/msm/adreno/a5xx_catalog.c \
    > "$WS/patches/0003-drm-msm-a5xx-fix-a508-sync-wfi-and-uche-invalidate.patch"
git diff arch/arm64/boot/dts/qcom/sdm630-motorola-payton.dtsi \
    > "$WS/patches/0004-arm64-dts-qcom-payton-enable-venus.patch"

# 2. Fast incremental rebuild of sdm630-motorola-payton-boe.dtb and modules!
make -j12 ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- \
    qcom/sdm630-motorola-payton-boe.dtb \
    modules

# 3. Strip & zstd-compress updated msm.ko.zst matching modules_install format
KREL=$(cat "$LINUX/include/config/kernel.release")
cp -f drivers/gpu/drm/msm/msm.ko "$BUILD/msm-stripped.ko"
aarch64-linux-gnu-strip --strip-debug "$BUILD/msm-stripped.ko"
zstd -19 -f "$BUILD/msm-stripped.ko" -o "$WS/build/msm.ko.zst"
ls -lh "$WS/build/msm.ko.zst"

# Update initramfs msm.ko.zst if present
if [ -f "$ROOT_INITRD/lib/modules/$KREL/kernel/drivers/gpu/drm/msm/msm.ko.zst" ]; then
    cp -f "$WS/build/msm.ko.zst" "$ROOT_INITRD/lib/modules/$KREL/kernel/drivers/gpu/drm/msm/msm.ko.zst"
fi

# 4. Concatenate existing Image.gz + updated DTB and repack zstd boot.img
cat "$LINUX/arch/arm64/boot/Image.gz" \
    "$LINUX/arch/arm64/boot/dts/qcom/sdm630-motorola-payton-boe.dtb" \
    > "$WS/build/Image.gz-dtb"

bash "$WS/scripts/21-build-switchroot-bootimg.sh"
