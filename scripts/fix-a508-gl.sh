set -e
cat > /etc/profile.d/90-adreno-a508-fixes.sh <<'EOF'
# Adreno 508 (fd5): disable TILE5_3 macrotiling bank-swizzle corruption and GTK4 NGL fd5 glyph shader bug
export FD_MESA_DEBUG=notile
export GSK_RENDERER=cairo
EOF
chmod 0644 /etc/profile.d/90-adreno-a508-fixes.sh

# Cleanly stop tinydm and any lingering phoc/phosh session holding /dev/dri/card1
rc-service tinydm stop || true
killall -9 phoc phosh gnome-session-binary squeekboard kgx 2>/dev/null || true
sleep 1

rc-service tinydm start
sleep 5

echo "=== NEW PHOC / PHOSH PROCESSES & ENV ==="
PID=$(pidof phoc)
echo "phoc PID: $PID"
tr '\0' '\n' < /proc/$PID/environ | grep -E "FD_MESA_DEBUG|GSK_RENDERER|WLR_" || true
echo "=== TINYDM LOG CHECK ==="
grep -iE "Initializing DRM backend|Phosh ready|CRITICAL|ERROR" /home/moto/.local/state/tinydm.log | tail -n 20