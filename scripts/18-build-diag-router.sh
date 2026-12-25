#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="/home/edward/moto-x4-build"
BLD_CHROOT="$BUILD/rootfs-qcom-builder"
ROOT_NEW="$BUILD/rootfs-bulletproof"

cleanup_mounts() {
    umount -lf "$BLD_CHROOT/dev" 2>/dev/null || true
    umount -lf "$BLD_CHROOT/proc" 2>/dev/null || true
}
trap cleanup_mounts EXIT

rm -rf "$BLD_CHROOT/tmp/src/diag"
mkdir -p "$BLD_CHROOT/tmp/src/diag"
tar -xzf "$WS/build/diag.tar.gz" --strip-components=1 -C "$BLD_CHROOT/tmp/src/diag"

mount -t proc proc "$BLD_CHROOT/proc"
mount --bind /dev "$BLD_CHROOT/dev"

chroot "$BLD_CHROOT" /bin/sh -c "
set -e
cd /tmp/src/diag
make clean >/dev/null 2>&1 || true
make prefix=/usr
make prefix=/usr install
strip /usr/bin/diag-router
ldd /usr/bin/diag-router
"

cleanup_mounts

rm -f "$ROOT_NEW/usr/bin/qcom-diag-sink"
cp -f "$BLD_CHROOT/usr/bin/diag-router" "$ROOT_NEW/usr/bin/diag-router"
cp -f "$BLD_CHROOT/usr/bin/diag-router" "$WS/build/diag-router"
sed -i 's/qcom-diag-sink/diag-router/g' "$ROOT_NEW/init"

(cd "$ROOT_NEW" && find . -print0 | cpio --null -o -H newc | gzip -9 > "$WS/build/initramfs-bulletproof.cpio.gz")

mkbootimg \
    --kernel "$WS/build/Image.gz-dtb" \
    --ramdisk "$WS/build/initramfs-bulletproof.cpio.gz" \
    --cmdline "rw loglevel=7" \
    --base 0x00000000 \
    --kernel_offset 0x00008000 \
    --ramdisk_offset 0x01000000 \
    --tags_offset 0x00000100 \
    --pagesize 4096 \
    --os_version 15.0.0 \
    --os_patch_level 2025-02 \
    --header_version 0 \
    -o "$WS/build/motox4-linux7.3-smmufixed.img"

BYTES=$(stat -c%s "$WS/build/motox4-linux7.3-smmufixed.img")
echo "Final motox4-linux7.3-smmufixed.img: $BYTES bytes (ABL 30 MiB limit: 31457280)"
if [ "$BYTES" -gt 31457280 ]; then
    echo "ERROR: Exceeds 30 MiB!"
    exit 1
fi
ls -lh "$WS/build/diag-router" "$WS/build/motox4-linux7.3-smmufixed.img"
