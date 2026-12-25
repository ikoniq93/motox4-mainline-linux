#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="/home/edward/moto-x4-build"
KDIR="$BUILD/linux"
KMOD_ROOT="$BUILD/kmod-root"
ROOT_NEW="$BUILD/rootfs-bulletproof"

cd "$KDIR"

echo "[1/4] Updating .config (PROC_SYSCTL=y, MMCC/GPUCC=y, SMB2/RRADC/FG=y, console=tty0 override)..."
./scripts/config \
    --enable PROC_SYSCTL \
    --enable MSM_MMCC_8998 \
    --enable MSM_GPUCC_8998 \
    --enable QCOM_SPMI_RRADC \
    --enable QCOM_VADC_COMMON \
    --enable CHARGER_QCOM_SMB2 \
    --enable BATTERY_PMI8998_FG \
    --enable USB_DWC3_GENERIC_PLAT \
    --disable FRAMEBUFFER_CONSOLE_DEFERRED_TAKEOVER \
    --enable CMDLINE_EXTEND \
    --set-str CMDLINE "console=tty0 rw loglevel=7"

make ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- olddefconfig

echo "[2/4] Incremental compile of Linux 7.3.6 Image.gz, DTB, and modules..."
make -j"$(nproc)" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- \
    Image.gz qcom/sdm630-motorola-payton-boe.dtb modules

rm -rf "$KMOD_ROOT"
make -j"$(nproc)" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- \
    INSTALL_MOD_PATH="$KMOD_ROOT" INSTALL_MOD_STRIP=1 modules_install

cp -f arch/arm64/boot/Image.gz "$WS/build/Image.gz"
cp -f arch/arm64/boot/dts/qcom/sdm630-motorola-payton-boe.dtb "$WS/build/sdm630-motorola-payton-boe.dtb"
cat "$WS/build/Image.gz" "$WS/build/sdm630-motorola-payton-boe.dtb" > "$WS/build/Image.gz-dtb"

echo "[3/4] Assembling rootfs with ALL compiled kernel modules + non-volatile kpan logger..."
rm -rf "$ROOT_NEW"
cp -a "$BUILD/rootfs-boot24" "$ROOT_NEW"

KREL=$(ls "$KMOD_ROOT/lib/modules" | head -n 1)
rm -rf "$ROOT_NEW/lib/modules"
mkdir -p "$ROOT_NEW/lib/modules"
cp -a "$KMOD_ROOT/lib/modules/$KREL" "$ROOT_NEW/lib/modules/"
rm -f "$ROOT_NEW/lib/modules/$KREL/build" "$ROOT_NEW/lib/modules/$KREL/source"
chroot "$ROOT_NEW" /sbin/depmod "$KREL"

cat > "$ROOT_NEW/init" <<'EOF'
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
    [ -c /dev/tty0 ] && echo "[motox4-init] $*" > /dev/tty0 2>/dev/null || true
}

dump_kpan() {
    # Save non-volatile diagnostic snapshot to empty 8 MiB kpan partition (/dev/mmcblk0p43)
    if [ -b /dev/mmcblk0p43 ]; then
        {
            echo "=== MOTOX4 MAINLINE LINUX SNAPSHOT ($(date)) ==="
            uname -a
            echo "--- /proc/cmdline ---"
            cat /proc/cmdline
            echo "--- /boot.log ---"
            cat /boot.log 2>/dev/null
            echo "--- /sys/class/udc ---"
            ls -la /sys/class/udc 2>/dev/null
            for u in /sys/class/udc/*; do
                [ -e "$u" ] && echo "$u state=$(cat "$u/state" 2>/dev/null)"
            done
            echo "--- usb role / dwc3 ---"
            find /sys/class/usb_role /sys/kernel/debug/usb -maxdepth 2 2>/dev/null
            echo "--- drm & power_supply ---"
            ls -la /sys/class/drm /sys/class/power_supply 2>/dev/null
            echo "--- ip addr ---"
            ip addr 2>/dev/null
            echo "--- lsmod ---"
            lsmod 2>/dev/null
            echo "--- dmesg ---"
            dmesg 2>/dev/null
            echo "=== END SNAPSHOT ==="
        } | dd of=/dev/mmcblk0p43 bs=4096 count=512 conv=sync,fsync 2>/dev/null || true
    fi
}

log "Booting Mainline Linux $(uname -r) on Motorola Moto X4 (payton)!"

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
        echo "$UDC" > "$G/UDC" 2>>/boot.log || true
        log "Bound USB NCM gadget to UDC: $UDC (now: $(cat "$G/UDC" 2>/dev/null))"
    elif [ -z "$UDC" ]; then
        log "WARN: /sys/class/udc empty"
    fi

    ip link set lo up 2>/dev/null || true
    if ip link show usb0 >/dev/null 2>&1; then
        if ! ip -4 addr show dev usb0 | grep -q "172.16.42.1"; then
            ip addr add 172.16.42.1/24 dev usb0 2>/dev/null || true
        fi
        ip link set usb0 up 2>/dev/null || true
        pidof udhcpd >/dev/null 2>&1 || udhcpd /etc/udhcpd.conf
        log "usb0 UP at 172.16.42.1/24"
    fi
}

setup_usb_network
dump_kpan

mkdir -p /etc/dropbear
pidof dropbear >/dev/null 2>&1 || dropbear -R -E -p 22 2>>/boot.log &
log "Dropbear SSH started on port 22"

if command -v pd-mapper >/dev/null 2>&1; then pd-mapper >/tmp/pd-mapper.log 2>&1 & fi
if command -v tqftpserv >/dev/null 2>&1; then tqftpserv >/tmp/tqftpserv.log 2>&1 & fi

if [ -x /sbin/udevd ]; then
    /sbin/udevd --daemon
elif [ -x /usr/sbin/udevd ]; then
    /usr/sbin/udevd --daemon
fi
udevadm trigger --type=subsystems --action=add
udevadm trigger --type=devices --action=add
udevadm settle --timeout=10 || true

CUR_UDC=$(cat /sys/kernel/config/usb_gadget/g1/UDC 2>/dev/null | tr -d '\n' || true)
if [ -z "$CUR_UDC" ]; then
    setup_usb_network
fi

sleep 2
dump_kpan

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
        echo "Power [$(basename "$ps")]: status=$(cat "$ps/status" 2>/dev/null || echo n/a) cap=$(cat "$ps/capacity" 2>/dev/null || echo n/a)%"
    done
    echo "Storage    : $(lsblk -d -n -o NAME,SIZE 2>/dev/null | tr '\n' ' ')"
    echo "=============================================="
} | tee -a /boot.log /dev/tty0 /dev/tty1 >/dev/kmsg 2>/dev/null || true

dump_kpan

while true; do
    if [ -c /dev/tty1 ]; then
        setsid /sbin/getty -n -l /bin/sh 38400 tty1 linux 2>/dev/null || sleep 5
    else
        sleep 10
    fi
done
EOF
chmod 0755 "$ROOT_NEW/init"

echo "[4/4] Packing motox4-linux7.3-bulletproof.img..."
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
echo "motox4-linux7.3-bulletproof.img size: $BYTES bytes (ABL 30 MiB limit: 31457280)"
ls -lh "$WS/build/motox4-linux7.3-bulletproof.img"
