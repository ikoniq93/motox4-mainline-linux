#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WS="$(cd "$SCRIPT_DIR/.." && pwd)"
BUILD="/home/edward/moto-x4-build"
LINUX_DIR="$BUILD/linux"
ROOT_NEW="$BUILD/rootfs-bulletproof"
MAX_BOOT_BYTES=30720000

if [ ! -f "$WS/build/Image.gz-dtb" ]; then
    echo "ERROR: $WS/build/Image.gz-dtb does not exist!" >&2
    exit 1
fi

KREL="$(cat "$LINUX_DIR/include/config/kernel.release")"
if [ ! -d "$ROOT_NEW/lib/modules/$KREL" ]; then
    echo "ERROR: Initramfs module directory $ROOT_NEW/lib/modules/$KREL missing for kernel $KREL!" >&2
    exit 1
fi

mkdir -p "$ROOT_NEW/newroot"
install -m 0755 "$WS/scripts/initramfs-init.sh" "$ROOT_NEW/init"

# Record deterministic SHA-256 manifest of all packaged initramfs modules so /init
# syncs modules to microSD if and only if any .ko* or builtin metadata changed.
(
    cd "$ROOT_NEW/lib/modules/$KREL"
    find . -maxdepth 6 -type f ! -name '.boot-modules.sha256' | LC_ALL=C sort | xargs sha256sum > .boot-modules.sha256
)

(
    cd "$ROOT_NEW"
    find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc -R 0:0 | zstd -19 -T0 -f -o "$WS/build/initramfs-bulletproof.cpio.zst"
)

OUT_IMG="$WS/build/motox4-linux7.3-persistent-boot.img"
mkbootimg \
    --kernel "$WS/build/Image.gz-dtb" \
    --ramdisk "$WS/build/initramfs-bulletproof.cpio.zst" \
    --cmdline "rw loglevel=7" \
    --base 0x00000000 \
    --kernel_offset 0x00008000 \
    --ramdisk_offset 0x01000000 \
    --tags_offset 0x00000100 \
    --pagesize 4096 \
    --os_version 15.0.0 \
    --os_patch_level 2025-02 \
    --header_version 0 \
    -o "$OUT_IMG"

BYTES=$(stat -c%s "$OUT_IMG")
echo "motox4-linux7.3-persistent-boot.img size: $BYTES bytes (payton 30000 KiB ABL safety cap: $MAX_BOOT_BYTES; physical boot_a is 64 MiB)"
if [ "$BYTES" -gt "$MAX_BOOT_BYTES" ]; then
    echo "ERROR: Exceeds $MAX_BOOT_BYTES bytes (30000 KiB ABL load-buffer safety cap)!" >&2
    exit 1
fi
ls -lh "$OUT_IMG"
SHA=$(sha256sum "$OUT_IMG" | awk '{print $1}')
echo "$SHA  motox4-linux7.3-persistent-boot.img" | tee "$OUT_IMG.sha256"
