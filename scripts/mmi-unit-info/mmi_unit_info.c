// SPDX-License-Identifier: GPL-2.0-only
/*
 * Motorola Mobility SMEM Unit Info driver for Mainline Linux
 *
 * Populates Qualcomm SMEM item SMEM_ID_VENDOR0 (134) with Motorola's
 * struct mmi_unit_info v3 record from /chosen Device Tree properties and
 * bootloader androidboot.* parameters. Required by Motorola Hexagon MPSS
 * firmware (mot_model.c / mot_d_hob_crypto.c / rfcommon_core.c) to identify
 * the hardware model & radio SKU (e.g. payton + NA -> rfc_sdr660_payton_na_*)
 * and derive the Dynamic HOB (dhob.bin) RF calibration key.
 */

#include <linux/errno.h>
#include <linux/init.h>
#include <linux/kernel.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/slab.h>
#include <linux/soc/qcom/smem.h>
#include <linux/string.h>
#include <linux/types.h>

#define SMEM_ID_VENDOR0			134
#define SMEM_KERNEL_RESERVE_SIZE	1024
#define MMI_UNIT_INFO_VER		3

#define BARCODE_MAX_LEN			65
#define MACHINE_MAX_LEN			33
#define CARRIER_MAX_LEN			65
#define BASEBAND_MAX_LEN		97
#define DEVICE_MAX_LEN			33
#define RADIO_MAX_LEN			33

struct mmi_unit_info {
	u32 version;
	u32 system_rev;
	u32 system_serial_low;
	u32 system_serial_high;
	char machine[MACHINE_MAX_LEN];
	char barcode[BARCODE_MAX_LEN];
	char carrier[CARRIER_MAX_LEN];
	char baseband[BASEBAND_MAX_LEN];
	char device[DEVICE_MAX_LEN];
	u32 radio;
	u32 powerup_reason;
	char radio_str[RADIO_MAX_LEN];
};

static void parse_bootarg(const char *cmdline, const char *key,
			  char *dst, size_t dst_len)
{
	size_t klen = strlen(key);
	const char *p = cmdline;

	while (p && *p) {
		while (*p == ' ')
			p++;
		if (!*p)
			break;
		if (strncmp(p, key, klen) == 0) {
			const char *val = p + klen;
			const char *end = strchr(val, ' ');
			size_t vlen = end ? (size_t)(end - val) : strlen(val);

			if (vlen >= dst_len)
				vlen = dst_len - 1;
			memcpy(dst, val, vlen);
			dst[vlen] = '\0';
			return;
		}
		p = strchr(p, ' ');
	}
}

static int __init mmi_unit_info_init(void)
{
	struct mmi_unit_info *mui_copy, *mui;
	struct device_node *chosen;
	const char *bootargs = NULL;
	const char *dt_baseband = NULL;
	char pu_str[32] = "";
	size_t mui_size = 0;
	int ret;

	BUILD_BUG_ON(sizeof(struct mmi_unit_info) > SMEM_KERNEL_RESERVE_SIZE);

	mui_copy = kzalloc(SMEM_KERNEL_RESERVE_SIZE, GFP_KERNEL);
	if (!mui_copy)
		return -ENOMEM;

	mui_copy->version = MMI_UNIT_INFO_VER;

	chosen = of_find_node_by_path("/chosen");
	if (chosen) {
		of_property_read_u32(chosen, "linux,hwrev",
				     &mui_copy->system_rev);
		of_property_read_u32(chosen, "linux,seriallow",
				     &mui_copy->system_serial_low);
		of_property_read_u32(chosen, "linux,serialhigh",
				     &mui_copy->system_serial_high);
		of_property_read_u32(chosen, "mmi,powerup_reason",
				     &mui_copy->powerup_reason);
		if (of_property_read_string(chosen, "mmi,baseband",
					    &dt_baseband) == 0 && dt_baseband)
			strscpy(mui_copy->baseband, dt_baseband,
				BASEBAND_MAX_LEN);
		of_property_read_string(chosen, "bootargs", &bootargs);
	}

	if (bootargs) {
		parse_bootarg(bootargs, "androidboot.serialno=",
			      mui_copy->barcode, BARCODE_MAX_LEN);
		parse_bootarg(bootargs, "androidboot.carrier=",
			      mui_copy->carrier, CARRIER_MAX_LEN);
		parse_bootarg(bootargs, "androidboot.device=",
			      mui_copy->device, DEVICE_MAX_LEN);
		parse_bootarg(bootargs, "androidboot.radio=",
			      mui_copy->radio_str, RADIO_MAX_LEN);
		if (!mui_copy->baseband[0])
			parse_bootarg(bootargs, "androidboot.baseband=",
				      mui_copy->baseband, BASEBAND_MAX_LEN);
		if (!mui_copy->powerup_reason) {
			parse_bootarg(bootargs, "androidboot.powerup_reason=",
				      pu_str, sizeof(pu_str));
			if (pu_str[0] &&
			    kstrtouint(pu_str, 0, &mui_copy->powerup_reason))
				mui_copy->powerup_reason = 0;
		}
	}

	of_node_put(chosen);

	if (mui_copy->radio_str[0]) {
		if (kstrtouint(mui_copy->radio_str, 16, &mui_copy->radio) < 0)
			mui_copy->radio = 0;
	}

	ret = qcom_smem_alloc(QCOM_SMEM_HOST_ANY, SMEM_ID_VENDOR0,
			      SMEM_KERNEL_RESERVE_SIZE);
	if (ret < 0 && ret != -EEXIST) {
		pr_err("mmi_unit_info: qcom_smem_alloc(%u) failed: %d\n",
		       SMEM_ID_VENDOR0, ret);
		kfree(mui_copy);
		return ret;
	}

	mui = qcom_smem_get(QCOM_SMEM_HOST_ANY, SMEM_ID_VENDOR0, &mui_size);
	if (IS_ERR(mui)) {
		ret = PTR_ERR(mui);
		pr_err("mmi_unit_info: qcom_smem_get(%u) failed: %d\n",
		       SMEM_ID_VENDOR0, ret);
		kfree(mui_copy);
		return ret;
	}

	if (mui_size < sizeof(*mui)) {
		pr_err("mmi_unit_info: SMEM buffer too small (%zu < %zu)\n",
		       mui_size, sizeof(*mui));
		kfree(mui_copy);
		return -EINVAL;
	}

	memcpy(mui, mui_copy, min_t(size_t, mui_size, SMEM_KERNEL_RESERVE_SIZE));

	pr_info("mmi_unit_info: populated SMEM_ID_VENDOR0 (%zu B): ver=0x%02x device='%s' radio=0x%x radio_str='%s' rev=0x%04x carrier='%s' baseband='%s' barcode_len=%zu pu=0x%08x\n",
		mui_size, mui_copy->version, mui_copy->device,
		mui_copy->radio, mui_copy->radio_str, mui_copy->system_rev,
		mui_copy->carrier, mui_copy->baseband,
		strlen(mui_copy->barcode), mui_copy->powerup_reason);

	kfree(mui_copy);
	return 0;
}

static void __exit mmi_unit_info_exit(void)
{
}

module_init(mmi_unit_info_init);
module_exit(mmi_unit_info_exit);

MODULE_DESCRIPTION("Motorola SMEM Unit Info provider for Hexagon MPSS");
MODULE_LICENSE("GPL");
