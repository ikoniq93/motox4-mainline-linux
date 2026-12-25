#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="/home/edward/moto-x4-build"
BLD_CHROOT="$BUILD/rootfs-qcom-builder"
ROOT_SLOTA="$BUILD/rootfs-slot-a"

cleanup_mounts() {
    umount -lf "$BLD_CHROOT/dev" 2>/dev/null || true
    umount -lf "$BLD_CHROOT/proc" 2>/dev/null || true
}
trap cleanup_mounts EXIT

echo "[1/3] Ensuring qrtr, tqftpserv, pd-mapper, and qbootctl sources..."
mkdir -p "$BLD_CHROOT/tmp/src"
[ -d "$BLD_CHROOT/tmp/src/qrtr" ] || git clone --depth=1 https://github.com/linux-msm/qrtr.git "$BLD_CHROOT/tmp/src/qrtr"
[ -d "$BLD_CHROOT/tmp/src/tqftpserv" ] || git clone --depth=1 https://github.com/linux-msm/tqftpserv.git "$BLD_CHROOT/tmp/src/tqftpserv"
[ -d "$BLD_CHROOT/tmp/src/pd-mapper" ] || git clone --depth=1 https://github.com/linux-msm/pd-mapper.git "$BLD_CHROOT/tmp/src/pd-mapper"
[ -d "$BLD_CHROOT/tmp/src/qbootctl" ] || git clone --depth=1 https://github.com/linux-msm/qbootctl.git "$BLD_CHROOT/tmp/src/qbootctl"

mount -t proc proc "$BLD_CHROOT/proc"
mount --bind /dev "$BLD_CHROOT/dev"

chroot "$BLD_CHROOT" /bin/sh -c "
set -e
apk add --no-cache linux-headers build-base meson ninja pkgconf zstd-dev xz-dev >/dev/null
[ -x /usr/bin/tqftpserv ] || (cd /tmp/src/qrtr && meson setup build --prefix=/usr && ninja -C build install && cd /tmp/src/tqftpserv && meson setup build --prefix=/usr && ninja -C build install)
cd /tmp/src/pd-mapper && make prefix=/usr && make prefix=/usr install
[ -x /usr/bin/qbootctl ] || (cd /tmp/src/qbootctl && meson setup build --prefix=/usr && ninja -C build install)
"

cleanup_mounts

echo "[2/3] Copying ARM64 libqrtr, pd-mapper, tqftpserv, and qbootctl into rootfs-slot-a..."
cp -a "$BLD_CHROOT/usr/lib/libqrtr.so"* "$ROOT_SLOTA/usr/lib/"
for bin in pd-mapper tqftpserv qrtr-lookup qbootctl; do
    if [ -f "$BLD_CHROOT/usr/bin/$bin" ]; then
        cp -a "$BLD_CHROOT/usr/bin/$bin" "$ROOT_SLOTA/usr/bin/"
    elif [ -f "$BLD_CHROOT/usr/local/bin/$bin" ]; then
        cp -a "$BLD_CHROOT/usr/local/bin/$bin" "$ROOT_SLOTA/usr/bin/"
    fi
done

cat > "$ROOT_SLOTA/usr/bin/reboot-to-android" <<'EOF'
#!/bin/sh
set -e
echo "Switching active A/B boot slot back to Slot B (LineageOS 22)..."
qbootctl -s b
sync
reboot
EOF
chmod 0755 "$ROOT_SLOTA/usr/bin/reboot-to-android"

ls -lh "$ROOT_SLOTA/usr/bin/pd-mapper" "$ROOT_SLOTA/usr/bin/tqftpserv" "$ROOT_SLOTA/usr/bin/qbootctl" "$ROOT_SLOTA/usr/bin/reboot-to-android"

echo "[3/3] Repacking motox4-linux7.3-slot-a.img..."
(cd "$ROOT_SLOTA" && find . -print0 | cpio --null -o -H newc | gzip -9 > "$WS/build/initramfs-slot-a.cpio.gz")
mkbootimg \
    --kernel "$WS/build/Image.gz-dtb" \
    --ramdisk "$WS/build/initramfs-slot-a.cpio.gz" \
    --cmdline "rw loglevel=7" \
    --base 0x00000000 \
    --kernel_offset 0x00008000 \
    --ramdisk_offset 0x01000000 \
    --tags_offset 0x00000100 \
    --pagesize 4096 \
    --header_version 0 \
    -o "$WS/build/motox4-linux7.3-slot-a.img"

IMG_BYTES=$(stat -c%s "$WS/build/motox4-linux7.3-slot-a.img")
echo "Final motox4-linux7.3-slot-a.img: $IMG_BYTES bytes (limit: 67108864)"
ls -lh "$WS/build/motox4-linux7.3-slot-a.img"
