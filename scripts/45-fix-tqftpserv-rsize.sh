#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="/home/edward/moto-x4-build"
BLD_CHROOT="$BUILD/rootfs-qcom-builder"
TFTP_SRC="$BLD_CHROOT/tmp/src/tqftpserv"

git -C "$TFTP_SRC" checkout -- tqftpserv.c 2>/dev/null || true

python3 - "$TFTP_SRC/tqftpserv.c" <<'PY'
import sys

p = sys.argv[1]
with open(p, "r", encoding="utf-8") as f:
    s = f.read()

old_rrq = """\t} else {
\t\ttftp_send_data(client, 1, 0, 0);
\t}"""

new_rrq = """\t} else {
\t\tssize_t sent = tftp_send_data(client, 1, 0, 0);
\t\tif (sent >= 4 && (size_t)(sent - 4) < blksize)
\t\t\tclient->block = 1;
\t}"""

old_reader = """\t/* We've sent enough data for rsize already */
\tif (last * client->blksize > client->rsize)
\t\treturn 0;

\tfor (block = last; block < last + client->wsize; block++) {
\t\tsize_t offset = client->seek + block * client->blksize;
\t\tsize_t response_size = 0;
\t\t/* Check if need to limit response size based for requested rsize */
\t\tif ((block + 1) * client->blksize > client->rsize)
\t\t\tresponse_size = client->rsize % client->blksize;

\t\tn = tftp_send_data(client, block + 1,
\t\t\t\t   offset, response_size);
\t\tif (n < 0) {
\t\t\tlog_err("Sent block %d failed: %zd\\n", block + 1, n);
\t\t\tbreak;
\t\t}
\t\tlog_debug("Sent block %d of %zd to %d:%d\\n", block + 1, n, sq.sq_node, sq.sq_port);
\t\tif (n == 0)
\t\t\tbreak;
\t\t/* We've sent enough data for rsize already */
\t\tif ((block + 1) * client->blksize > client->rsize)
\t\t\tbreak;
\t}"""

new_reader = """\t/* Close once the final EOF / rsize-bounded block has been ACKed */
\tif (client->block && last >= client->block)
\t\treturn 0;
\tif (client->rsize && last * client->blksize >= client->rsize)
\t\treturn 0;

\tfor (block = last; block < last + client->wsize; block++) {
\t\tsize_t offset = client->seek + block * client->blksize;
\t\tsize_t response_size = 0;
\t\t/* Check if need to limit response size based for requested rsize */
\t\tif (client->rsize && (block + 1) * client->blksize > client->rsize)
\t\t\tresponse_size = client->rsize % client->blksize;

\t\tn = tftp_send_data(client, block + 1,
\t\t\t\t   offset, response_size);
\t\tif (n < 0) {
\t\t\tlog_err("Sent block %d failed: %zd\\n", block + 1, n);
\t\t\tbreak;
\t\t}
\t\tlog_debug("Sent block %d of %zd to %d:%d\\n", block + 1, n, sq.sq_node, sq.sq_port);
\t\tif ((size_t)(n - 4) < client->blksize ||
\t\t    (client->rsize && (block + 1) * client->blksize >= client->rsize)) {
\t\t\tclient->block = block + 1;
\t\t\tbreak;
\t\t}
\t}"""

assert old_rrq in s, "old_rrq not found"
assert old_reader in s, "old_reader not found"
s = s.replace(old_rrq, new_rrq, 1).replace(old_reader, new_reader, 1)

if "setvbuf(stdout" not in s:
    s = s.replace("int main(int argc, char **argv)\n{\n",
                  "int main(int argc, char **argv)\n{\n\tsetvbuf(stdout, NULL, _IOLBF, 0);\n\tsetvbuf(stderr, NULL, _IOLBF, 0);\n", 1)

with open(p, "w", encoding="utf-8") as f:
    f.write(s)
print("Patched tqftpserv.c cleanly!")
PY

chroot "$BLD_CHROOT" /bin/sh -c '
set -e
cd /tmp/src/tqftpserv
[ -d build ] || meson setup build --prefix=/usr
ninja -C build
ninja -C build install
'

cp -f "$BLD_CHROOT/usr/bin/tqftpserv" "$WS/build/tqftpserv"
ls -lh "$WS/build/tqftpserv"
