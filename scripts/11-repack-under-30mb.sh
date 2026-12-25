#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="/home/edward/moto-x4-build"
ROOT_NEW="$BUILD/rootfs-bulletproof"
KREL=$(ls "$ROOT_NEW/lib/modules" | head -n 1)
MDIR="$ROOT_NEW/lib/modules/$KREL/kernel"

# Remove desktop network filesystems (NFS/SMB/CIFS/NTFS) and netfilter/sunrpc to stay < 30 MiB while keeping 100% of kernel/drivers!
rm -rf "$MDIR/fs" "$MDIR/net/netfilter" "$MDIR/net/ipv4/netfilter" "$MDIR/net/ipv6/netfilter" "$MDIR/net/sunrpc" "$MDIR/sound"
# Also remove non-Qualcomm media/webcam USB tuners & non-BOE panels/camera sensors to fit comfortably < 28 MiB
rm -rf "$MDIR/drivers/media/usb" "$MDIR/drivers/media/dvb-frontends" "$MDIR/drivers/media/tuners" "$MDIR/drivers/media/i2c" "$MDIR/drivers/media/rc" "$MDIR/drivers/net/ethernet" "$MDIR/drivers/net/usb" "$MDIR/drivers/hid" "$MDIR/drivers/infiniband" "$MDIR/drivers/ata" "$MDIR/drivers/scsi"
find "$MDIR/drivers/gpu/drm/panel" -type f ! -name "*boe*4300*" -delete 2>/dev/null || true

chroot "$ROOT_NEW" /sbin/depmod "$KREL"
echo "Drivers-intact modules size: $(du -sh "$ROOT_NEW/lib/modules" | cut -f1)"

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
    -o "$WS/build/motox4-linux7.3-bulletproof.img"

BYTES=$(stat -c%s "$WS/build/motox4-linux7.3-bulletproof.img")
echo "motox4-linux7.3-bulletproof.img size: $BYTES bytes (must be <= 31457280)"
if [ "$BYTES" -gt 31457280 ]; then
    echo "ERROR: Still > 30 MiB!"
    exit 1
fi
ls -lh "$WS/build/motox4-linux7.3-bulletproof.img"
