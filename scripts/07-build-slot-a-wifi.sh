#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="/home/edward/moto-x4-build"
KMOD_ROOT="$BUILD/kmod-root"
ROOT_SLOTA="$BUILD/rootfs-slot-a"

rm -rf "$ROOT_SLOTA"
cp -a "$BUILD/rootfs-tiny" "$ROOT_SLOTA"
cp /etc/resolv.conf "$ROOT_SLOTA/etc/resolv.conf"

cat > "$ROOT_SLOTA/etc/apk/repositories" <<'EOF'
https://dl-cdn.alpinelinux.org/alpine/v3.21/main
https://dl-cdn.alpinelinux.org/alpine/v3.21/community
@pmos http://mirror.postmarketos.org/postmarketos/master
EOF

chroot "$ROOT_SLOTA" /bin/sh -c "
set -e
apk update --allow-untrusted
apk add --no-cache iw wpa_supplicant wireless-regdb
apk add --no-cache --allow-untrusted pd-mapper@pmos tqftpserv@pmos || true
rm -rf /var/cache/apk/* /usr/share/man/* /usr/share/doc/*
"

echo "Checking pd-mapper & tqftpserv installation:"
ls -la "$ROOT_SLOTA/usr/bin/pd-mapper" "$ROOT_SLOTA/usr/bin/tqftpserv" 2>/dev/null || true

KREL=$(ls "$KMOD_ROOT/lib/modules" | head -n 1)
SRC_MOD="$KMOD_ROOT/lib/modules/$KREL"
DST_MOD="$ROOT_SLOTA/lib/modules/$KREL"
rm -rf "$DST_MOD"
mkdir -p "$DST_MOD"
cp -a "$SRC_MOD"/modules.order "$SRC_MOD"/modules.builtin* "$DST_MOD/"

MOD_NAMES=(
    msm panel-boe-td4300
    rmi_core rmi_i2c
    qcom_smb2 pmi8998_fg qcom_spmi_rradc qcom_battmgr
    qcom_q6v5_mss qcom_q6v5_pas qcom_pil_info qcom_sysmon qcom_common qcom_glink_smem
    qrtr qrtr-smd qrtr-tun
    ath10k_snoc ath10k_core mac80211 cfg80211 rfkill
    bluetooth hci_uart btqca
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

echo "Slot-A kernel modules size: $(du -sh "$DST_MOD" | cut -f1)"
chroot "$ROOT_SLOTA" /sbin/depmod "$KREL"

# Stage firmware:
# - Kernel-loaded blobs as .zst (CONFIG_FW_LOADER_COMPRESS_ZSTD=y)
# - Userspace pd-mapper / tqftpserv blobs (wlanmdsp.mbn, *.jsn) UNCOMPRESSED
FW_PAYTON="$ROOT_SLOTA/lib/firmware/qcom/sdm630/motorola/payton"
mkdir -p "$FW_PAYTON" \
    "$ROOT_SLOTA/lib/firmware/ath10k/WCN3990/hw1.0" \
    "$ROOT_SLOTA/lib/firmware/qca"

cp -f "$BUILD/firmware-zst/qcom/sdm630/motorola/payton/a508_zap.mbn.zst" "$FW_PAYTON/"
cp -f "$BUILD/firmware-zst/qcom/sdm630/motorola/payton/mba.mbn.zst" "$FW_PAYTON/"
cp -f "$BUILD/firmware-zst/qcom/sdm630/motorola/payton/modem.mbn.zst" "$FW_PAYTON/"
cp -f "$WS/firmware/qcom/sdm630/motorola/payton/wlanmdsp.mbn" "$FW_PAYTON/"
cp -f "$WS/firmware/qcom/sdm630/motorola/payton/"*.jsn "$FW_PAYTON/"
ln -sf "qcom/sdm630/motorola/payton/wlanmdsp.mbn" "$ROOT_SLOTA/lib/firmware/wlanmdsp.mbn"

cp -f "$BUILD/firmware-zst/ath10k/WCN3990/hw1.0/board.bin.zst" "$ROOT_SLOTA/lib/firmware/ath10k/WCN3990/hw1.0/"
cp -f "$BUILD/firmware-zst/qca/"* "$ROOT_SLOTA/lib/firmware/qca/"

echo "Packing initramfs-slot-a.cpio.gz..."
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
echo "motox4-linux7.3-slot-a.img size: $IMG_BYTES bytes (must be <= 67108864 bytes)"
if [ "$IMG_BYTES" -gt 67108864 ]; then
    echo "ERROR: Image exceeds 64 MiB boot_a partition!"
    exit 1
fi
ls -lh "$WS/build/motox4-linux7.3-slot-a.img"
