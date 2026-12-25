#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="$HOME/moto-x4-build"
FW_SRC="$WS/device-dump/firmware_mnt_image"
FW_DST="$WS/firmware/qcom/sdm630/motorola/payton"

rm -rf "$BUILD/firmware-zst"
mkdir -p "$BUILD" \
    "$FW_DST" \
    "$WS/firmware/ath10k/WCN3990/hw1.0" \
    "$WS/firmware/qca" \
    "$BUILD/firmware-zst/qcom/sdm630/motorola/payton" \
    "$BUILD/firmware-zst/ath10k/WCN3990/hw1.0" \
    "$BUILD/firmware-zst/qca"

echo "[1/3] Decompiling downstream-payton.dtb -> downstream-payton.dts..."
dtc -f -q -I dtb -O dts -o "$WS/device-dump/downstream-payton.dts" "$WS/device-dump/downstream-payton.dtb"
echo "Decompiled lines: $(wc -l < "$WS/device-dump/downstream-payton.dts")"

echo "[2/3] Verifying squashed Motorola-signed .mbn firmware..."
"$BUILD/pil-squasher/pil-squasher" "$FW_DST/a508_zap.mbn" "$FW_SRC/a508_zap.mdt"
"$BUILD/pil-squasher/pil-squasher" "$FW_DST/adsp.mbn" "$FW_SRC/adsp.mdt"
"$BUILD/pil-squasher/pil-squasher" "$FW_DST/modem.mbn" "$FW_SRC/modem.mdt"
"$BUILD/pil-squasher/pil-squasher" "$FW_DST/venus.mbn" "$FW_SRC/venus.mdt"
cp -f "$FW_SRC/mba.mbn" "$FW_SRC/wlanmdsp.mbn" "$FW_DST/"
cp -f "$FW_SRC"/*.jsn "$FW_DST/" 2>/dev/null || true
find "$WS/device-dump/vendor_dsp" -name "*.jsn" -exec cp -f {} "$FW_DST/" \; 2>/dev/null || true
cp -f "$FW_SRC/bdwlan.bin" "$WS/firmware/ath10k/WCN3990/hw1.0/board.bin"
cp -f "$WS/device-dump/bt_firmware_image/"* "$WS/firmware/qca/"

echo "[3/3] Compressing firmware with zstd (CONFIG_FW_LOADER_COMPRESS_ZSTD=y)..."
for f in "$FW_DST"/*; do
    bn=$(basename "$f")
    case "$bn" in
        *.jsn) cp -f "$f" "$BUILD/firmware-zst/qcom/sdm630/motorola/payton/$bn" ;;
        *) zstd -19 -T0 -f -q "$f" -o "$BUILD/firmware-zst/qcom/sdm630/motorola/payton/$bn.zst" ;;
    esac
done
zstd -19 -T0 -f -q "$WS/firmware/ath10k/WCN3990/hw1.0/board.bin" \
    -o "$BUILD/firmware-zst/ath10k/WCN3990/hw1.0/board.bin.zst"
for f in "$WS/firmware/qca/"*; do
    zstd -19 -T0 -f -q "$f" -o "$BUILD/firmware-zst/qca/$(basename "$f").zst"
done

echo "=== Compressed Firmware Summary ==="
ls -lh "$BUILD/firmware-zst/qcom/sdm630/motorola/payton"
du -sh "$BUILD/firmware-zst"
