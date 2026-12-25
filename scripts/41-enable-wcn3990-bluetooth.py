#!/usr/bin/env python3
"""
Enable Qualcomm WCN3990 Bluetooth (&blsp2_uart1) in sdm630-motorola-payton.dtsi,
save patches/0008-arm64-dts-qcom-payton-enable-bluetooth.patch, recompile
sdm630-motorola-payton-boe.dtb, and repack motox4-linux7.3-persistent-boot.img.
"""
import subprocess
from pathlib import Path

linux_dir = Path("/home/edward/moto-x4-build/linux")
win_root = Path("/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4")
patches_dir = win_root / "patches"
build_dir = win_root / "build"

dtsi = linux_dir / "arch/arm64/boot/dts/qcom/sdm630-motorola-payton.dtsi"

# Reset only sdm630-motorola-payton.dtsi to HEAD, then re-apply 0004 (venus) cleanly before adding bluetooth
subprocess.run(["git", "checkout", "--", str(dtsi)], cwd=linux_dir, check=True)
txt = dtsi.read_text()

# Re-apply &venus from patch 0004 if not already in HEAD
if "&venus {" not in txt:
    txt = txt.rstrip() + """

&venus {
\tfirmware-name = "qcom/sdm630/motorola/payton/venus.mbn";
\tstatus = "okay";
};
"""

# 0. Add serial1 = &blsp2_uart1 to aliases so msm_serial does not fall back to
#    atomic_inc_return(&msm_uart_next_id) - 1 == 0 and collide with serial0 (&blsp1_uart2)!
target_alias = """\taliases {
\t\tserial0 = &blsp1_uart2;
\t};"""

replacement_alias = """\taliases {
\t\tserial0 = &blsp1_uart2;
\t\tserial1 = &blsp2_uart1;
\t};"""

assert target_alias in txt, "aliases block not found"
txt = txt.replace(target_alias, replacement_alias, 1)

# 1. Add &blsp2_uart1 with qcom,wcn3990-bt right after &blsp1_uart2
target_uart = """&blsp1_uart2 {
\tstatus = "okay";
};"""

replacement_uart = """&blsp1_uart2 {
\tstatus = "okay";
};

&blsp2_uart1 {
\tstatus = "okay";

\tbluetooth {
\t\tcompatible = "qcom,wcn3990-bt";

\t\tvddio-supply = <&vreg_l13a_1p8>;
\t\tvddxo-supply = <&vreg_l9a_1p8>;
\t\tvddrf-supply = <&vreg_l6a_1p3>;
\t\tvddch0-supply = <&vreg_l19a_3p3>;
\t\tmax-speed = <3200000>;
\t};
};"""

assert target_uart in txt, "&blsp1_uart2 block not found"
txt = txt.replace(target_uart, replacement_uart, 1)

# 2. Add regulator-allow-set-load to l6, l9, l19 and define always-on l13 (shared with LPDDR4)
target_regs = """\t\tvreg_l6a_1p3: l6 {
\t\t\tregulator-min-microvolt = <1200000>;
\t\t\tregulator-max-microvolt = <1370000>;
\t\t};

\t\tvreg_l8a_1p8: l8 {
\t\t\tregulator-min-microvolt = <1750000>;
\t\t\tregulator-max-microvolt = <1900000>;
\t\t\tregulator-allow-set-load;
\t\t};

\t\tvreg_l9a_1p8: l9 {
\t\t\tregulator-min-microvolt = <1750000>;
\t\t\tregulator-max-microvolt = <1900000>;
\t\t};

\t\tvreg_l10a_1p8: l10 {
\t\t\tregulator-min-microvolt = <1780000>;
\t\t\tregulator-max-microvolt = <1950000>;
\t\t\tregulator-allow-set-load;
\t\t};

\t\tvreg_l11a_1p8: l11 {
\t\t\tregulator-min-microvolt = <1780000>;
\t\t\tregulator-max-microvolt = <1950000>;
\t\t};

\t\tvreg_l19a_3p3: l19 {
\t\t\tregulator-min-microvolt = <3200000>;
\t\t\tregulator-max-microvolt = <3400000>;
\t\t};"""

replacement_regs = """\t\tvreg_l6a_1p3: l6 {
\t\t\tregulator-min-microvolt = <1200000>;
\t\t\tregulator-max-microvolt = <1370000>;
\t\t\tregulator-allow-set-load;
\t\t};

\t\tvreg_l8a_1p8: l8 {
\t\t\tregulator-min-microvolt = <1750000>;
\t\t\tregulator-max-microvolt = <1900000>;
\t\t\tregulator-allow-set-load;
\t\t};

\t\tvreg_l9a_1p8: l9 {
\t\t\tregulator-min-microvolt = <1750000>;
\t\t\tregulator-max-microvolt = <1900000>;
\t\t\tregulator-allow-set-load;
\t\t};

\t\tvreg_l10a_1p8: l10 {
\t\t\tregulator-min-microvolt = <1780000>;
\t\t\tregulator-max-microvolt = <1950000>;
\t\t\tregulator-allow-set-load;
\t\t};

\t\tvreg_l11a_1p8: l11 {
\t\t\tregulator-min-microvolt = <1780000>;
\t\t\tregulator-max-microvolt = <1950000>;
\t\t};

\t\t/* Shared with LPDDR4 memory: must never be disabled */
\t\tvreg_l13a_1p8: l13 {
\t\t\tregulator-min-microvolt = <1780000>;
\t\t\tregulator-max-microvolt = <1950000>;
\t\t\tregulator-boot-on;
\t\t\tregulator-always-on;
\t\t};

\t\tvreg_l19a_3p3: l19 {
\t\t\tregulator-min-microvolt = <3200000>;
\t\t\tregulator-max-microvolt = <3400000>;
\t\t\tregulator-allow-set-load;
\t\t};"""

assert target_regs in txt, "regulators-1 block not found"
txt = txt.replace(target_regs, replacement_regs, 1)
dtsi.write_text(txt)

# Generate patch 0008 (excluding the &venus hunk from 0004)
# Create a clean diff just for bluetooth by diffing before/after bluetooth
before_bt = txt.replace(replacement_alias, target_alias, 1).replace(replacement_uart, target_uart, 1).replace(replacement_regs, target_regs, 1)
tmp_before = Path("/tmp/payton_before_bt.dtsi")
tmp_after = Path("/tmp/payton_after_bt.dtsi")
tmp_before.write_text(before_bt)
tmp_after.write_text(txt)
diff_proc = subprocess.run(
    ["git", "diff", "--no-index", str(tmp_before), str(tmp_after)],
    capture_output=True, text=True,
)
diff_bt = (
    diff_proc.stdout
    .replace("a/tmp/payton_before_bt.dtsi", "a/arch/arm64/boot/dts/qcom/sdm630-motorola-payton.dtsi")
    .replace("b/tmp/payton_after_bt.dtsi", "b/arch/arm64/boot/dts/qcom/sdm630-motorola-payton.dtsi")
)

patch_0008 = patches_dir / "0008-arm64-dts-qcom-payton-enable-bluetooth.patch"
patch_0008.write_text(
    """From: Mainline Moto X4 Port <motox4@mainline.local>
Subject: [PATCH] arm64: dts: qcom: sdm630-motorola-payton: Enable WCN3990 Bluetooth

Enable the Qualcomm WCN3990 Bluetooth HCI UART node on blsp2_uart1
(0x0c1af000) at 3.2 Mbps on the Motorola Moto X4 (payton).

Wire vddio (pm660_l13, marked boot-on/always-on as it is shared with
LPDDR4), vddxo (pm660_l9), vddrf (pm660_l6), and vddch0 (pm660_l19),
and allow dynamic load requests on l6, l9, and l19 so hci_qca can
request Normal Power Mode during RF operation.
---
""" + diff_bt
)
print(f"Wrote {patch_0008.name} ({patch_0008.stat().st_size} bytes)")

# Compile DTB only (Image.gz #10 unchanged!)
subprocess.run(
    ["make", "-j12", "ARCH=arm64", "CROSS_COMPILE=aarch64-linux-gnu-", "qcom/sdm630-motorola-payton-boe.dtb"],
    cwd=linux_dir,
    check=True,
)

img_gz = (linux_dir / "arch/arm64/boot/Image.gz").read_bytes()
dtb = (linux_dir / "arch/arm64/boot/dts/qcom/sdm630-motorola-payton-boe.dtb").read_bytes()
(build_dir / "Image.gz-dtb").write_bytes(img_gz + dtb)
print(f"Updated Image.gz-dtb ({len(img_gz)} + {len(dtb)} = {len(img_gz) + len(dtb)} bytes)")

subprocess.run(["bash", str(win_root / "scripts/21-build-switchroot-bootimg.sh")], check=True)
print("REPACKED motox4-linux7.3-persistent-boot.img WITH WCN3990 BLUETOOTH ENABLED!")
