#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="/home/edward/moto-x4-build"
BLD_CHROOT="$BUILD/rootfs-qcom-builder"
ROOT_NEW="$BUILD/rootfs-bulletproof"

cp -f "$WS/scripts/qcom-diag-sink.c" "$BLD_CHROOT/tmp/qcom-diag-sink.c"
chroot "$BLD_CHROOT" /bin/sh -c "cc -O2 -Wall /tmp/qcom-diag-sink.c -o /usr/bin/qcom-diag-sink && strip /usr/bin/qcom-diag-sink && strip /usr/bin/rmtfs"

cp -f "$BLD_CHROOT/usr/bin/qcom-diag-sink" "$ROOT_NEW/usr/bin/qcom-diag-sink"
cp -f "$BLD_CHROOT/usr/bin/qcom-diag-sink" "$WS/build/qcom-diag-sink"
cp -f "$BLD_CHROOT/usr/bin/rmtfs" "$ROOT_NEW/usr/bin/rmtfs"
cp -f "$BLD_CHROOT/usr/bin/rmtfs" "$WS/build/rmtfs"
cp -L "$BLD_CHROOT/usr/lib/libudev.so.1" "$ROOT_NEW/usr/lib/libudev.so.1"

# Bundle tiny WCN3990 metadata + board.bin + Adreno 508 PM4/PFP firmware directly in initramfs!
mkdir -p "$ROOT_NEW/lib/firmware/ath10k/WCN3990/hw1.0" "$ROOT_NEW/lib/firmware/qcom"
cp -f "$WS/firmware/ath10k/WCN3990/hw1.0/firmware-5.bin" "$ROOT_NEW/lib/firmware/ath10k/WCN3990/hw1.0/firmware-5.bin"
zstd -19 -f "$WS/firmware/ath10k/WCN3990/hw1.0/board.bin" -o "$ROOT_NEW/lib/firmware/ath10k/WCN3990/hw1.0/board.bin.zst"
rm -f "$ROOT_NEW/lib/firmware/ath10k/WCN3990/hw1.0/board.bin"
for fw in a530_pfp.fw a530_pm4.fw; do
    if [ -f "$WS/firmware/qcom/$fw" ]; then
        zstd -19 -f "$WS/firmware/qcom/$fw" -o "$ROOT_NEW/lib/firmware/qcom/${fw}.zst"
    fi
done

# Start rmtfs (RAM-backed read-only EFS) and qcom-diag-sink automatically in /init, and avoid duplicate userspace pd-mapper when kernel pd-mapper is active!
python3 - <<'PY'
from pathlib import Path
init_p = Path("/home/edward/moto-x4-build/rootfs-bulletproof/init")
text = init_p.read_text()
old = """if command -v pd-mapper >/dev/null 2>&1; then pd-mapper >/tmp/pd-mapper.log 2>&1 & fi
if command -v tqftpserv >/dev/null 2>&1; then tqftpserv >/tmp/tqftpserv.log 2>&1 & fi"""

new = """if command -v tqftpserv >/dev/null 2>&1; then tqftpserv >/tmp/tqftpserv.log 2>&1 & fi
if command -v qcom-diag-sink >/dev/null 2>&1; then qcom-diag-sink >/tmp/diag-sink.log 2>&1 & fi"""

if old in text:
    text = text.replace(old, new, 1)

udev_settle = "udevadm settle --timeout=10 || true\n"
rmtfs_hook = """udevadm settle --timeout=10 || true

if [ -x /usr/bin/rmtfs ] && [ -b /dev/mmcblk1p34 ]; then
    mkdir -p /tmp/rmtfs-ram
    dd if=/dev/mmcblk1p34 of=/tmp/rmtfs-ram/modem_fs1 bs=4096 2>/dev/null || true
    dd if=/dev/mmcblk1p35 of=/tmp/rmtfs-ram/modem_fs2 bs=4096 2>/dev/null || true
    dd if=/dev/mmcblk1p27 of=/tmp/rmtfs-ram/modem_fsc bs=4096 2>/dev/null || true
    dd if=/dev/mmcblk1p37 of=/tmp/rmtfs-ram/modem_fsg bs=4096 2>/dev/null || true
    /usr/bin/rmtfs -r -o /tmp/rmtfs-ram -s >/tmp/rmtfs.log 2>&1 &
    log "Started RAM-backed read-only rmtfs for MPSS/WCN3990"
fi
"""
if "rmtfs-ram" not in text:
    assert udev_settle in text
    text = text.replace(udev_settle, rmtfs_hook, 1)

init_p.write_text(text)
print("Updated /init with RAM-backed rmtfs + qcom-diag-sink!")
PY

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
    -o "$WS/build/motox4-linux7.3-smmufixed.img"

BYTES=$(stat -c%s "$WS/build/motox4-linux7.3-smmufixed.img")
echo "Repacked motox4-linux7.3-smmufixed.img: $BYTES bytes (ABL 30 MiB limit: 31457280)"
if [ "$BYTES" -gt 31457280 ]; then
    echo "ERROR: Exceeds 30 MiB!"
    exit 1
fi
ls -lh "$WS/build/motox4-linux7.3-smmufixed.img"
