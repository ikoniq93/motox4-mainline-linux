#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="/home/edward/moto-x4-build"
BLD_CHROOT="$BUILD/rootfs-qcom-builder"
RMTFS_SRC="$BLD_CHROOT/tmp/src/rmtfs"

python3 - "$RMTFS_SRC/storage.c" "$RMTFS_SRC/rmtfs.c" <<'PY'
import sys

storage_p, rmtfs_p = sys.argv[1], sys.argv[2]

with open(storage_p, "r", encoding="utf-8") as f:
    s = f.read()

target = '\t{ "/boot/modem_fsg", "modem_fsg", "fsg" },\n'
addition = (
    '\t/* Motorola OEM FSG partitions */\n'
    '\t{ "/boot/modem_fsg_oem_1", "modem_fsg_oem_1", "fsg_oem_1" },\n'
    '\t{ "/boot/modem_fsg_oem_2", "modem_fsg_oem_2", "fsg_oem_2" },\n'
)
if "modem_fsg_oem_1" not in s:
    assert target in s, "Could not find /boot/modem_fsg entry in storage.c"
    s = s.replace(target, target + addition, 1)
    with open(storage_p, "w", encoding="utf-8") as f:
        f.write(s)

with open(rmtfs_p, "r", encoding="utf-8") as f:
    r = f.read()

# Fix upstream linux-msm/rmtfs inverted pointer check in rmtfs_get_dev_error():
# `if (rmtfd)` erroneously returned QMI_RMTFS_ERR_INTERNAL on valid open handles
# and dereferenced NULL on invalid caller_ids.
bug = "\trmtfd = storage_get(pkt->node, req.caller_id);\n\tif (rmtfd) {\n"
fix = "\trmtfd = storage_get(pkt->node, req.caller_id);\n\tif (!rmtfd) {\n"
if bug in r:
    r = r.replace(bug, fix, 1)
    print("Fixed inverted if (!rmtfd) in rmtfs_get_dev_error()!")

# Make stdout line-buffered so -v logs flush immediately to /var/log/rmtfs.log
if "setvbuf(stdout" not in r:
    r = r.replace("int main(int argc, char **argv)\n{\n",
                  "int main(int argc, char **argv)\n{\n\tsetvbuf(stdout, NULL, _IOLBF, 0);\n\tsetvbuf(stderr, NULL, _IOLBF, 0);\n", 1)

with open(rmtfs_p, "w", encoding="utf-8") as f:
    f.write(r)
PY

chroot "$BLD_CHROOT" /bin/sh -c '
set -e
cd /tmp/src/rmtfs
make clean >/dev/null 2>&1 || true
make prefix=/usr
make prefix=/usr install
'

cp -f "$BLD_CHROOT/usr/bin/rmtfs" "$WS/build/rmtfs"
ls -lh "$WS/build/rmtfs"
