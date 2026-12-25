#!/bin/sh
set -eu

DEV_TYPE=$(cat /sys/block/mmcblk2/device/type)
if [ "$DEV_TYPE" != "SD" ]; then
    echo "ABORT: /dev/mmcblk2 device/type is '$DEV_TYPE', expected 'SD'!"
    exit 1
fi
if [ -b /dev/mmcblk2boot0 ]; then
    echo "ABORT: /dev/mmcblk2boot0 exists (internal eMMC)!"
    exit 1
fi
if grep -q '^/dev/mmcblk2' /proc/mounts; then
    echo "ABORT: /dev/mmcblk2 is currently mounted (refusing to format active rootfs)!" >&2
    grep '^/dev/mmcblk2' /proc/mounts >&2
    exit 1
fi
if [ "${1:-}" != "--yes-wipe-sdcard" ]; then
    echo "ABORT: Pass --yes-wipe-sdcard to confirm destructive microSD repartitioning." >&2
    exit 1
fi

echo "[1/3] Wiping partition table on /dev/mmcblk2 ($DEV_TYPE, $(cat /sys/block/mmcblk2/device/name))..."
dd if=/dev/zero of=/dev/mmcblk2 bs=1M count=4 conv=fsync

echo "[2/3] Creating single 58.9 GiB Linux partition (/dev/mmcblk2p1)..."
printf "o\nn\np\n1\n2048\n\nw\n" | fdisk /dev/mmcblk2 || true
udevadm settle --timeout=5 || true
sleep 1

if [ ! -b /dev/mmcblk2p1 ]; then
    mdev -s 2>/dev/null || true
    sleep 1
fi

echo "[3/3] Formatting /dev/mmcblk2p1 as ext4 (LABEL=motox4_root)..."
/sbin/mke2fs -t ext4 -F -L motox4_root /dev/mmcblk2p1
mkdir -p /mnt/sdcard
mount -t ext4 /dev/mmcblk2p1 /mnt/sdcard

echo "=== VERIFIED NEW EXT4 MICROSD PARTITION ==="
blkid /dev/mmcblk2p1
df -h /mnt/sdcard
