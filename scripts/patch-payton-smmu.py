from pathlib import Path
import subprocess

kdir = Path("/home/edward/moto-x4-build/linux")
dtsi_path = kdir / "arch/arm64/boot/dts/qcom/sdm630-motorola-payton.dtsi"
subprocess.check_call(["git", "-C", str(kdir), "checkout", "--", str(dtsi_path)])

txt = dtsi_path.read_text()

smmu_fix = """
&anoc2_smmu {
	clocks = <&rpmcc RPM_SMD_AGGR2_NOC_CLK>;
	clock-names = "aggr2";
};

&lpass_smmu {
	status = "disabled";
};

&mmss_smmu {
	power-domains = <&mmcc BIMC_SMMU_GDSC>;
	clocks = <&mmcc MNOC_AHB_CLK>,
		 <&rpmcc RPM_SMD_MMSSNOC_AXI_CLK>,
		 <&mmcc BIMC_SMMU_AHB_CLK>,
		 <&mmcc BIMC_SMMU_AXI_CLK>;
	clock-names = "iface-mm", "axi-mm", "iface-smmu", "bus-smmu";
};
"""

txt = txt + smmu_fix
dtsi_path.write_text(txt)
print("Patched sdm630-motorola-payton.dtsi with missing SMMU clocks and BIMC_SMMU_GDSC!")
