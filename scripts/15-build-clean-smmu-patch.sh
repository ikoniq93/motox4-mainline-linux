#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="/home/edward/moto-x4-build"
KDIR="$BUILD/linux"
KMOD_ROOT="$BUILD/kmod-root"
ROOT_NEW="$BUILD/rootfs-bulletproof"

cd "$KDIR"
git config --global --add safe.directory "$KDIR"

echo "[1/5] Cleaning temporary debug instrumentation from Linux 7.3.6 tree..."
rm -f "$KDIR/num_context_banks"
git checkout -- \
    arch/arm64/kernel/head.S \
    init/main.c \
    drivers/iommu/arm/arm-smmu/arm-smmu.c \
    drivers/iommu/arm/arm-smmu/arm-smmu-qcom.c \
    arch/arm64/boot/dts/qcom/sdm630-motorola-payton.dtsi

echo "[2/5] Applying clean upstream fix to drivers/iommu/arm/arm-smmu/arm-smmu-qcom.c..."
python3 - <<'PY'
from pathlib import Path

p = Path("/home/edward/moto-x4-build/linux/drivers/iommu/arm/arm-smmu/arm-smmu-qcom.c")
text = p.read_text()

old = """\t} else if (of_device_is_compatible(smmu->dev->of_node, "qcom,sdm630-smmu-v2")) {
\t\tif (smmu->num_context_banks == 21) /* SDM630 / SDM660 A2NOC SMMU */
\t\t\tsmmu->num_context_banks = 7;"""

new = """\t} else if (of_device_is_compatible(smmu->dev->of_node, "qcom,sdm630-smmu-v2")) {
\t\tif (smmu->num_context_banks == 21 ||
\t\t    smmu->num_context_banks == 11) /* SDM630 / SDM660 A2NOC SMMU */
\t\t\tsmmu->num_context_banks = 7;"""

assert old in text, "Target block not found in arm-smmu-qcom.c"
p.write_text(text.replace(old, new, 1))
print("Patched arm-smmu-qcom.c cleanly!")
PY

mkdir -p "$WS/patches"
git diff drivers/iommu/arm/arm-smmu/arm-smmu-qcom.c > "$WS/patches/0001-iommu-arm-smmu-qcom-fix-sdm630-a2noc-context-banks.patch"
echo "--- Generated diff ---"
cat "$WS/patches/0001-iommu-arm-smmu-qcom-fix-sdm630-a2noc-context-banks.patch"

echo "[3/5] Compiling clean Linux 7.3.6 Image.gz, DTB, and kernel modules..."
make -j"$(nproc)" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- \
    Image.gz qcom/sdm630-motorola-payton-boe.dtb modules

KREL=$(make -s ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- kernelrelease)
echo "Kernel release string: $KREL"

rm -rf "$KMOD_ROOT"
make -j"$(nproc)" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- \
    INSTALL_MOD_PATH="$KMOD_ROOT" INSTALL_MOD_STRIP=1 modules_install

cp -f arch/arm64/boot/Image.gz "$WS/build/Image.gz"
cp -f arch/arm64/boot/dts/qcom/sdm630-motorola-payton-boe.dtb "$WS/build/sdm630-motorola-payton-boe.dtb"
cat "$WS/build/Image.gz" "$WS/build/sdm630-motorola-payton-boe.dtb" > "$WS/build/Image.gz-dtb"

echo "[4/5] Syncing /lib/modules/$KREL and fixing reboot-to-android for eMMC..."
sudo rm -rf "$ROOT_NEW/lib/modules"
sudo mkdir -p "$ROOT_NEW/lib/modules"
sudo cp -a "$KMOD_ROOT/lib/modules/$KREL" "$ROOT_NEW/lib/modules/"
sudo rm -f "$ROOT_NEW/lib/modules/$KREL/build" "$ROOT_NEW/lib/modules/$KREL/source"

MDIR="$ROOT_NEW/lib/modules/$KREL/kernel"
sudo rm -rf "$MDIR/fs" "$MDIR/net/netfilter" "$MDIR/net/ipv4/netfilter" "$MDIR/net/ipv6/netfilter" "$MDIR/net/sunrpc" "$MDIR/sound"
sudo rm -rf "$MDIR/drivers/media/usb" "$MDIR/drivers/media/dvb-frontends" "$MDIR/drivers/media/tuners" "$MDIR/drivers/media/i2c" "$MDIR/drivers/media/rc" "$MDIR/drivers/net/ethernet" "$MDIR/drivers/net/usb" "$MDIR/drivers/hid" "$MDIR/drivers/infiniband" "$MDIR/drivers/ata" "$MDIR/drivers/scsi"
sudo find "$MDIR/drivers/gpu/drm/panel" -type f ! -name "*boe*4300*" -delete 2>/dev/null || true

sudo chroot "$ROOT_NEW" /sbin/depmod "$KREL"
echo "Synced /lib/modules/$KREL size: $(sudo du -sh "$ROOT_NEW/lib/modules" | cut -f1)"

sudo tee "$ROOT_NEW/usr/bin/reboot-to-android" >/dev/null <<'EOF'
#!/bin/sh
set -e
echo "Switching active A/B boot slot back to Slot B (LineageOS 22)..."
qbootctl -i -s b
sync
reboot
EOF
sudo chmod 0755 "$ROOT_NEW/usr/bin/reboot-to-android"

echo "[5/5] Packing motox4-linux7.3-smmufixed.img (<= 30 MiB ABL limit)..."
sudo sh -c "cd '$ROOT_NEW' && find . -print0 | cpio --null -o -H newc | gzip -9 > '$WS/build/initramfs-bulletproof.cpio.gz'"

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
echo "motox4-linux7.3-smmufixed.img size: $BYTES bytes (ABL 30 MiB limit: 31457280)"
if [ "$BYTES" -gt 31457280 ]; then
    echo "ERROR: Image exceeds 30 MiB ABL buffer!"
    exit 1
fi
ls -lh "$WS/build/motox4-linux7.3-smmufixed.img"
