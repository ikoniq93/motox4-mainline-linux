#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="/home/edward/moto-x4-build"
KMOD_ROOT="$BUILD/kmod-root"
ALPINE_VER="3.21.3"
ALPINE_TAR="$BUILD/alpine-minirootfs-${ALPINE_VER}-aarch64.tar.gz"
ROOT_BASE="$BUILD/rootfs-base"

mkdir -p "$WS/build" "$BUILD"

if [ ! -f "$WS/build/id_ed25519_motox4" ]; then
    echo "[SSH] Generating passwordless SSH keypair in build/id_ed25519_motox4..."
    ssh-keygen -t ed25519 -N "" -C "motox4-mainline" -f "$WS/build/id_ed25519_motox4"
fi
SSH_PUBKEY=$(cat "$WS/build/id_ed25519_motox4.pub")

if [ ! -f "$ALPINE_TAR" ]; then
    echo "[1/5] Downloading Alpine ${ALPINE_VER} aarch64 minirootfs..."
    curl -fsSL "https://dl-cdn.alpinelinux.org/alpine/v3.21/releases/aarch64/alpine-minirootfs-${ALPINE_VER}-aarch64.tar.gz" -o "$ALPINE_TAR"
fi

echo "[2/5] Extracting and populating Alpine ARM64 rootfs (via qemu-aarch64-static)..."
rm -rf "$ROOT_BASE"
mkdir -p "$ROOT_BASE"
tar -xzf "$ALPINE_TAR" -C "$ROOT_BASE"
cp /etc/resolv.conf "$ROOT_BASE/etc/resolv.conf"

# Add edge/community & edge/testing tagged repo for Qualcomm pd-mapper / tqftpserv
tee "$ROOT_BASE/etc/apk/repositories" >/dev/null <<'EOF'
https://dl-cdn.alpinelinux.org/alpine/v3.21/main
https://dl-cdn.alpinelinux.org/alpine/v3.21/community
@edgecomm https://dl-cdn.alpinelinux.org/alpine/edge/community
@edgetest https://dl-cdn.alpinelinux.org/alpine/edge/testing
EOF

chroot "$ROOT_BASE" /bin/sh -c "
set -e
apk update
apk add --no-cache \
    alpine-base busybox-extras kmod eudev udev-init-scripts \
    dropbear dropbear-scp openssh-sftp-server \
    iproute2 iw wpa_supplicant wireless-regdb \
    evtest i2c-tools util-linux-misc pciutils usbutils \
    htop nano curl zstd
apk add --no-cache pd-mapper@edgecomm tqftpserv@edgecomm rmtfs@edgecomm 2>/dev/null || \
apk add --no-cache pd-mapper@edgetest tqftpserv@edgetest rmtfs@edgetest 2>/dev/null || true
echo 'root:motox4' | chpasswd
rm -rf /var/cache/apk/*
"

echo "[3/5] Installing SSH keys, DHCP config, and kernel modules..."
mkdir -p "$ROOT_BASE/root/.ssh" "$ROOT_BASE/etc/dropbear" "$ROOT_BASE/lib/modules" "$ROOT_BASE/lib/firmware"
echo "$SSH_PUBKEY" | tee "$ROOT_BASE/root/.ssh/authorized_keys" >/dev/null
chmod 700 "$ROOT_BASE/root/.ssh"
chmod 600 "$ROOT_BASE/root/.ssh/authorized_keys"
echo "motox4" | tee "$ROOT_BASE/etc/hostname" >/dev/null

tee "$ROOT_BASE/etc/udhcpd.conf" >/dev/null <<'EOF'
start           172.16.42.2
end             172.16.42.20
interface       usb0
max_leases      19
option  subnet  255.255.255.0
option  router  172.16.42.1
option  dns     172.16.42.1
option  lease   86400
EOF

KREL=$(ls "$KMOD_ROOT/lib/modules" | head -n 1)
rsync -a "$KMOD_ROOT/lib/modules/$KREL" "$ROOT_BASE/lib/modules/"
chroot "$ROOT_BASE" /sbin/depmod "$KREL"

# Write custom /init
tee "$ROOT_BASE/init" >/dev/null <<'EOF'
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

# 1. Bring up USB CDC-NCM Gadget immediately for failsafe SSH access on Windows 11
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
    echo "02:11:22:33:44:55" > "$G/functions/ncm.usb0/dev_addr"
    echo "02:11:22:33:44:56" > "$G/functions/ncm.usb0/host_addr"
    ln -sf "$G/functions/ncm.usb0" "$G/configs/c.1/"

    UDC=$(ls /sys/class/udc 2>/dev/null | head -n 1)
    if [ -n "$UDC" ]; then
        echo "" > "$G/UDC" 2>/dev/null || true
        echo "$UDC" > "$G/UDC"
        log "Bound USB NCM gadget to UDC: $UDC"
    else
        log "WARN: No UDC controller found yet"
    fi

    ip link set lo up 2>/dev/null || true
    for i in 1 2 3 4 5; do
        if ip link show usb0 >/dev/null 2>&1; then
            ip addr flush dev usb0 2>/dev/null || true
            ip addr add 172.16.42.1/24 dev usb0
            ip link set usb0 up
            udhcpd /etc/udhcpd.conf
            log "usb0 UP at 172.16.42.1/24 (DHCP serving 172.16.42.2+)"
            break
        fi
        sleep 0.3
    done
}

setup_usb_network

# 2. Start Dropbear SSH right away
mkdir -p /etc/dropbear
dropbear -R -E -p 22 2>>/boot.log &
log "Dropbear SSH listening on port 22 (root@172.16.42.1, password: motox4)"

# 3. Start Qualcomm Hexagon PD-Mapper / TFTP services BEFORE probing remoteproc modules
if command -v pd-mapper >/dev/null 2>&1; then
    pd-mapper >/tmp/pd-mapper.log 2>&1 &
    log "Started pd-mapper"
fi
if command -v tqftpserv >/dev/null 2>&1; then
    tqftpserv >/tmp/tqftpserv.log 2>&1 &
    log "Started tqftpserv"
fi

# 4. Start eudev to auto-load DRM (Adreno 508 + BOE panel), RMI4 touchscreen, PM660 charger/FG, and Wi-Fi
if [ -x /sbin/udevd ]; then
    /sbin/udevd --daemon
elif [ -x /usr/sbin/udevd ]; then
    /usr/sbin/udevd --daemon
fi
udevadm trigger --type=subsystems --action=add
udevadm trigger --type=devices --action=add
udevadm settle --timeout=10 || true

# Re-check UDC in case dwc3 probed via module
if ! ip link show usb0 >/dev/null 2>&1; then
    setup_usb_network
fi

sleep 2

# 5. Print live hardware summary to /dev/tty1 (on-screen BOE display) and /boot.log
{
    echo ""
    echo "=============================================="
    echo "  MOTO X4 (payton) - MAINLINE LINUX $(uname -r)"
    echo "=============================================="
    echo "Arch / RAM : $(uname -m) / $(awk '/MemTotal/ {printf "%.2f GiB", $2/1048576}' /proc/meminfo)"
    echo "USB SSH    : ssh root@172.16.42.1  (pw: motox4)"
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

# Keep init alive forever and run login getty on tty1
while true; do
    if [ -c /dev/tty1 ]; then
        setsid /sbin/getty -n -l /bin/sh 38400 tty1 linux 2>/dev/null || sleep 5
    else
        sleep 10
    fi
done
EOF
chmod 0755 "$ROOT_BASE/init"

echo "[4/5] Building LEAN initramfs (GPU firmware only)..."
ROOT_LEAN="$BUILD/rootfs-lean"
rm -rf "$ROOT_LEAN"
cp -a "$ROOT_BASE" "$ROOT_LEAN"
mkdir -p "$ROOT_LEAN/lib/firmware/qcom/sdm630/motorola/payton"
cp -f "$BUILD/firmware-zst/qcom/sdm630/motorola/payton/a508_zap.mbn.zst" \
    "$ROOT_LEAN/lib/firmware/qcom/sdm630/motorola/payton/"
(cd "$ROOT_LEAN" && find . -print0 | cpio --null -o -H newc | gzip -9 > "$WS/build/initramfs-lean.cpio.gz")

echo "[5/5] Building WIFI+FULL initramfs (GPU + Modem + WCN3990 Wi-Fi/BT firmware)..."
ROOT_WIFI="$BUILD/rootfs-wifi"
rm -rf "$ROOT_WIFI"
cp -a "$ROOT_BASE" "$ROOT_WIFI"
mkdir -p "$ROOT_WIFI/lib/firmware/qcom/sdm630/motorola/payton" \
    "$ROOT_WIFI/lib/firmware/ath10k/WCN3990/hw1.0" \
    "$ROOT_WIFI/lib/firmware/qca"
cp -f "$BUILD/firmware-zst/qcom/sdm630/motorola/payton/a508_zap.mbn.zst" \
    "$BUILD/firmware-zst/qcom/sdm630/motorola/payton/mba.mbn.zst" \
    "$BUILD/firmware-zst/qcom/sdm630/motorola/payton/modem.mbn.zst" \
    "$BUILD/firmware-zst/qcom/sdm630/motorola/payton/wlanmdsp.mbn.zst" \
    "$BUILD/firmware-zst/qcom/sdm630/motorola/payton/"*.jsn \
    "$ROOT_WIFI/lib/firmware/qcom/sdm630/motorola/payton/" 2>/dev/null || true
cp -f "$BUILD/firmware-zst/ath10k/WCN3990/hw1.0/"* "$ROOT_WIFI/lib/firmware/ath10k/WCN3990/hw1.0/"
cp -f "$BUILD/firmware-zst/qca/"* "$ROOT_WIFI/lib/firmware/qca/"
(cd "$ROOT_WIFI" && find . -print0 | cpio --null -o -H newc | gzip -9 > "$WS/build/initramfs-wifi.cpio.gz")

ls -lh "$WS/build/initramfs-lean.cpio.gz" "$WS/build/initramfs-wifi.cpio.gz"
