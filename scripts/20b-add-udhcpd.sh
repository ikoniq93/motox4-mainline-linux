#!/usr/bin/env bash
set -euo pipefail
PROOT="/home/edward/moto-x4-build/rootfs-persistent"
WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
ls -lh "$PROOT/usr/sbin/udhcpd"
tar --numeric-owner -czf "$WS/build/motox4-persistent-rootfs.tar.gz" -C "$PROOT" .
ls -lh "$WS/build/motox4-persistent-rootfs.tar.gz"
