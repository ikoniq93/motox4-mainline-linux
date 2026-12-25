#!/usr/bin/env bash
set -euo pipefail

WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BUILD="/home/edward/moto-x4-build"
LINUX="$BUILD/linux"
MODSTAGE="$BUILD/modstage-cpufreq"
ROOT_INITRD="$BUILD/rootfs-bulletproof"

cd "$LINUX"

# 1. Add 7.3.6 compat fixes locally to drivers/pmdomain/qcom/{cpr-common.h,cprh.c}
python3 - <<'PY'
from pathlib import Path
p = Path("drivers/pmdomain/qcom/cpr-common.h")
t = p.read_text()
shim = (
    "\n#ifndef devm_kzalloc_objs\n"
    "#define devm_kzalloc_objs(dev, P, count) \\\n"
    "\t((typeof(&(P)))devm_kcalloc((dev), (count), sizeof(P), GFP_KERNEL))\n"
    "#endif\n"
)
if "devm_kzalloc_objs" not in t:
    anchor = "#include <linux/pm_opp.h>\n"
    t = t.replace(anchor, anchor + shim, 1)
    p.write_text(t)
    print("Injected devm_kzalloc_objs shim into cpr-common.h")

p2 = Path("drivers/pmdomain/qcom/cprh.c")
t2 = p2.read_text()
old_sig = (
    "static int cpr_pd_attach_dev(struct generic_pm_domain *domain,\n"
    "\t\t\t     struct device *dev,\n"
    "\t\t\t     const struct of_phandle_args *genpdspec)"
)
new_sig = (
    "static int cpr_pd_attach_dev(struct generic_pm_domain *domain,\n"
    "\t\t\t     struct device *dev)"
)
if old_sig in t2:
    t2 = t2.replace(old_sig, new_sig)
    p2.write_text(t2)
    print("Adapted cpr_pd_attach_dev signature to 7.3.6 genpd API")
PY

# 3. Compile kernel, DTB, and modules
make -j12 ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- Image.gz qcom/sdm630-motorola-payton-boe.dtb modules
KREL=$(make -s ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- kernelrelease)
echo "Built kernel release: $KREL"

# 4. Install stripped modules to staging dir and create tarball for persistent microSD rootfs
rm -rf "$MODSTAGE"
mkdir -p "$MODSTAGE"
make -j12 ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- INSTALL_MOD_STRIP=1 INSTALL_MOD_PATH="$MODSTAGE" modules_install
rm -f "$MODSTAGE/lib/modules/$KREL/build" "$MODSTAGE/lib/modules/$KREL/source"
tar -C "$MODSTAGE" -czf "$BUILD/modules-cpufreq.tar.gz" "lib/modules/$KREL"
ls -lh "$BUILD/modules-cpufreq.tar.gz"

# 5. Refresh matching trimmed modules in rootfs-bulletproof so initramfs vermagic matches
OLD_MOD_DIR=$(ls -d "$ROOT_INITRD/lib/modules/"* | head -n1)
NEW_MOD_DIR="$ROOT_INITRD/lib/modules/$KREL"
if [ -d "$OLD_MOD_DIR" ]; then
    REL_FILES=$(cd "$OLD_MOD_DIR" && find kernel -type f)
    rm -rf "$ROOT_INITRD/lib/modules/"*
    mkdir -p "$NEW_MOD_DIR"
    for f in $REL_FILES; do
        if [ -f "$MODSTAGE/lib/modules/$KREL/$f" ]; then
            mkdir -p "$NEW_MOD_DIR/$(dirname "$f")"
            cp -a "$MODSTAGE/lib/modules/$KREL/$f" "$NEW_MOD_DIR/$f"
        fi
    done
    cp -a "$MODSTAGE/lib/modules/$KREL"/modules.* "$NEW_MOD_DIR/"
fi

# 6. Build Image.gz-dtb and pack persistent switch_root boot.img (< 30 MiB)
cat "$LINUX/arch/arm64/boot/Image.gz" \
    "$LINUX/arch/arm64/boot/dts/qcom/sdm630-motorola-payton-boe.dtb" \
    > "$WS/build/Image.gz-dtb"

bash "$WS/scripts/21-build-switchroot-bootimg.sh"
sha256sum "$WS/build/motox4-linux7.3-persistent-boot.img"
