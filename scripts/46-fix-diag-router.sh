#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="/home/edward/moto-x4-build"
BLD_CHROOT="$BUILD/rootfs-qcom-builder"
DIAG_SRC="$BLD_CHROOT/tmp/src/diag"

python3 - "$DIAG_SRC/router/peripheral-qrtr.c" "$DIAG_SRC/router/masks.c" "$DIAG_SRC/router/peripheral.c" <<'PY'
import sys

p1, p2, p3 = sys.argv[1], sys.argv[2], sys.argv[3]

with open(p1, "r", encoding="utf-8") as f:
    s1 = f.read()
old1 = '\t\tif (ret < 0)\n\t\t\terr(1, "failed to connect to %d:%d", cmdsq.sq_node, cmdsq.sq_port);'
new1 = '\t\tif (ret < 0) {\n\t\t\twarn("failed to connect to %d:%d", cmdsq.sq_node, cmdsq.sq_port);\n\t\t\tbreak;\n\t\t}'
if new1 not in s1:
    assert old1 in s1, "old1 not found in peripheral-qrtr.c"
    with open(p1, "w", encoding="utf-8") as f:
        f.write(s1.replace(old1, new1, 1))

with open(p2, "r", encoding="utf-8") as f:
    s2 = f.read()
old2 = "\t\tmemset(msg_item->ptr , mask , msg_item->range_tools * sizeof(mask));"
new2 = "\t\tfor (uint32_t j = 0; j < msg_item->range_tools; j++)\n\t\t\tmsg_item->ptr[j] = mask;"
if new2 not in s2:
    assert old2 in s2, "old2 not found in masks.c"
    with open(p2, "w", encoding="utf-8") as f:
        f.write(s2.replace(old2, new2, 1))

with open(p3, "r", encoding="utf-8") as f:
    s3 = f.read()
old3 = "\t\tdiag_cntl_send_msg_mask(peripheral, range);"
new3 = "\t\tif (range)\n\t\t\tdiag_cntl_send_msg_mask(peripheral, range);\n\t\telse\n\t\t\tdiag_cntl_send_masks(peripheral);"
if new3 not in s3:
    assert old3 in s3, "old3 not found in peripheral.c"
    with open(p3, "w", encoding="utf-8") as f:
        f.write(s3.replace(old3, new3, 1))

print("Patched diag-router (peripheral-qrtr.c, masks.c, peripheral.c) cleanly!")
PY

chroot "$BLD_CHROOT" /bin/sh -c '
set -e
cd /tmp/src/diag
make -j4
make prefix=/usr install
'

cp -f "$BLD_CHROOT/usr/bin/diag-router" "$WS/build/diag-router"
ls -lh "$WS/build/diag-router"
