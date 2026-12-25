set -e
cat > /etc/profile.d/90-adreno-a508-fixes.sh <<'EOF'
# Adreno 508 (fd5): use GTK4's hardware OpenGL ES renderer (avoids NGL shader bug while keeping full GPU acceleration)
export GSK_RENDERER=gl
EOF
chmod 0644 /etc/profile.d/90-adreno-a508-fixes.sh

cat > /etc/local.d/20-gpu-performance.start <<'EOF'
#!/bin/sh
# Prevent simple_ondemand from parking Adreno 508 at 19.2 MHz XO crystal clock during interactive Wayland UI
for g in /sys/class/devfreq/*gpu*; do
    [ -f "$g/min_freq" ] && echo 370000000 > "$g/min_freq" 2>/dev/null || true
done
EOF
chmod 0755 /etc/local.d/20-gpu-performance.start
sync
reboot