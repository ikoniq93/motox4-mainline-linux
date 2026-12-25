#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="/home/edward/moto-x4-build"
KDIR="$BUILD/linux"

python3 "$WS/scripts/patch-visual-console.py"

cd "$KDIR"
echo "[1/2] Compiling patched head.S + init/main.c -> Image.gz..."
make -j"$(nproc)" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- Image.gz

cp -f arch/arm64/boot/Image.gz "$WS/build/Image.gz"
cat "$WS/build/Image.gz" "$WS/build/sdm630-motorola-payton-boe.dtb" > "$WS/build/Image.gz-dtb"

echo "[2/2] Packing motox4-linux7.3-visdbg.img..."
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
    -o "$WS/build/motox4-linux7.3-visdbg.img"

BYTES=$(stat -c%s "$WS/build/motox4-linux7.3-visdbg.img")
echo "motox4-linux7.3-visdbg.img size: $BYTES bytes (limit: 31457280)"
ls -lh "$WS/build/motox4-linux7.3-visdbg.img"
