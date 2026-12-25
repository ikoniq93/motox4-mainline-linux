#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="$HOME/moto-x4-build"
KDIR="$BUILD/linux"
KMOD_ROOT="$BUILD/kmod-root"

mkdir -p "$WS/build"
cd "$KDIR"

echo "[1/4] Generating sdm660_defconfig + Moto X4 bring-up options..."
make ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- sdm660_defconfig

# Ensure initramfs, framebuffer console, USB network gadget, pstore, and extra payton peripheral drivers are enabled
./scripts/config \
    --enable BLK_DEV_INITRD \
    --enable RD_GZIP \
    --enable RD_ZSTD \
    --enable VT \
    --enable VT_CONSOLE \
    --enable FRAMEBUFFER_CONSOLE \
    --enable DRM_SIMPLEDRM \
    --enable USB_GADGET \
    --enable USB_CONFIGFS \
    --enable USB_CONFIGFS_RNDIS \
    --enable USB_CONFIGFS_NCM \
    --enable USB_CONFIGFS_ACM \
    --enable PSTORE \
    --enable PSTORE_RAM \
    --enable PSTORE_CONSOLE \
    --enable IKCONFIG \
    --enable IKCONFIG_PROC \
    --module SX9310 \
    --module NFC_NXP_NCI \
    --module NFC_NXP_NCI_I2C \
    --module SND_SOC_CS35L35 \
    --module VIDEO_QCOM_VENUS

make ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- olddefconfig

echo "[2/4] Compiling Linux $(make -s kernelversion) (Image.gz, payton DTB, modules) on $(nproc) threads..."
make -j"$(nproc)" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- \
    Image.gz qcom/sdm630-motorola-payton-boe.dtb modules

echo "[3/4] Installing stripped kernel modules..."
rm -rf "$KMOD_ROOT"
make -j"$(nproc)" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- \
    INSTALL_MOD_PATH="$KMOD_ROOT" INSTALL_MOD_STRIP=1 modules_install

KREL=$(ls "$KMOD_ROOT/lib/modules" | head -n 1)
echo "Installed kernel release: $KREL (modules size: $(du -sh "$KMOD_ROOT" | cut -f1))"

echo "[4/4] Exporting Image.gz and sdm630-motorola-payton-boe.dtb to workspace build/..."
cp -f arch/arm64/boot/Image.gz "$WS/build/Image.gz"
cp -f arch/arm64/boot/dts/qcom/sdm630-motorola-payton-boe.dtb "$WS/build/sdm630-motorola-payton-boe.dtb"
cat arch/arm64/boot/Image.gz arch/arm64/boot/dts/qcom/sdm630-motorola-payton-boe.dtb > "$WS/build/Image.gz-dtb"
ls -lh "$WS/build/"
