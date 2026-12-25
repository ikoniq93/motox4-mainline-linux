#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
KDIR="/home/edward/moto-x4-build/linux"

python3 "$WS/scripts/patch-smmu-trace.py"

cd "$KDIR"
make -j"$(nproc)" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- Image.gz qcom/sdm630-motorola-payton-boe.dtb

cp -f arch/arm64/boot/Image.gz "$WS/build/Image.gz"
cp -f arch/arm64/boot/dts/qcom/sdm630-motorola-payton-boe.dtb "$WS/build/sdm630-motorola-payton-boe.dtb"
cat "$WS/build/Image.gz" "$WS/build/sdm630-motorola-payton-boe.dtb" > "$WS/build/Image.gz-dtb"

mkbootimg \
    --kernel "$WS/build/Image.gz-dtb" \
    --ramdisk "$WS/build/initramfs-bulletproof.cpio.gz" \
    --cmdline "rw loglevel=4" \
    --base 0x00000000 \
    --kernel_offset 0x00008000 \
    --ramdisk_offset 0x01000000 \
    --tags_offset 0x00000100 \
    --pagesize 4096 \
    --os_version 15.0.0 \
    --os_patch_level 2025-02 \
    --header_version 0 \
    -o "$WS/build/motox4-linux7.3-smmutrace.img"

ls -lh "$WS/build/motox4-linux7.3-smmutrace.img"
stat -c%s "$WS/build/motox4-linux7.3-smmutrace.img"
