#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BLD="/home/edward/moto-x4-build/rootfs-qcom-builder"

cleanup() {
    umount -lf "$BLD/dev" 2>/dev/null || true
    umount -lf "$BLD/proc" 2>/dev/null || true
}
trap cleanup EXIT

mount -t proc proc "$BLD/proc"
mount --bind /dev "$BLD/dev"
cp -f /etc/resolv.conf "$BLD/etc/resolv.conf"

chroot "$BLD" /bin/sh -c "
set -e
apk add --no-cache e2fsprogs
ldd /sbin/mke2fs || ldd /usr/sbin/mke2fs
"
cleanup

mkdir -p "$WS/build/e2fs-stage/sbin" "$WS/build/e2fs-stage/lib" "$WS/build/e2fs-stage/usr/lib"
for p in "$BLD/sbin/mke2fs" "$BLD/sbin/mkfs.ext4" "$BLD/usr/sbin/mke2fs" "$BLD/usr/sbin/mkfs.ext4"; do
    [ -e "$p" ] && cp -L "$p" "$WS/build/e2fs-stage/sbin/" || true
done
for lib in libext2fs libcom_err libe2p libblkid libuuid; do
    cp -a "$BLD/lib/${lib}.so"* "$WS/build/e2fs-stage/lib/" 2>/dev/null || true
    cp -a "$BLD/usr/lib/${lib}.so"* "$WS/build/e2fs-stage/usr/lib/" 2>/dev/null || true
done
tar -czf "$WS/build/e2fs-stage.tar.gz" -C "$WS/build/e2fs-stage" .
ls -lh "$WS/build/e2fs-stage.tar.gz"
