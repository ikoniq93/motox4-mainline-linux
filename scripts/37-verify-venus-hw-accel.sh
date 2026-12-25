#!/bin/sh
set -e

echo "=== 1. RELOAD PATCHED VENUS MODULES ==="
if [ -e /sys/bus/platform/drivers/qcom-venus/cc00000.video-codec ]; then
    echo cc00000.video-codec > /sys/bus/platform/drivers/qcom-venus/unbind
fi
modprobe -r venus_enc venus_dec venus_core 2>/dev/null || true
depmod -a "$(uname -r)"
dmesg -C
modprobe venus_core
modprobe venus_dec
modprobe venus_enc
sleep 1
v4l2-ctl --list-devices

# Locate encoder and decoder device nodes dynamically
ENC_DEV=$(v4l2-ctl --list-devices | awk '/Qualcomm Venus video encoder/{getline; gsub(/^[ \t]+/, ""); print; exit}')
DEC_DEV=$(v4l2-ctl --list-devices | awk '/Qualcomm Venus video decoder/{getline; gsub(/^[ \t]+/, ""); print; exit}')
echo "ENC_DEV=$ENC_DEV  DEC_DEV=$DEC_DEV"

echo ""
echo "=== 2. HARDWARE H.264 1080p60 ENCODE BENCHMARK (VENUS VENC) ==="
rm -f /tmp/venus_h264_1080p60.mp4 /tmp/venus_hevc_1080p60.mp4 /tmp/venus_vp9_1080p30.webm
t0=$(awk '{print $1}' /proc/uptime)
timeout 15 gst-launch-1.0 -q -e \
    videotestsrc num-buffers=120 pattern=ball ! \
    video/x-raw,width=1920,height=1080,framerate=60/1 ! videoconvert ! \
    v4l2h264enc extra-controls="controls,video_bitrate=8000000;" ! \
    h264parse ! mp4mux ! filesink location=/tmp/venus_h264_1080p60.mp4
t1=$(awk '{print $1}' /proc/uptime)
awk -v t0="$t0" -v t1="$t1" 'BEGIN { dt=t1-t0; printf("H.264 1080p60 HW Encode (120 frames): %.3f s (%.1f FPS)\n", dt, 120.0/dt) }'
ls -lh /tmp/venus_h264_1080p60.mp4

echo ""
echo "=== 3. HARDWARE HEVC / H.265 1080p60 ENCODE BENCHMARK (VENUS VENC) ==="
t0=$(awk '{print $1}' /proc/uptime)
timeout 15 gst-launch-1.0 -q -e \
    videotestsrc num-buffers=120 pattern=smpte ! \
    video/x-raw,width=1920,height=1080,framerate=60/1 ! videoconvert ! \
    v4l2h265enc extra-controls="controls,video_bitrate=6000000;" ! \
    h265parse ! mp4mux ! filesink location=/tmp/venus_hevc_1080p60.mp4
t1=$(awk '{print $1}' /proc/uptime)
awk -v t0="$t0" -v t1="$t1" 'BEGIN { dt=t1-t0; printf("HEVC  1080p60 HW Encode (120 frames): %.3f s (%.1f FPS)\n", dt, 120.0/dt) }'
ls -lh /tmp/venus_hevc_1080p60.mp4

echo ""
echo "=== 4. FFMPEG h264_v4l2m2m & hevc_v4l2m2m HARDWARE ENCODE TEST ==="
timeout 15 ffmpeg -hide_banner -loglevel warning -y \
    -f lavfi -i testsrc=duration=2:size=1280x720:rate=60 -pix_fmt nv12 \
    -c:v h264_v4l2m2m -b:v 4M /tmp/ffmpeg_h264_720p60.mp4
ls -lh /tmp/ffmpeg_h264_720p60.mp4

echo ""
echo "=== 5. HARDWARE H.264 & HEVC 1080p60 DECODE BENCHMARKS (VENUS VDEC) ==="
t0=$(awk '{print $1}' /proc/uptime)
timeout 15 gst-launch-1.0 -q \
    filesrc location=/tmp/venus_h264_1080p60.mp4 ! qtdemux ! h264parse ! \
    v4l2h264dec ! fakesink sync=false
t1=$(awk '{print $1}' /proc/uptime)
awk -v t0="$t0" -v t1="$t1" 'BEGIN { dt=t1-t0; printf("GStreamer v4l2h264dec 1080p60 HW Decode (120 frames): %.3f s (%.1f FPS)\n", dt, 120.0/dt) }'

t0=$(awk '{print $1}' /proc/uptime)
timeout 15 gst-launch-1.0 -q \
    filesrc location=/tmp/venus_hevc_1080p60.mp4 ! qtdemux ! h265parse ! \
    v4l2h265dec ! fakesink sync=false
t1=$(awk '{print $1}' /proc/uptime)
awk -v t0="$t0" -v t1="$t1" 'BEGIN { dt=t1-t0; printf("GStreamer v4l2h265dec 1080p60 HW Decode (120 frames): %.3f s (%.1f FPS)\n", dt, 120.0/dt) }'

echo ""
echo "=== 6. HARDWARE VP9 1080p DECODE BENCHMARK (VENUS VDEC) ==="
timeout 20 ffmpeg -hide_banner -loglevel error -y \
    -f lavfi -i testsrc=duration=2:size=1920x1080:rate=30 -pix_fmt yuv420p \
    -c:v libvpx-vp9 -b:v 3M -deadline realtime -cpu-used 8 /tmp/venus_vp9_1080p30.webm
t0=$(awk '{print $1}' /proc/uptime)
timeout 15 gst-launch-1.0 -q \
    filesrc location=/tmp/venus_vp9_1080p30.webm ! matroskademux ! vp9parse ! \
    v4l2vp9dec ! fakesink sync=false
t1=$(awk '{print $1}' /proc/uptime)
awk -v t0="$t0" -v t1="$t1" 'BEGIN { dt=t1-t0; printf("GStreamer v4l2vp9dec  1080p30 HW Decode ( 60 frames): %.3f s (%.1f FPS)\n", dt, 60.0/dt) }'

echo ""
echo "=== 7. STAGE SAMPLE 1080p60 VIDEOS IN /home/moto/Videos FOR PHOSH CLAPPER/MPV ==="
mkdir -p /home/moto/Videos
cp -f /tmp/venus_h264_1080p60.mp4 /home/moto/Videos/sample_1080p60_h264.mp4
cp -f /tmp/venus_hevc_1080p60.mp4 /home/moto/Videos/sample_1080p60_hevc.mp4
chown -R moto:moto /home/moto/Videos
rm -f /tmp/venus_h264_1080p60.mp4 /tmp/venus_hevc_1080p60.mp4 /tmp/venus_vp9_1080p30.webm /tmp/ffmpeg_h264_720p60.mp4

echo ""
echo "=== 8. DMESG AUDIT (MUST BE ZERO ERRORS!) ==="
dmesg
