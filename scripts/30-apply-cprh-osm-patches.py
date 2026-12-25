#!/usr/bin/env python3
import mailbox
import os
import subprocess
import sys

LINUX_DIR = "/home/edward/moto-x4-build/linux"
SAW_MBOX = "/home/edward/moto-x4-build/saw-fixes/t.mbox"
CPRH_PATCH_DIR = "/home/edward/moto-x4-build/cprh-v16/patches"

def run(cmd, check=True):
    print(f"+ {' '.join(cmd)}")
    r = subprocess.run(cmd, cwd=LINUX_DIR, text=True, capture_output=True)
    if r.stdout:
        print(r.stdout.rstrip())
    if r.stderr:
        print(r.stderr.rstrip())
    if check and r.returncode != 0:
        sys.exit(r.returncode)
    return r

# Reset cleanly to motox4-base and recreate motox4-cpufreq
run(["git", "am", "--abort"], check=False)
run(["git", "reset", "--hard"], check=False)
run(["git", "clean", "-fd"], check=False)
run(["git", "checkout", "motox4-base"])
run(["git", "branch", "-D", "motox4-cpufreq"], check=False)
run(["git", "checkout", "-b", "motox4-cpufreq"])

# Add devm_kzalloc_objs compatibility macro to include/linux/device.h if not yet in 7.3.6
dev_h = os.path.join(LINUX_DIR, "include/linux/device.h")
with open(dev_h, "r") as f:
    dev_h_txt = f.read()

if "devm_kzalloc_objs" not in dev_h_txt:
    shim = (
        "\n#ifndef devm_kzalloc_objs\n"
        "#define devm_kzalloc_objs(dev, P, count) \\\n"
        "\t((typeof(&(P)))devm_kcalloc((dev), (count), sizeof(P), GFP_KERNEL))\n"
        "#endif\n"
    )
    # Insert right after devm_kcalloc
    target = "static inline void *devm_kcalloc(struct device *dev,"
    idx = dev_h_txt.find(target)
    end_fn = dev_h_txt.find("}\n", idx) + 2
    dev_h_txt = dev_h_txt[:end_fn] + shim + dev_h_txt[end_fn:]
    with open(dev_h, "w") as f:
        f.write(dev_h_txt)

# Align the 3 upstream 7.4-rc1 lines in drivers/pmdomain/qcom/cpr.c that patch 19 deletes
cpr_c = os.path.join(LINUX_DIR, "drivers/pmdomain/qcom/cpr.c")
with open(cpr_c, "r") as f:
    cpr_txt = f.read()

cpr_txt = cpr_txt.replace(
    "\ttemp = f_diff * (uV_high - uV_low);",
    "\ttemp = (u64)f_diff * (uV_high - uV_low);",
)
cpr_txt = cpr_txt.replace(
    "\ttemp_limit = f_diff * fdata->max_volt_scale;",
    "\ttemp_limit = (u64)f_diff * fdata->max_volt_scale;",
)
cpr_txt = cpr_txt.replace(
    "\tfuses = devm_kcalloc(drv->dev, desc->num_fuse_corners,\n"
    "\t\t\t     sizeof(struct cpr_fuse),\n"
    "\t\t\t     GFP_KERNEL);",
    "\tfuses = devm_kzalloc_objs(drv->dev, struct cpr_fuse,\n"
    "\t\t\t\t  desc->num_fuse_corners);",
)
with open(cpr_c, "w") as f:
    f.write(cpr_txt)

run(["git", "add", "include/linux/device.h", "drivers/pmdomain/qcom/cpr.c"])
run(["git", "commit", "-m", "compat: add 7.4-rc1 devm_kzalloc_objs helper and cpr.c pre-split context"])

# Apply SAW fixes 1..3
saw_dir = "/home/edward/moto-x4-build/saw-fixes/patches"
for k in (1, 2, 3):
    run(["git", "am", os.path.join(saw_dir, f"saw-{k:02d}.eml")])

# Apply CPRh + OSM + SDM630 DT + cooling maps patches from v16
cprh_nums = [
    5, 6,           # regulator core fixes
    11,             # qcom_smem_get_soc_version()
    14,             # pmdomain core required-opps drop fix
    15,             # dt-bindings cprh
    18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33,  # cpr-common & cprh
    47, 48, 49, 50, 51,  # qcom-cpufreq-hw & qcom-cpufreq-osm & cpufreq-dt blocklist
    67, 68, 69,     # sdm630 L2 SAWs, sdm630 CPU frequency scaling, sdm630 CPU cooling maps
]

for n in cprh_nums:
    p = os.path.join(CPRH_PATCH_DIR, f"{n:04d}.eml")
    r = run(["git", "am", "--exclude=MAINTAINERS", "--exclude=arch/arm64/boot/dts/qcom/sdm660.dtsi", p], check=False)
    if r.returncode != 0:
        print(f"FAILED on patch {n:02d}/70! Inspecting reject:")
        subprocess.run(
            ["git", "apply", "--reject", "--whitespace=nowarn", p],
            cwd=LINUX_DIR,
        )
        sys.exit(1)

print("\nALL 34 PATCHES APPLIED CLEANLY!")
run(["git", "log", "--oneline", "motox4-base..HEAD"])
