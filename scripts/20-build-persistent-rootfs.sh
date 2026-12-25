#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="/home/edward/moto-x4-build"
TARBALL="$BUILD/alpine-minirootfs-3.21.3-aarch64.tar.gz"
BLD_CHROOT="$BUILD/rootfs-qcom-builder"
KMOD_ROOT="$BUILD/kmod-root"
PROOT="$BUILD/rootfs-persistent"

cleanup() {
    umount -lf "$PROOT/dev" 2>/dev/null || true
    umount -lf "$PROOT/proc" 2>/dev/null || true
    umount -lf "$PROOT/sys" 2>/dev/null || true
}
trap cleanup EXIT

echo "[1/6] Extracting clean Alpine 3.21.3 aarch64 rootfs..."
cleanup
if findmnt -R "$PROOT" >/dev/null 2>&1; then
    echo "ABORT: Active mounts remain under $PROOT; refusing rm -rf!" >&2
    exit 1
fi
rm -rf --one-file-system "$PROOT"
mkdir -p "$PROOT"
tar -xzf "$TARBALL" -C "$PROOT"

mount -t proc proc "$PROOT/proc"
mount -t sysfs sysfs "$PROOT/sys"
mount --bind /dev "$PROOT/dev"
cp -f /etc/resolv.conf "$PROOT/etc/resolv.conf"

echo "[2/6] Installing OpenRC, OpenSSH, Wi-Fi tools, eudev, utilities via apk..."
chroot "$PROOT" /bin/sh -c '
set -e
apk update
apk add --no-cache \
    alpine-base busybox-extras openrc util-linux e2fsprogs e2fsprogs-extra \
    eudev eudev-openrc udev-init-scripts udev-init-scripts-openrc kmod zstd \
    openssh bash sudo shadow \
    htop tmux nano less curl wget ca-certificates \
    iproute2 iputils iw wpa_supplicant wireless-regdb dhcpcd \
    i2c-tools evtest usbutils chrony tzdata

echo "root:motox4" | chpasswd
# Host keys are intentionally NOT baked into the shared tarball; OpenRC sshd
# generates unique per-device host keys automatically on first boot.
rm -f /etc/ssh/ssh_host_*

sed -i "s/^#*PermitRootLogin.*/PermitRootLogin yes/" /etc/ssh/sshd_config
sed -i "s/^#*PasswordAuthentication.*/PasswordAuthentication yes/" /etc/ssh/sshd_config

rc-update add devfs sysinit
rc-update add dmesg sysinit
rc-update add udev sysinit
rc-update add udev-trigger sysinit
rc-update add udev-settle sysinit

rc-update add modules boot
rc-update add sysctl boot
rc-update add hostname boot
rc-update add bootmisc boot
rc-update add networking boot 2>/dev/null || true

rc-update add sshd default
rc-update add chronyd default 2>/dev/null || true
rc-update add local default
rc-update add udev-postmount default

rc-update add mount-ro shutdown
rc-update add killprocs shutdown
rc-update add savecache shutdown
'

cleanup

echo "[3/6] Installing FULL 7.3.6-sdm660+ kernel modules & running depmod..."
KREL=$(ls "$KMOD_ROOT/lib/modules" | head -n 1)
mkdir -p "$PROOT/lib/modules"
cp -a "$KMOD_ROOT/lib/modules/$KREL" "$PROOT/lib/modules/"
rm -f "$PROOT/lib/modules/$KREL/build" "$PROOT/lib/modules/$KREL/source"
chroot "$PROOT" /sbin/depmod "$KREL"

echo "[4/6] Installing ALL Motorola-signed squashed firmware (GPU, ADSP, MPSS, WCN3990 Wi-Fi/BT, Venus)..."
mkdir -p "$PROOT/lib/firmware"
cp -a "$WS/firmware/"* "$PROOT/lib/firmware/"

echo "[5/6] Installing Qualcomm mainline daemons (rmtfs, diag-router, tqftpserv, qbootctl, qrtr)..."
cp -a "$BLD_CHROOT/usr/lib/libqrtr.so"* "$PROOT/usr/lib/"
for bin in rmtfs diag-router tqftpserv pd-mapper qrtr-lookup qbootctl; do
    if [ -f "$BLD_CHROOT/usr/bin/$bin" ]; then
        cp -f "$BLD_CHROOT/usr/bin/$bin" "$PROOT/usr/bin/$bin"
        chmod 0755 "$PROOT/usr/bin/$bin"
    fi
done

echo "[6/6] Configuring fstab, SSH authorized_keys, USB NCM + Wi-Fi auto-bringup, and helper commands..."
echo "motox4" > "$PROOT/etc/hostname"
cat > "$PROOT/etc/hosts" <<'EOF'
127.0.0.1   localhost motox4
::1         localhost motox4
EOF

cat > "$PROOT/etc/fstab" <<'EOF'
LABEL=motox4_root   /               ext4    rw,relatime,errors=remount-ro   0 1
tmpfs               /tmp            tmpfs   nosuid,nodev                    0 0
configfs            /sys/kernel/config configfs defaults,nofail             0 0
EOF

mkdir -p "$PROOT/root/.ssh"
chmod 0700 "$PROOT/root/.ssh"
cp -f "$WS/build/id_ed25519_motox4.pub" "$PROOT/root/.ssh/authorized_keys"
chmod 0600 "$PROOT/root/.ssh/authorized_keys"

cat > "$PROOT/etc/udhcpd.conf" <<'EOF'
start           172.16.42.2
end             172.16.42.20
interface       usb0
max_leases      19
option  subnet  255.255.255.0
option  lease   86400
EOF
mkdir -p "$PROOT/var/lib/misc"
touch "$PROOT/var/lib/misc/udhcpd.leases"

mkdir -p "$PROOT/etc/local.d"
cat > "$PROOT/etc/local.d/10-motox4-hardware.start" <<'EOF'
#!/bin/sh
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

# 1. Ensure USB CDC-NCM gadget (172.16.42.1/24) stays bound and active
mountpoint -q /sys/kernel/config || mount -t configfs configfs /sys/kernel/config 2>/dev/null || true
G=/sys/kernel/config/usb_gadget/g1
if [ -d /sys/kernel/config/usb_gadget ]; then
    mkdir -p "$G/strings/0x409" "$G/configs/c.1/strings/0x409" "$G/functions/ncm.usb0"
    [ -z "$(cat "$G/UDC" 2>/dev/null)" ] && {
        echo 0x1d6b > "$G/idVendor" 2>/dev/null || true
        echo 0x0104 > "$G/idProduct" 2>/dev/null || true
        echo 0x0100 > "$G/bcdDevice" 2>/dev/null || true
        echo 0x0200 > "$G/bcdUSB" 2>/dev/null || true
        echo "ZY225B3WRX" > "$G/strings/0x409/serialnumber" 2>/dev/null || true
        echo "Motorola" > "$G/strings/0x409/manufacturer" 2>/dev/null || true
        echo "Moto X4 Mainline Linux" > "$G/strings/0x409/product" 2>/dev/null || true
        echo "USB CDC-NCM Network" > "$G/configs/c.1/strings/0x409/configuration" 2>/dev/null || true
        echo 500 > "$G/configs/c.1/MaxPower" 2>/dev/null || true
        echo "02:11:22:33:44:55" > "$G/functions/ncm.usb0/dev_addr" 2>/dev/null || true
        echo "02:11:22:33:44:56" > "$G/functions/ncm.usb0/host_addr" 2>/dev/null || true
        ln -sf "$G/functions/ncm.usb0" "$G/configs/c.1/" 2>/dev/null || true
        UDC=$(ls /sys/class/udc 2>/dev/null | head -n 1)
        [ -n "$UDC" ] && echo "$UDC" > "$G/UDC" 2>/dev/null || true
    }
    ip link set lo up 2>/dev/null || true
    if ip link show usb0 >/dev/null 2>&1; then
        ip -4 addr show dev usb0 | grep -q "172.16.42.1" || ip addr add 172.16.42.1/24 dev usb0 2>/dev/null || true
        ip link set usb0 up 2>/dev/null || true
        pidof udhcpd >/dev/null 2>&1 || udhcpd /etc/udhcpd.conf
    fi
fi

# 2. Start Qualcomm DSP support daemons (tqftpserv, diag-router, RAM-backed read-only rmtfs)
pidof tqftpserv >/dev/null 2>&1 || /usr/bin/tqftpserv >/var/log/tqftpserv.log 2>&1 &
pidof diag-router >/dev/null 2>&1 || /usr/bin/diag-router >/var/log/diag-router.log 2>&1 &

if ! pidof rmtfs >/dev/null 2>&1 && [ -b /dev/disk/by-partlabel/modemst1 ]; then
    mkdir -p /run/rmtfs-ram
    dd if=/dev/disk/by-partlabel/modemst1 of=/run/rmtfs-ram/modem_fs1 bs=4096 2>/dev/null || true
    dd if=/dev/disk/by-partlabel/modemst2 of=/run/rmtfs-ram/modem_fs2 bs=4096 2>/dev/null || true
    dd if=/dev/disk/by-partlabel/fsc      of=/run/rmtfs-ram/modem_fsc bs=4096 2>/dev/null || true
    dd if=/dev/disk/by-partlabel/fsg_b    of=/run/rmtfs-ram/modem_fsg bs=4096 2>/dev/null || true
    /usr/bin/rmtfs -r -o /run/rmtfs-ram -s >/var/log/rmtfs.log 2>&1 &
    sleep 1
fi

# 3. Boot ADSP & MPSS (WCN3990 Wi-Fi DSP) in background and auto-connect Wi-Fi if configured
(
    for rp in /sys/class/remoteproc/remoteproc*; do
        [ -f "$rp/state" ] || continue
        if [ "$(cat "$rp/state" 2>/dev/null)" = "offline" ]; then
            printf start > "$rp/state" 2>/dev/null || true
        fi
    done
    for i in 1 2 3 4 5 6 7 8 9 10 11 12; do
        ip link show wlan0 >/dev/null 2>&1 && break
        sleep 1
    done
    if ip link show wlan0 >/dev/null 2>&1; then
        ip link set wlan0 up 2>/dev/null || true
        if [ -f /etc/wpa_supplicant/wpa_supplicant.conf ]; then
            pidof wpa_supplicant >/dev/null 2>&1 || wpa_supplicant -B -i wlan0 -c /etc/wpa_supplicant/wpa_supplicant.conf >/var/log/wpa_supplicant.log 2>&1
            pidof dhcpcd >/dev/null 2>&1 || dhcpcd -b wlan0 >/var/log/dhcpcd.log 2>&1
        fi
    fi
) &
EOF
chmod 0755 "$PROOT/etc/local.d/10-motox4-hardware.start"

mkdir -p "$PROOT/usr/local/bin"
cat > "$PROOT/usr/local/bin/reboot-to-android" <<'EOF'
#!/bin/sh
set -e
echo "Switching active A/B boot slot back to Slot B (LineageOS 22)..."
qbootctl -i -s b
sync
reboot
EOF
chmod 0755 "$PROOT/usr/local/bin/reboot-to-android"
ln -sf /usr/local/bin/reboot-to-android "$PROOT/usr/bin/reboot-to-android"

cat > "$PROOT/usr/local/bin/connect-wifi" <<'EOF'
#!/bin/sh
set -e
if [ $# -lt 1 ]; then
    echo "Usage: connect-wifi <SSID> [PASSPHRASE]"
    exit 1
fi
SSID="$1"
PSK="${2:-}"
mkdir -p /etc/wpa_supplicant
if [ -n "$PSK" ]; then
    wpa_passphrase "$SSID" "$PSK" > /etc/wpa_supplicant/wpa_supplicant.conf
else
    cat > /etc/wpa_supplicant/wpa_supplicant.conf <<CONF
network={
    ssid="$SSID"
    key_mgmt=NONE
}
CONF
fi
chmod 0600 /etc/wpa_supplicant/wpa_supplicant.conf
killall wpa_supplicant 2>/dev/null || true
ip link set wlan0 up
wpa_supplicant -B -i wlan0 -c /etc/wpa_supplicant/wpa_supplicant.conf
pidof dhcpcd >/dev/null 2>&1 && dhcpcd -n wlan0 || dhcpcd wlan0
ip -4 addr show dev wlan0
EOF
chmod 0755 "$PROOT/usr/local/bin/connect-wifi"

echo "Packing persistent rootfs archive..."
tar --numeric-owner -czf "$WS/build/motox4-persistent-rootfs.tar.gz" -C "$PROOT" .
ls -lh "$WS/build/motox4-persistent-rootfs.tar.gz"
