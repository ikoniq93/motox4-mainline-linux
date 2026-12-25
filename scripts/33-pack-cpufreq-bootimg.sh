#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="/home/edward/moto-x4-build"
LINUX="$BUILD/linux"
MODSTAGE="$BUILD/modstage-cpufreq"
ROOT_INITRD="$BUILD/rootfs-bulletproof"
KREL=$(cat "$LINUX/include/config/kernel.release")

echo "Kernel release: $KREL"
ls -lh "$LINUX/arch/arm64/boot/Image.gz" \
       "$LINUX/arch/arm64/boot/dts/qcom/sdm630-motorola-payton-boe.dtb" \
       "$BUILD/modules-cpufreq.tar.gz"

OLD_MOD_DIR=$(ls -d "$ROOT_INITRD/lib/modules/"* | head -n1)
NEW_MOD_DIR="$ROOT_INITRD/lib/modules/$KREL"
REL_FILES=$(cd "$OLD_MOD_DIR" && find kernel -type f)
rm -rf "$ROOT_INITRD/lib/modules/"*
mkdir -p "$NEW_MOD_DIR"
for f in $REL_FILES; do
    if [ -f "$MODSTAGE/lib/modules/$KREL/$f" ]; then
        mkdir -p "$NEW_MOD_DIR/$(dirname "$f")"
        cp -a "$MODSTAGE/lib/modules/$KREL/$f" "$NEW_MOD_DIR/$f"
    fi
done
cp -a "$MODSTAGE/lib/modules/$KREL"/modules.* "$NEW_MOD_DIR/"

cat "$LINUX/arch/arm64/boot/Image.gz" \
    "$LINUX/arch/arm64/boot/dts/qcom/sdm630-motorola-payton-boe.dtb" \
    > "$WS/build/Image.gz-dtb"

bash "$WS/scripts/21-build-switchroot-bootimg.sh"
cp -f "$BUILD/modules-cpufreq.tar.gz" "$WS/build/modules-cpufreq.tar.gz"
sha256sum "$WS/build/motox4-linux7.3-persistent-boot.img" "$WS/build/modules-cpufreq.tar.gz"
