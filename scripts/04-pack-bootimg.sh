#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
B="$WS/build"

KIMG="$B/Image.gz-dtb"
if [ ! -f "$KIMG" ]; then
    echo "ERROR: $KIMG not found!"
    exit 1
fi

KSIZE=$(stat -c%s "$KIMG")
# Default LineageOS ramdisk_offset is 0x01000000 (16 MiB); bump to 0x02000000 if Image.gz-dtb >= 15.5 MiB
if [ "$KSIZE" -ge 16252928 ]; then
    RD_OFFSET="0x02000000"
else
    RD_OFFSET="0x01000000"
fi
echo "Kernel Image.gz-dtb size: $KSIZE bytes -> using ramdisk_offset=$RD_OFFSET"

# Note: Motorola ABL rewrites console=, so keep cmdline clean and let /init drive tty1/kmsg
CMDLINE="rw loglevel=7"

echo "[1/2] Packing motox4-linux7.3-lean.img..."
mkbootimg \
    --kernel "$KIMG" \
    --ramdisk "$B/initramfs-lean.cpio.gz" \
    --cmdline "$CMDLINE" \
    --base 0x00000000 \
    --kernel_offset 0x00008000 \
    --ramdisk_offset "$RD_OFFSET" \
    --tags_offset 0x00000100 \
    --pagesize 4096 \
    --header_version 0 \
    -o "$B/motox4-linux7.3-lean.img"

echo "[2/2] Packing motox4-linux7.3-wifi.img..."
mkbootimg \
    --kernel "$KIMG" \
    --ramdisk "$B/initramfs-wifi.cpio.gz" \
    --cmdline "$CMDLINE" \
    --base 0x00000000 \
    --kernel_offset 0x00008000 \
    --ramdisk_offset "$RD_OFFSET" \
    --tags_offset 0x00000100 \
    --pagesize 4096 \
    --header_version 0 \
    -o "$B/motox4-linux7.3-wifi.img"

ls -lh "$B/motox4-linux7.3-lean.img" "$B/motox4-linux7.3-wifi.img"
