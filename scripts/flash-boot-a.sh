#!/bin/sh
# Unified, defensive on-device flasher for Motorola Moto X4 (payton) boot_a.
# Usage: flash-boot-a.sh <boot_img_path> <expected_sha256> [--reboot]
set -eu

if [ "$#" -lt 2 ] || [ "$#" -gt 3 ]; then
    echo "Usage: $0 <boot_img_path> <expected_sha256> [--reboot]" >&2
    exit 2
fi

IMG="$1"
EXP_SHA=$(printf '%s' "$2" | tr 'A-F' 'a-f')
DO_REBOOT="${3:-}"
MAX_BOOT_BYTES=30720000
MIN_BOOT_BYTES=8388608

if [ ! -f "$IMG" ]; then
    echo "ERROR: Image '$IMG' not found!" >&2
    exit 1
fi

IMG_SIZE=$(stat -c %s "$IMG")
if [ "$IMG_SIZE" -lt "$MIN_BOOT_BYTES" ] || [ "$IMG_SIZE" -gt "$MAX_BOOT_BYTES" ]; then
    echo "ERROR: Image size $IMG_SIZE out of bounds ($MIN_BOOT_BYTES..$MAX_BOOT_BYTES bytes)!" >&2
    exit 1
fi

SRC_SHA=$(sha256sum "$IMG" | awk '{print $1}')
if [ "$SRC_SHA" != "$EXP_SHA" ]; then
    echo "ERROR: Uploaded image SHA-256 mismatch! expected=$EXP_SHA got=$SRC_SHA" >&2
    exit 1
fi

if [ ! -e /dev/disk/by-partlabel/boot_a ]; then
    echo "ERROR: /dev/disk/by-partlabel/boot_a not found!" >&2
    exit 1
fi

PART=$(readlink -f /dev/disk/by-partlabel/boot_a)
PART_BASE=$(basename "$PART")
UEVENT="/sys/class/block/$PART_BASE/uevent"

if [ ! -b "$PART" ] || [ ! -f "$UEVENT" ]; then
    echo "ERROR: Resolved target '$PART' is not a valid block partition!" >&2
    exit 1
fi

if ! grep -qx "PARTNAME=boot_a" "$UEVENT"; then
    echo "ERROR: Partition '$PART' uevent does not have PARTNAME=boot_a!" >&2
    exit 1
fi

# Verify parent disk is the internal eMMC (must have a hardware boot0 sibling)
PARENT_SYS=$(readlink -f "/sys/class/block/$PART_BASE/..")
PARENT_BASE=$(basename "$PARENT_SYS")
if [ ! -e "/sys/class/block/${PARENT_BASE}boot0" ]; then
    echo "ERROR: Parent block device '$PARENT_BASE' has no ${PARENT_BASE}boot0 (not internal eMMC)!" >&2
    exit 1
fi

PART_BYTES=$(blockdev --getsize64 "$PART")
if [ "$IMG_SIZE" -gt "$PART_BYTES" ]; then
    echo "ERROR: Image size $IMG_SIZE exceeds partition capacity $PART_BYTES!" >&2
    exit 1
fi

echo "Backing up current boot_a ($PART) to /root/boot_a.prev.img..."
head -c "$MAX_BOOT_BYTES" "$PART" > /root/boot_a.prev.img
sync

echo "Flashing $IMG ($IMG_SIZE bytes) -> $PART (PARTNAME=boot_a on $PARENT_BASE)..."
dd if="$IMG" of="$PART" bs=1M conv=fsync
GOT_SHA=$(head -c "$IMG_SIZE" "$PART" | sha256sum | awk '{print $1}')
echo "boot_a expected=$EXP_SHA got=$GOT_SHA"

if [ "$GOT_SHA" != "$EXP_SHA" ]; then
    echo "CRITICAL: Readback SHA-256 mismatch! Restoring /root/boot_a.prev.img..." >&2
    dd if=/root/boot_a.prev.img of="$PART" bs=1M conv=fsync
    sync
    exit 1
fi

# Reset Slot A active/retry counter so ABL gives the new kernel fresh boot attempts
if command -v qbootctl >/dev/null 2>&1; then
    qbootctl -s a >/dev/null 2>&1 || true
fi

sync
echo "=== SUCCESS: boot_a verified ($GOT_SHA) ==="

if [ "$DO_REBOOT" = "--reboot" ]; then
    echo "Rebooting cleanly in 1s..."
    nohup sh -c 'sleep 1; reboot' >/dev/null 2>&1 &
fi
