set -e
apk add --no-cache \
    mesa-dri-gallium \
    elogind elogind-openrc polkit-elogind \
    seatd seatd-openrc \
    tinydm tinydm-openrc \
    gnome-console font-noto font-noto-emoji

# Create standard mobile user 'moto' with touchscreen PIN 123456 (and wheel/sudo + seat/video/input/audio)
id moto >/dev/null 2>&1 || adduser -D -s /bin/bash moto
echo "moto:123456" | chpasswd
for grp in wheel video input audio seat render plugdev netdev; do
    grep -q "^${grp}:" /etc/group && addgroup moto "$grp" 2>/dev/null || true
done
addgroup root seat 2>/dev/null || true
mkdir -p /etc/sudoers.d
echo "%wheel ALL=(ALL:ALL) ALL" > /etc/sudoers.d/wheel
chmod 0440 /etc/sudoers.d/wheel

# Enable & start D-Bus, elogind, polkit, and seatd
rc-update add dbus default
rc-update add elogind boot
rc-update add polkit default 2>/dev/null || true
rc-update add seatd default

rc-service dbus start
rc-service elogind start
rc-service polkit start 2>/dev/null || true
rc-service seatd start

# Configure tinydm for user 'moto' and session phosh.desktop
tinydm-set-session -f -s /usr/share/wayland-sessions/phosh.desktop
sed -i 's/^AUTOLOGIN_UID=.*/AUTOLOGIN_UID=1000/' /etc/conf.d/tinydm 2>/dev/null || true
grep -q "AUTOLOGIN_UID" /etc/conf.d/tinydm 2>/dev/null || echo 'AUTOLOGIN_UID=1000' >> /etc/conf.d/tinydm

rc-update add tinydm default
rc-service tinydm restart

sleep 5
echo "=== RUNNING PHOSH / WAYLAND PROCESSES ==="
ps -ef | grep -E "phoc|phosh|squeekboard|tinydm|seatd|elogind|dbus" | grep -v grep || true
echo "=== TINYDM LOG ==="
cat /var/log/tinydm.log 2>/dev/null || cat ~/.local/state/tinydm.log 2>/dev/null || cat /home/moto/.local/state/tinydm.log 2>/dev/null || true