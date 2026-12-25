#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="/home/edward/moto-x4-build"
KMOD_ROOT="$BUILD/kmod-root"
ROOT_RAM="$BUILD/rootfs-ramboot"

rm -rf "$ROOT_RAM"
cp -a "$BUILD/rootfs-tiny" "$ROOT_RAM"

KREL=$(ls "$KMOD_ROOT/lib/modules" | head -n 1)
SRC_MOD="$KMOD_ROOT/lib/modules/$KREL"
DST_MOD="$ROOT_RAM/lib/modules/$KREL"
rm -rf "$DST_MOD"
mkdir -p "$DST_MOD"
cp -a "$SRC_MOD"/modules.order "$SRC_MOD"/modules.builtin* "$DST_MOD/"

# Resolve exact module files + all transitive dependencies for Moto X4 hardware
MOD_NAMES=(
    msm panel-boe-td4300
    rmi_core rmi_i2c
    qcom_smb2 pmi8998_fg qcom_spmi_rradc qcom_battmgr
    qcom_q6v5_mss qcom_q6v5_pas qcom_pil_info qcom_sysmon qcom_common qcom_glink_smem
    qrtr qrtr-smd
    dwc3-qcom phy-qcom-qusb2
    i2c-qup spi-qup
    leds-qcom-lpg
    sx9310 nxp-nci_i2c snd-soc-cs35l35
)

for mod in "${MOD_NAMES[@]}"; do
    chroot "$BUILD/rootfs-base" /sbin/modprobe -S "$KREL" --show-depends "$mod" 2>/dev/null | awk '/^insmod / {print $2}' || true
done | sort -u | while read -r modpath; do
    rel="${modpath#/lib/modules/$KREL/}"
    if [ -f "$SRC_MOD/$rel" ]; then
        mkdir -p "$DST_MOD/$(dirname "$rel")"
        cp -a "$SRC_MOD/$rel" "$DST_MOD/$rel"
    fi
done

echo "Trimmed modules size: $(du -sh "$DST_MOD" | cut -f1)"
chroot "$ROOT_RAM" /sbin/depmod "$KREL"

(cd "$ROOT_RAM" && find . -print0 | cpio --null -o -H newc | gzip -9 > "$WS/build/initramfs-ramboot.cpio.gz")

mkbootimg \
    --kernel "$WS/build/Image.gz-dtb" \
    --ramdisk "$WS/build/initramfs-ramboot.cpio.gz" \
    --cmdline "rw loglevel=7" \
    --base 0x00000000 \
    --kernel_offset 0x00008000 \
    --ramdisk_offset 0x01000000 \
    --tags_offset 0x00000100 \
    --pagesize 4096 \
    --header_version 0 \
    -o "$WS/build/motox4-linux7.3-ramboot.img"

ls -lh "$WS/build/initramfs-ramboot.cpio.gz" "$WS/build/motox4-linux7.3-ramboot.img"
