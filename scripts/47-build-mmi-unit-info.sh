#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
KDIR="/home/edward/moto-x4-build/linux"
MDIR="/tmp/mmi-unit-info-build"

rm -rf "$MDIR"
mkdir -p "$MDIR"
cp "$WS/scripts/mmi-unit-info/mmi_unit_info.c" "$MDIR/"
cp "$WS/scripts/mmi-unit-info/Makefile" "$MDIR/"

make -C "$KDIR" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- olddefconfig modules_prepare
make -C "$KDIR" M="$MDIR" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- modules
cp -f "$MDIR/mmi_unit_info.ko" "$WS/build/mmi_unit_info.ko"
ls -lh "$WS/build/mmi_unit_info.ko"
modinfo "$WS/build/mmi_unit_info.ko"
