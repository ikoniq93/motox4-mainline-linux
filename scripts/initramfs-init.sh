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

find_part_by_name() {
    _want="$1"
    if [ -b "/dev/disk/by-partlabel/$_want" ]; then
        echo "/dev/disk/by-partlabel/$_want"
        return 0
    fi
    for _ue in /sys/class/block/*/uevent; do
        [ -f "$_ue" ] || continue
        if grep -qx "PARTNAME=$_want" "$_ue" 2>/dev/null; then
            _bn=$(basename "$(dirname "$_ue")")
            [ -b "/dev/$_bn" ] && { echo "/dev/$_bn"; return 0; }
        fi
    done
    return 1
}

log "Booting Mainline Linux $(uname -r) on Motorola Moto X4 (payton)!"

# Check for persistent ext4 rootfs on microSD (/dev/mmcblk2p1, LABEL=motox4_root)
for _try in 1 2 3 4 5 6 7 8 9 10 11 12; do
    [ -b /dev/mmcblk2p1 ] && break
    sleep 0.5 2>/dev/null || sleep 1
done

if [ -b /dev/mmcblk2p1 ] && blkid /dev/mmcblk2p1 2>/dev/null | grep -q 'LABEL="motox4_root"'; then
    mkdir -p /newroot
    if mount -t ext4 -o rw,relatime /dev/mmcblk2p1 /newroot 2>/dev/null && [ -x /newroot/sbin/init ]; then
        log "Found persistent ext4 rootfs (motox4_root) on /dev/mmcblk2p1 — switching root to OpenRC!"
        KREL="$(uname -r)"
        if [ -d "/lib/modules/$KREL" ] && ! cmp -s "/lib/modules/$KREL/.boot-modules.sha256" "/newroot/lib/modules/$KREL/.boot-modules.sha256" 2>/dev/null; then
            log "Boot module manifest changed for $KREL — syncing modules into persistent rootfs..."
            mkdir -p "/newroot/lib/modules/$KREL"
            cp -af "/lib/modules/$KREL/"* "/newroot/lib/modules/$KREL/" 2>/dev/null || true
            cp -af "/lib/modules/$KREL/.boot-modules.sha256" "/newroot/lib/modules/$KREL/.boot-modules.sha256" 2>/dev/null || true
            chroot /newroot /sbin/depmod -a "$KREL" 2>/dev/null || true
            sync
        fi
        umount /sys/fs/pstore 2>/dev/null || true
        umount /sys/kernel/config 2>/dev/null || true
        umount /tmp 2>/dev/null || true
        umount /run 2>/dev/null || true
        umount /dev/pts 2>/dev/null || true
        exec switch_root /newroot /sbin/init
        # Fallback if switch_root fails so PID 1 never panics
        mount -t devpts devpts /dev/pts 2>/dev/null || true
        mount -t tmpfs tmpfs /run 2>/dev/null || true
        mount -t tmpfs tmpfs /tmp 2>/dev/null || true
        mount -t configfs configfs /sys/kernel/config 2>/dev/null || true
        umount /newroot 2>/dev/null || true
        log "ERROR: switch_root failed; falling back to RAM rescue OS"
    else
        umount /newroot 2>/dev/null || true
        log "WARN: /dev/mmcblk2p1 mount or /sbin/init check failed; falling back to RAM rescue OS"
    fi
else
    log "No motox4_root microSD found; booting built-in RAM rescue OS"
fi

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

mkdir -p /etc/dropbear
pidof dropbear >/dev/null 2>&1 || dropbear -R -E -p 22 2>>/boot.log &
log "Dropbear SSH started on port 22"

if command -v tqftpserv >/dev/null 2>&1; then tqftpserv >/tmp/tqftpserv.log 2>&1 & fi
if command -v diag-router >/dev/null 2>&1; then diag-router >/tmp/diag-sink.log 2>&1 & fi

if [ -x /sbin/udevd ]; then
    /sbin/udevd --daemon
elif [ -x /usr/sbin/udevd ]; then
    /usr/sbin/udevd --daemon
fi
udevadm trigger --type=subsystems --action=add
udevadm trigger --type=devices --action=add
udevadm settle --timeout=10 || true

P_MST1=$(find_part_by_name modemst1 || true)
P_MST2=$(find_part_by_name modemst2 || true)
P_FSC=$(find_part_by_name fsc || true)
P_FSG=$(find_part_by_name fsg_b || true)
if [ -x /usr/bin/rmtfs ] && [ -n "$P_MST1" ] && [ -n "$P_MST2" ] && [ -n "$P_FSC" ] && [ -n "$P_FSG" ]; then
    mkdir -p /tmp/rmtfs-ram
    dd if="$P_MST1" of=/tmp/rmtfs-ram/modem_fs1 bs=4096 2>/dev/null || true
    dd if="$P_MST2" of=/tmp/rmtfs-ram/modem_fs2 bs=4096 2>/dev/null || true
    dd if="$P_FSC"  of=/tmp/rmtfs-ram/modem_fsc bs=4096 2>/dev/null || true
    dd if="$P_FSG"  of=/tmp/rmtfs-ram/modem_fsg bs=4096 2>/dev/null || true
    /usr/bin/rmtfs -r -o /tmp/rmtfs-ram -s >/tmp/rmtfs.log 2>&1 &
    log "Started RAM-backed read-only rmtfs for MPSS/WCN3990"
fi

CUR_UDC=$(cat /sys/kernel/config/usb_gadget/g1/UDC 2>/dev/null | tr -d '\n' || true)
if [ -z "$CUR_UDC" ]; then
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
    echo "USB SSH    : ssh root@172.16.42.1"
    echo "Switch OS  : run 'reboot-to-android' for LineageOS 22.1"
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

while true; do
    if [ -c /dev/tty1 ]; then
        setsid /sbin/getty -n -l /bin/sh 38400 tty1 linux 2>/dev/null || sleep 5
    else
        sleep 10
    fi
done
