#!/bin/sh
# Robust DNG -> sRGB JPEG postprocessor for Megapixels on Motorola Moto X4 (payton).
set -eu

if [ "$#" -ne 3 ]; then
    echo "Usage: $0 [burst-dir] [target-name] [save-dng]" >&2
    exit 2
fi

BURST_DIR="$1"
TARGET_NAME="$2"
SAVE_DNG="$3"
OUT_JPG="${TARGET_NAME}.jpg"
TMP_JPG="${TARGET_NAME}.tmp.jpg"
DONE_OK=0

cleanup() {
    rm -f "$TMP_JPG"
    rm -rf "$BURST_DIR"
    # Guarantee a non-empty line on stdout even on unexpected exit so upstream
    # Megapixels post_process_finished() never underflows stdout[--end] at end==0.
    if [ "$DONE_OK" -eq 0 ]; then
        echo "$OUT_JPG"
    fi
}
trap cleanup EXIT

MAIN_DNG="$BURST_DIR/1.dng"
if [ ! -f "$MAIN_DNG" ]; then
    MAIN_DNG="$BURST_DIR/0.dng"
fi

if [ "$SAVE_DNG" = "1" ] && [ -f "$MAIN_DNG" ]; then
    cp "$MAIN_DNG" "${TARGET_NAME}.dng"
fi

# Fast LibRaw PPG demosaic (-w AsShotNeutral AWB, +M embedded matrix, sRGB PPM) -> NEON cjpeg
dcraw_emu -w +M -H 0 -o 1 -q 2 "$MAIN_DNG"
cjpeg -quality 91 -optimize "${MAIN_DNG}.ppm" > "$TMP_JPG"

if command -v exiftool >/dev/null 2>&1; then
    exiftool -q -q -tagsFromFile "$MAIN_DNG" \
        -Orientation=1 -n -Software="Megapixels" \
        -overwrite_original "$TMP_JPG" || true
fi

mv -f "$TMP_JPG" "$OUT_JPG"
DONE_OK=1
echo "$OUT_JPG"
