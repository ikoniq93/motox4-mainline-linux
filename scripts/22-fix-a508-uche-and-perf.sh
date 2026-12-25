#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
KDIR="/home/edward/moto-x4-build/linux"

cd "$KDIR"
git checkout -- drivers/gpu/drm/msm/adreno/a5xx_gpu.c

python3 - <<'PY'
from pathlib import Path

p = Path("/home/edward/moto-x4-build/linux/drivers/gpu/drm/msm/adreno/a5xx_gpu.c")
text = p.read_text()

old = """\tif (adreno_is_a509(adreno_gpu) || adreno_is_a512(adreno_gpu) ||
\t    adreno_is_a540(adreno_gpu))
\t\tgpu_write(gpu, REG_A5XX_UCHE_DBG_ECO_CNTL_2, hbb);"""

new = """\tif (adreno_is_a508(adreno_gpu) || adreno_is_a509(adreno_gpu) ||
\t    adreno_is_a512(adreno_gpu) || adreno_is_a540(adreno_gpu))
\t\tgpu_write(gpu, REG_A5XX_UCHE_DBG_ECO_CNTL_2, hbb);"""

assert old in text, "Target UCHE_DBG_ECO_CNTL_2 block not found"
p.write_text(text.replace(old, new, 1))
print("Patched a5xx_gpu.c with adreno_is_a508 UCHE HBB fix!")
PY

git diff drivers/gpu/drm/msm/adreno/a5xx_gpu.c > "$WS/patches/0002-drm-msm-a5xx-set-UCHE-highest-bank-bit-on-Adreno-508.patch"
cat "$WS/patches/0002-drm-msm-a5xx-set-UCHE-highest-bank-bit-on-Adreno-508.patch"

make -j"$(nproc)" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- modules
cp -f drivers/gpu/drm/msm/msm.ko /tmp/msm.ko
aarch64-linux-gnu-strip --strip-debug /tmp/msm.ko
zstd -19 -f /tmp/msm.ko -o "$WS/build/msm.ko.zst"
ls -lh "$WS/build/msm.ko.zst"
