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

rm -rf "$BLD_CHROOT/tmp/src/rmtfs"
mkdir -p "$BLD_CHROOT/tmp/src/rmtfs"
tar -xzf "$WS/build/rmtfs.tar.gz" --strip-components=1 -C "$BLD_CHROOT/tmp/src/rmtfs"

grep -n -C 15 "modem_fs" "$BLD_CHROOT/tmp/src/rmtfs/"*.c || true

mount -t proc proc "$BLD_CHROOT/proc"
mount --bind /dev "$BLD_CHROOT/dev"

chroot "$BLD_CHROOT" /bin/sh -c "
set -e
apk add --no-cache eudev-dev >/dev/null
cd /tmp/src/rmtfs
make clean >/dev/null 2>&1 || true
make prefix=/usr
make prefix=/usr install
ldd /usr/bin/rmtfs
/usr/bin/rmtfs -h 2>&1 || true
"

cleanup_mounts

cp -f "$BLD_CHROOT/usr/bin/rmtfs" "$ROOT_NEW/usr/bin/rmtfs"
cp -f "$BLD_CHROOT/usr/bin/rmtfs" "$WS/build/rmtfs"

cat > "$ROOT_NEW/etc/udhcpd.conf" <<'EOF'
start           172.16.42.2
end             172.16.42.20
interface       usb0
max_leases      19
option  subnet  255.255.255.0
option  lease   86400
EOF

ls -lh "$WS/build/rmtfs"
