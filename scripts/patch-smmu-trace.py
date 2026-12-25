from pathlib import Path
import subprocess

kdir = Path("/home/edward/moto-x4-build/linux")

# Restore vanilla payton.dtsi and arm-smmu files first, then re-apply visual console + SMMU trace
subprocess.check_call([
    "git", "-C", str(kdir), "checkout", "--",
    "arch/arm64/boot/dts/qcom/sdm630-motorola-payton.dtsi",
    "drivers/iommu/arm/arm-smmu/arm-smmu.c",
    "drivers/iommu/arm/arm-smmu/arm-smmu-qcom.c",
])
subprocess.check_call(["python3", "/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4/scripts/patch-visual-console.py"])

# 1. Expose global motofb_trace_fmt(const char *fmt, ...) in init/main.c
main_c = (kdir / "init/main.c").read_text()
trace_fn = """
void motofb_trace_fmt(const char *fmt, ...)
{
	char buf[72];
	va_list args;
	int i, len;

	if (!motofb_base)
		return;
	va_start(args, fmt);
	len = vscnprintf(buf, sizeof(buf), fmt, args);
	va_end(args);
	for (i = 0; i < MOTOFB_COLS; i++) {
		char ch = (i < len) ? buf[i] : ' ';
		motofb_draw_glyph_at(i * MOTOFB_CW, 100, ch, 0xffffff00U, 0xff440022U);
	}
}
EXPORT_SYMBOL(motofb_trace_fmt);
"""
target_m = "/* Lockless in-place status banner at y=100..131 (IRQs stay ENABLED, ~15us per call!) */\n"
assert target_m in main_c
main_c = main_c.replace(target_m, trace_fn + "\n" + target_m, 1)
(kdir / "init/main.c").write_text(main_c)

# 2. Instrument arm-smmu.c
smmu_c = (kdir / "drivers/iommu/arm/arm-smmu/arm-smmu.c").read_text()
decl = "extern void motofb_trace_fmt(const char *fmt, ...);\n"
smmu_c = decl + smmu_c

t1 = "\terr = clk_bulk_prepare_enable(smmu->num_clks, smmu->clks);\n\tif (err)\n\t\treturn err;\n"
p1 = t1 + '\tmotofb_trace_fmt("SMMU %s: cfg_probe (clks=%d)", dev_name(dev), smmu->num_clks);\n'
assert t1 in smmu_c
smmu_c = smmu_c.replace(t1, p1, 1)

t2 = "\tarm_smmu_device_reset(smmu);\n\tarm_smmu_test_smr_masks(smmu);\n"
p2 = (
    '\tmotofb_trace_fmt("SMMU %s: device_reset (ncb=%d)", dev_name(dev), smmu->num_context_banks);\n'
    "\tarm_smmu_device_reset(smmu);\n"
    '\tmotofb_trace_fmt("SMMU %s: test_smr_masks (nmg=%d)", dev_name(dev), smmu->num_mapping_groups);\n'
    "\tarm_smmu_test_smr_masks(smmu);\n"
    '\tmotofb_trace_fmt("SMMU %s: PROBE OK!", dev_name(dev));\n'
)
assert t2 in smmu_c
smmu_c = smmu_c.replace(t2, p2, 1)

# Also trace inside arm_smmu_device_reset CB loop!
t3 = "\tfor (i = 0; i < smmu->num_context_banks; ++i) {\n"
p3 = t3 + '\t\tmotofb_trace_fmt("SMMU %s: reset CB %d/%d", dev_name(smmu->dev), i, smmu->num_context_banks);\n'
assert t3 in smmu_c
smmu_c = smmu_c.replace(t3, p3, 1)

t4 = "\tarm_smmu_gr0_write(smmu, ARM_SMMU_GR0_sCR0, reg);\n"
p4 = '\tmotofb_trace_fmt("SMMU %s: write sCR0=0x%x", dev_name(smmu->dev), reg);\n' + t4
assert t4 in smmu_c
smmu_c = smmu_c.replace(t4, p4, 1)

(kdir / "drivers/iommu/arm/arm-smmu/arm-smmu.c").write_text(smmu_c)

# 3. Instrument arm-smmu-qcom.c
qcom_c = (kdir / "drivers/iommu/arm/arm-smmu/arm-smmu-qcom.c").read_text()
qcom_c = decl + qcom_c

tq1 = "\tarm_smmu_gr0_write(smmu, last_s2cr, reg);\n"
pq1 = '\tmotofb_trace_fmt("QSMMU %s: probe S2CR(0x%x) ncb=%d nmg=%d", dev_name(smmu->dev), last_s2cr, smmu->num_context_banks, smmu->num_mapping_groups);\n' + tq1
assert tq1 in qcom_c
qcom_c = qcom_c.replace(tq1, pq1, 1)

tq2 = "\t\tarm_smmu_cb_write(smmu, qsmmu->bypass_cbndx, ARM_SMMU_CB_SCTLR, 0);\n"
pq2 = '\t\tmotofb_trace_fmt("QSMMU %s: bypass_cb=%d write SCTLR", dev_name(smmu->dev), qsmmu->bypass_cbndx);\n' + tq2
assert tq2 in qcom_c
qcom_c = qcom_c.replace(tq2, pq2, 1)

(kdir / "drivers/iommu/arm/arm-smmu/arm-smmu-qcom.c").write_text(qcom_c)
print("Instrumented arm-smmu.c and arm-smmu-qcom.c with per-register banner trace!")
