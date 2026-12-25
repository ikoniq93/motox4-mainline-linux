#!/usr/bin/env bash
set -euo pipefail

echo "=== 1. Diff official config-postmarketos-qcom-sdm660.aarch64 vs our .config ==="
PMOS_CFG="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4/build/pmos_sdm660.config"
grep -E '^CONFIG_' "$PMOS_CFG" | sort > /tmp/pmos_set.txt
grep -E '^CONFIG_' /home/edward/moto-x4-build/linux/.config | sort > /tmp/our_set.txt
echo "--- In postmarketOS config (=y) but NOT =y in ours ---"
grep '=y$' /tmp/pmos_set.txt | comm -23 - <(grep '=y$' /tmp/our_set.txt) | head -n 80

echo "=== 2. Check ABL strings right AFTER 'Verity mode is set to %s' in /tmp/abl_fv.bin ==="
python3 - <<'PY'
data = open("/tmp/abl_fv.bin", "rb").read()
for needle in [b"Verity mode is set to", b"Decompressing kernel image", b"Dtb header can get corrupted", b"Shutting Down UEFI Boot Services"]:
    idx = data.find(needle)
    print(f"Needle {needle!r} at {hex(idx) if idx != -1 else 'NOT FOUND'}")
    if idx != -1:
        import re
        chunk = data[max(0, idx-300):min(len(data), idx+600)]
        for s in re.findall(b"[ -~]{4,}", chunk):
            print("  ", s.decode("ascii", "ignore"))
PY
