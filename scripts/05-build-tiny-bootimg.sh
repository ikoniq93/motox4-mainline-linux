#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="/home/edward/moto-x4-build"
KMOD_ROOT="$BUILD/kmod-root"
ALPINE_VER="3.21.3"
ALPINE_TAR="$BUILD/alpine-minirootfs-${ALPINE_VER}-aarch64.tar.gz"
ROOT_TINY="$BUILD/rootfs-tiny"

rm -rf "$ROOT_TINY"
mkdir -p "$ROOT_TINY"
tar -xzf "$ALPINE_TAR" -C "$ROOT_TINY"
cp /etc/resolv.conf "$ROOT_TINY/etc/resolv.conf"

chroot "$ROOT_TINY" /bin/sh -c "
set -e
apk add --no-cache \
    busybox-extras kmod eudev \
    dropbear iproute2-minimal evtest i2c-tools
echo 'root:motox4' | chpasswd
rm -rf /var/cache/apk/* /usr/share/man/* /usr/share/doc/*
"

# Copy SSH config, DHCP config, and /init from rootfs-base
cp -a "$BUILD/rootfs-base/root" "$ROOT_TINY/"
cp -a "$BUILD/rootfs-base/etc/udhcpd.conf" "$ROOT_TINY/etc/"
cp -a "$BUILD/rootfs-base/etc/hostname" "$ROOT_TINY/etc/"
cp -a "$BUILD/rootfs-base/init" "$ROOT_TINY/init"
chmod 0755 "$ROOT_TINY/init"

# Install essential kernel modules for Moto X4 (DRM/GPU/panel, touch, PMIC/charger/FG, SoC/QCOM, USB, IIO/NFC/sound)
KREL=$(ls "$KMOD_ROOT/lib/modules" | head -n 1)
SRC_MOD="$KMOD_ROOT/lib/modules/$KREL"
DST_MOD="$ROOT_TINY/lib/modules/$KREL"
mkdir -p "$DST_MOD"
cp -a "$SRC_MOD"/modules.order "$SRC_MOD"/modules.builtin* "$DST_MOD/"

for sub in \
    kernel/drivers/gpu \
    kernel/drivers/input \
    kernel/drivers/hid \
    kernel/drivers/power \
    kernel/drivers/spmi \
    kernel/drivers/mfd \
    kernel/drivers/regulator \
    kernel/drivers/soc/qcom \
    kernel/drivers/remoteproc \
    kernel/drivers/rpmsg \
    kernel/drivers/usb \
    kernel/drivers/phy \
    kernel/drivers/i2c \
    kernel/drivers/spi \
    kernel/drivers/pinctrl \
    kernel/drivers/clk \
    kernel/drivers/interconnect \
    kernel/drivers/iommu \
    kernel/drivers/dma \
    kernel/drivers/leds \
    kernel/drivers/iio \
    kernel/drivers/nfc \
    kernel/drivers/ thermal \
    kernel/drivers/extcon \
    kernel/drivers/nvmem \
    kernel/net/qrtr \
    kernel/net/nfc \
    kernel/crypto \
    kernel/lib
do
    if [ -d "$SRC_MOD/$sub" ]; then
        mkdir -p "$DST_MOD/$(dirname "$sub")"
        cp -a "$SRC_MOD/$sub" "$DST_MOD/$sub"
    fi
done

chroot "$ROOT_TINY" /sbin/depmod "$KREL"

# Include Adreno 508 zap firmware
mkdir -p "$ROOT_TINY/lib/firmware/qcom/sdm630/motorola/payton"
cp -f "$BUILD/firmware-zst/qcom/sdm630/motorola/payton/a508_zap.mbn.zst" \
    "$ROOT_TINY/lib/firmware/qcom/sdm630/motorola/payton/"

echo "Packing compact initramfs-tiny.cpio.gz..."
(cd "$ROOT_TINY" && find . -print0 | cpio --null -o -H newc | gzip -9 > "$WS/build/initramfs-tiny.cpio.gz")

mkbootimg \
    --kernel "$WS/build/Image.gz-dtb" \
    --ramdisk "$WS/build/initramfs-tiny.cpio.gz" \
    --cmdline "rw loglevel=7" \
    --base 0x00000000 \
    --kernel_offset 0x00008000 \
    --ramdisk_offset 0x01000000 \
    --tags_offset 0x00000100 \
    --pagesize 4096 \
    --header_version 0 \
    -o "$WS/build/motox4-linux7.3-tiny.img"

ls -lh "$WS/build/initramfs-tiny.cpio.gz" "$WS/build/motox4-linux7.3-tiny.img"
