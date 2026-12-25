#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="/home/edward/moto-x4-build"
ROOT_NEW="$BUILD/rootfs-bulletproof"

mkdir -p "$ROOT_NEW/newroot"

python3 - <<'PY'
from pathlib import Path

init_p = Path("/home/edward/moto-x4-build/rootfs-bulletproof/init")
text = init_p.read_text()

old_exec = '        exec switch_root /newroot /sbin/init'
sync_and_exec = '''        KREL="$(uname -r)"
        if [ -d "/lib/modules/$KREL" ] && ! cmp -s "/lib/modules/$KREL/modules.builtin.modinfo" "/newroot/lib/modules/$KREL/modules.builtin.modinfo" 2>/dev/null; then
            log "Kernel modules changed for $KREL — syncing boot modules into persistent rootfs..."
            mkdir -p "/newroot/lib/modules/$KREL"
            cp -af "/lib/modules/$KREL/"* "/newroot/lib/modules/$KREL/" 2>/dev/null || true
            chroot /newroot /sbin/depmod -a "$KREL" 2>/dev/null || true
            sync
        fi
        exec switch_root /newroot /sbin/init'''

if 'modules.builtin.modinfo' not in text:
    assert old_exec in text, "exec switch_root line not found"
    text = text.replace(old_exec, sync_and_exec, 1)
    init_p.write_text(text)
    print("Added automatic boot-module vermagic sync before switch_root!")
else:
    print("Automatic boot-module vermagic sync already present in /init")
PY

chmod 0755 "$ROOT_NEW/init"

(cd "$ROOT_NEW" && find . -print0 | cpio --null -o -H newc | zstd -19 -T0 -f -o "$WS/build/initramfs-bulletproof.cpio.zst")

mkbootimg \
    --kernel "$WS/build/Image.gz-dtb" \
    --ramdisk "$WS/build/initramfs-bulletproof.cpio.zst" \
    --cmdline "rw loglevel=7" \
    --base 0x00000000 \
    --kernel_offset 0x00008000 \
    --ramdisk_offset 0x01000000 \
    --tags_offset 0x00000100 \
    --pagesize 4096 \
    --os_version 15.0.0 \
    --os_patch_level 2025-02 \
    --header_version 0 \
    -o "$WS/build/motox4-linux7.3-persistent-boot.img"

BYTES=$(stat -c%s "$WS/build/motox4-linux7.3-persistent-boot.img")
echo "motox4-linux7.3-persistent-boot.img size: $BYTES bytes (payton boot_a 30000 KiB limit: 30720000)"
if [ "$BYTES" -gt 30720000 ]; then
    echo "ERROR: Exceeds 30720000 bytes (boot_a partition limit)!"
    exit 1
fi
ls -lh "$WS/build/motox4-linux7.3-persistent-boot.img"
sha256sum "$WS/build/motox4-linux7.3-persistent-boot.img"
