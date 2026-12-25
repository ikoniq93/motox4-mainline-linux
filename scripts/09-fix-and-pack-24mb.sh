#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="/home/edward/moto-x4-build"
ROOT_BOOT="$BUILD/rootfs-boot24"

rm -rf "$ROOT_BOOT"
cp -a "$BUILD/rootfs-slot-a" "$ROOT_BOOT"

# Keep ONLY tiny a508_zap.mbn.zst inside boot.img so boot.img stays ~24 MB (< 30 MiB ABL limit!)
# Full modem/Wi-Fi firmware can be mounted from storage or pushed over SSH into /lib/firmware!
rm -rf "$ROOT_BOOT/lib/firmware"
mkdir -p "$ROOT_BOOT/lib/firmware/qcom/sdm630/motorola/payton"
cp -f "$BUILD/firmware-zst/qcom/sdm630/motorola/payton/a508_zap.mbn.zst" \
    "$ROOT_BOOT/lib/firmware/qcom/sdm630/motorola/payton/"

# Write fixed /init that loads dwc3-qcom + phy-qcom-qusb2 BEFORE binding UDC and checks $G/UDC properly
cat > "$ROOT_BOOT/init" <<'EOF'
#!/bin/sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin

mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev 2>/dev/null || true
mkdir -p /dev/pts /dev/shm /run /tmp /sys/kernel/config /sys/fs/pstore /var/lib/misc
mount -t devpts devpts /dev/pts
mount -t tmpfs tmpfs /run
mount -t tmpfs tmpfs /tmp
mount -t configfs configfs /sys/kernel/config 2>/dev/null || true
mount -t pstore pstore /sys/fs/pstore 2>/dev/null || true

touch /var/lib/misc/udhcpd.leases
hostname motox4

log() {
    echo "[motox4-init] $*" >> /boot.log
    [ -w /dev/kmsg ] && echo "<6>[motox4-init] $*" > /dev/kmsg 2>/dev/null || true
    [ -c /dev/tty1 ] && echo "[motox4-init] $*" > /dev/tty1 2>/dev/null || true
}

log "Booting Mainline Linux $(uname -r) on Motorola Moto X4 (payton)..."

# Explicitly probe Qualcomm USB2 PHY & DWC3 controller modules first
modprobe phy_qcom_qusb2 2>/dev/null || modprobe phy-qcom-qusb2 2>/dev/null || true
modprobe dwc3_qcom 2>/dev/null || modprobe dwc3-qcom 2>/dev/null || true
modprobe dwc3 2>/dev/null || true
sleep 0.5

setup_usb_network() {
    G=/sys/kernel/config/usb_gadget/g1
    if [ ! -d /sys/kernel/config/usb_gadget ]; then
        log "WARN: configfs usb_gadget missing"
        return
    fi
    mkdir -p "$G/strings/0x409" "$G/configs/c.1/strings/0x409" "$G/functions/ncm.usb0"
    echo 0x1d6b > "$G/idVendor"
    echo 0x0104 > "$G/idProduct"
    echo 0x0100 > "$G/bcdDevice"
    echo 0x0200 > "$G/bcdUSB"
    echo "ZY225B3WRX" > "$G/strings/0x409/serialnumber"
    echo "Motorola" > "$G/strings/0x409/manufacturer"
    echo "Moto X4 Mainline Linux" > "$G/strings/0x409/product"
    echo "USB CDC-NCM Network" > "$G/configs/c.1/strings/0x409/configuration"
    echo 500 > "$G/configs/c.1/MaxPower"
    [ -f "$G/functions/ncm.usb0/dev_addr" ] && echo "02:11:22:33:44:55" > "$G/functions/ncm.usb0/dev_addr" 2>/dev/null || true
    [ -f "$G/functions/ncm.usb0/host_addr" ] && echo "02:11:22:33:44:56" > "$G/functions/ncm.usb0/host_addr" 2>/dev/null || true
    ln -sf "$G/functions/ncm.usb0" "$G/configs/c.1/" 2>/dev/null || true

    UDC=$(ls /sys/class/udc 2>/dev/null | head -n 1)
    CUR_UDC=$(cat "$G/UDC" 2>/dev/null | tr -d '\n' || true)
    if [ -n "$UDC" ] && [ "$CUR_UDC" != "$UDC" ]; then
        echo "" > "$G/UDC" 2>/dev/null || true
        echo "$UDC" > "$G/UDC"
        log "Bound USB NCM gadget to UDC: $UDC"
    elif [ -z "$UDC" ]; then
        log "WARN: /sys/class/udc still empty"
    fi

    ip link set lo up 2>/dev/null || true
    if ip link show usb0 >/dev/null 2>&1; then
        if ! ip -4 addr show dev usb0 | grep -q "172.16.42.1"; then
            ip addr add 172.16.42.1/24 dev usb0 2>/dev/null || true
        fi
        ip link set usb0 up 2>/dev/null || true
        pidof udhcpd >/dev/null 2>&1 || udhcpd /etc/udhcpd.conf
        log "usb0 configured at 172.16.42.1/24"
    fi
}

setup_usb_network

mkdir -p /etc/dropbear
pidof dropbear >/dev/null 2>&1 || dropbear -R -E -p 22 2>>/boot.log &
log "Dropbear SSH listening on port 22 (root@172.16.42.1, password: motox4)"

if command -v pd-mapper >/dev/null 2>&1; then
    pd-mapper >/tmp/pd-mapper.log 2>&1 &
fi
if command -v tqftpserv >/dev/null 2>&1; then
    tqftpserv >/tmp/tqftpserv.log 2>&1 &
fi

if [ -x /sbin/udevd ]; then
    /sbin/udevd --daemon
elif [ -x /usr/sbin/udevd ]; then
    /usr/sbin/udevd --daemon
fi
udevadm trigger --type=subsystems --action=add
udevadm trigger --type=devices --action=add
udevadm settle --timeout=10 || true

# Re-verify UDC binding AFTER eudev loads all platform & PHY drivers!
CUR_UDC=$(cat /sys/kernel/config/usb_gadget/g1/UDC 2>/dev/null | tr -d '\n' || true)
if [ -z "$CUR_UDC" ]; then
    log "Re-running setup_usb_network post-udev..."
    setup_usb_network
fi

sleep 2

{
    echo ""
    echo "=============================================="
    echo "  MOTO X4 (payton) - MAINLINE LINUX $(uname -r)"
    echo "=============================================="
    echo "Arch / RAM : $(uname -m) / $(awk '/MemTotal/ {printf "%.2f GiB", $2/1048576}' /proc/meminfo)"
    echo "USB UDC    : $(cat /sys/kernel/config/usb_gadget/g1/UDC 2>/dev/null || echo unbound)"
    echo "USB SSH    : ssh root@172.16.42.1  (pw: motox4)"
    echo "Switch OS  : run 'reboot-to-android' for LineageOS 22"
    echo "DRM Cards  : $(ls /sys/class/drm/ 2>/dev/null | tr '\n' ' ')"
    echo "Inputs     : $(grep '^N: Name=' /proc/bus/input/devices 2>/dev/null | cut -d'"' -f2 | tr '\n' ', ')"
    echo "Net Devs   : $(ip -br link | awk '{print $1"(" $2 ")"}' | tr '\n' ' ')"
    for ps in /sys/class/power_supply/*; do
        [ -d "$ps" ] || continue
        echo "Power [$(basename "$ps")]: status=$(cat "$ps/status" 2>/dev/null || echo n/a) cap=$(cat "$ps/capacity" 2>/dev/null || echo n/a)% volt=$(cat "$ps/voltage_now" 2>/dev/null || echo n/a)"
    done
    echo "Storage    : $(lsblk -d -n -o NAME,SIZE 2>/dev/null | tr '\n' ' ')"
    echo "=============================================="
} | tee -a /boot.log /dev/tty1 >/dev/kmsg 2>/dev/null || true

while true; do
    if [ -c /dev/tty1 ]; then
        setsid /sbin/getty -n -l /bin/sh 38400 tty1 linux 2>/dev/null || sleep 5
    else
        sleep 10
    fi
done
EOF
chmod 0755 "$ROOT_BOOT/init"

(cd "$ROOT_BOOT" && find . -print0 | cpio --null -o -H newc | gzip -9 > "$WS/build/initramfs-boot24.cpio.gz")

mkbootimg \
    --kernel "$WS/build/Image.gz-dtb" \
    --ramdisk "$WS/build/initramfs-boot24.cpio.gz" \
    --cmdline "rw loglevel=7" \
    --base 0x00000000 \
    --kernel_offset 0x00008000 \
    --ramdisk_offset 0x01000000 \
    --tags_offset 0x00000100 \
    --pagesize 4096 \
    --os_version 15.0.0 \
    --os_patch_level 2025-02 \
    --header_version 0 \
    -o "$WS/build/motox4-linux7.3-boot24.img"

BYTES=$(stat -c%s "$WS/build/motox4-linux7.3-boot24.img")
echo "motox4-linux7.3-boot24.img size: $BYTES bytes (ABL 30 MiB limit: 31457280)"
ls -lh "$WS/build/motox4-linux7.3-boot24.img"
