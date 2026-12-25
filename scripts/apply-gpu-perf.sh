#!/bin/sh
set -eu

cat > /etc/profile.d/90-adreno-a508-fixes.sh << 'EOF'
# Adreno 508 (FD508) stability & performance environment:
# - FD_MESA_DEBUG=gmem avoids Freedreno SYSMEM (BYPASS) scrambled FBO rendering
#   while keeping hardware GMEM scissor culling and 2D CP_BLIT active.
# - GSK_RENDERER=cairo renders GTK4 apps cleanly while Phoc/Phosh stay on GLES.
# - allow_rgb10_configs=false keeps EGL surfaces on 8-bit RGB888.
export FD_MESA_DEBUG=gmem
export GSK_RENDERER=cairo
export allow_rgb10_configs=false
EOF
chmod 644 /etc/profile.d/90-adreno-a508-fixes.sh

cat > /etc/local.d/20-gpu-performance.start << 'EOF'
#!/bin/sh
# Keep Adreno 508 above 19.2 MHz XO idle clock (370 MHz floor, 700 MHz ceiling)
# and sample devfreq every 16 ms (1 frame @ 60 Hz) instead of 50 ms so UI
# animations boost to 700 MHz on the very first frame.
for g in /sys/class/devfreq/*gpu*; do
    [ -f "$g/min_freq" ] && echo 370000000 > "$g/min_freq" 2>/dev/null || true
    [ -f "$g/max_freq" ] && echo 700000000 > "$g/max_freq" 2>/dev/null || true
    [ -f "$g/polling_interval" ] && echo 16 > "$g/polling_interval" 2>/dev/null || true
done
EOF
chmod +x /etc/local.d/20-gpu-performance.start
sh /etc/local.d/20-gpu-performance.start
