#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="/home/edward/moto-x4-build"
BLD_CHROOT="$BUILD/rootfs-qcom-builder"

cp -f "$WS/scripts/motox4-gnss.c" "$BLD_CHROOT/tmp/motox4-gnss.c"

chroot "$BLD_CHROOT" /bin/sh -c '
set -e
cc -O2 -Wall -Wextra /tmp/motox4-gnss.c -o /tmp/motox4-gnss \
    $(pkg-config --cflags --libs qmi-glib qrtr-glib gio-unix-2.0)
strip /tmp/motox4-gnss
'

cp -f "$BLD_CHROOT/tmp/motox4-gnss" "$WS/build/motox4-gnss"
ls -lh "$WS/build/motox4-gnss"
