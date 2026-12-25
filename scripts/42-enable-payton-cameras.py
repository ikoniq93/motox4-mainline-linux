#!/usr/bin/env python3
"""
Enable all 3 Motorola Moto X4 (payton) cameras on Mainline Linux 7.3.6:
  - Rear Primary (12 MP Dual-Pixel f/2.0): Samsung S5K2L7SA (CCI0 @ 0x2d, CSIPHY1 -> CSID1)
  - Rear Ultrawide (8 MP 120 deg f/2.2):   Samsung S5K4H8   (CCI1 @ 0x2d, CSIPHY0 -> CSID0)
  - Front Selfie (16 MP f/2.0):            Samsung S5K3P8SP (CCI1 @ 0x10, CSIPHY2 -> CSID2)

Generates:
  - drivers/media/i2c/s5k2l7.c
  - drivers/media/i2c/s5k4h8.c
  - drivers/media/i2c/s5k3p8sp.c
  - patches/0009-arm64-dts-qcom-payton-enable-cameras.patch
  - patches/0010-media-i2c-add-samsung-s5k2l7-s5k4h8-s5k3p8sp-drivers.patch
and compiles DTB + modules + repacks build/motox4-linux7.3-persistent-boot.img.
"""
import struct
import subprocess
from pathlib import Path

linux_dir = Path("/home/edward/moto-x4-build/linux")
rootfs_initrd = Path("/home/edward/moto-x4-build/rootfs-bulletproof")
win_root = Path("/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4")
patches_dir = win_root / "patches"
build_dir = win_root / "build"
mod_out = build_dir / "modules-out"
mod_out.mkdir(parents=True, exist_ok=True)
scr_dir = win_root / "vendor-blobs"

# ==============================================================================
# 1. Extract bit-exact register tables & mode timings from vendor .so libraries
# ==============================================================================
SPECS = [
    {
        "drv": "s5k2l7",
        "UPPER": "S5K2L7",
        "desc": "Samsung S5K2L7 12MP Dual-Pixel image sensor driver",
        "compat": "samsung,s5k2l7",
        "so": "libmmcamera_mot_s5k2l7sa.so",
        "chip_id": 0x20C7,
        "stream_on_reg": "CCI_REG8(0x0100)",
        "stream_on_val": "0x01",
        "stream_off_reg": "CCI_REG8(0x0100)",
        "supplies": ["afvdd", "vdda", "vddd", "vddio"],
        "reset_before_mclk": True,
        "vcm_addr": 0x0C,
    },
    {
        "drv": "s5k4h8",
        "UPPER": "S5K4H8",
        "desc": "Samsung S5K4H8 8MP image sensor driver",
        "compat": "samsung,s5k4h8",
        "so": "libmmcamera_s5k4h8_aux.so",
        "chip_id": 0x4088,
        "stream_on_reg": "CCI_REG16(0x0100)",
        "stream_on_val": "0x0100",
        "stream_off_reg": "CCI_REG16(0x0100)",
        "supplies": ["vdda", "vddd", "vddio"],
        "reset_before_mclk": False,
    },
    {
        "drv": "s5k3p8sp",
        "UPPER": "S5K3P8SP",
        "desc": "Samsung S5K3P8SP 16MP image sensor driver",
        "compat": "samsung,s5k3p8sp",
        "so": "libmmcamera_mot_s5k3p8sp.so",
        "chip_id": 0x3108,
        "pre_stream_reg": "CCI_REG16(0x31a4)",
        "pre_stream_val": "0x0102",
        "stream_on_reg": "CCI_REG16(0x0100)",
        "stream_on_val": "0x0100",
        "stream_off_reg": "CCI_REG16(0x0100)",
        "supplies": ["vdda", "vddd", "vddio"],
        "reset_before_mclk": False,
    },
]


def parse_reg_block(d: bytes, base: int):
    """Return list of (addr, val, delay, data_type) for a 3000-entry reg block."""
    _, addr_t, data_t, _ = struct.unpack_from("<IIII", d, base + 0x5DC0)
    assert addr_t == 2 and data_t in (1, 2), f"Unexpected trailer at 0x{base:x}: {addr_t}, {data_t}"
    entries = []
    for i in range(3000):
        ra, rd, dl = struct.unpack_from("<HHI", d, base + i * 8)
        if ra == 0:
            break
        entries.append((ra, rd, dl, data_t))
    return entries


def generate_driver_c(spec: dict) -> str:
    d = (scr_dir / spec["so"]).read_bytes()[0x3008:]
    _, _, _, _, _ = struct.unpack_from("<5I", d, 32)
    id_reg, chip_id, _ = struct.unpack_from("<HHH", d, 48)
    assert id_reg == 0x0000 and chip_id == spec["chip_id"]

    n_init = struct.unpack_from("<I", d, 0x0562B8)[0]
    init_entries = []
    for k in range(n_init):
        init_entries.extend(parse_reg_block(d, 0x004158 + k * 0x5DD0))

    # Split init_entries around any SW_RESET (0x6010 == 0x0001) or non-zero delay so
    # cci_multi_reg_write pauses properly across sensor microcontroller reset!
    init_segments = []
    cur_seg = []
    for ra, rd, dl, dt in init_entries:
        cur_seg.append((ra, rd, dt))
        if dl > 0 or (ra == 0x6010 and rd == 0x0001):
            delay_us = 5000 if (ra == 0x6010 or dl < 50) else max(dl, 5000)
            init_segments.append((cur_seg, delay_us))
            cur_seg = []
    if cur_seg:
        init_segments.append((cur_seg, 0))

    n_res = struct.unpack_from("<I", d, 0x0A841C)[0]
    modes = []
    link_freqs = []
    seen_wh = set()
    for m in range(n_res):
        off = 0x0A8420 + m * 0x70
        w, h, llp, fll = struct.unpack_from("<4H", d, off)
        if (w, h) in seen_wh:
            # Skip duplicate-dimension modes (e.g. s5k2l7 2016x1136@120 after @60)
            # since v4l2_find_nearest_size() selects by width x height.
            continue
        seen_wh.add((w, h))
        vt_clk, op_clk = struct.unpack_from("<2I", d, off + 8)
        _, max_fps = struct.unpack_from("<dd", d, off + 24)
        regs = parse_reg_block(d, 0x0562BC + m * 0x5DD0)
        if spec["drv"] == "s5k3p8sp":
            rdict = {ra: rd for ra, rd, _, _ in regs}
            if 0x030c in rdict and 0x030e in rdict and rdict[0x030c] > 0:
                # Mode 1 (2304x1728) sets PLL multiplier 0x030e=0x72 (684 MHz),
                # overriding the stale 366 MHz value in vendor metadata.
                lf = (24_000_000 // rdict[0x030c]) * rdict[0x030e]
                op_clk = (lf * 8) // 10
        else:
            # 4-lane RAW10 DDR D-PHY link_freq = op_clk * 10 / 8
            lf = (op_clk * 10) // 8
        if lf not in link_freqs:
            link_freqs.append(lf)
        lf_idx = link_freqs.index(lf)
        modes.append({
            "idx": m, "w": w, "h": h, "hts": llp, "vts": fll,
            "vt_clk": vt_clk, "op_clk": op_clk, "fps": int(round(max_fps)),
            "lf": lf, "lf_idx": lf_idx, "regs": regs,
        })

    drv = spec["drv"]
    UP = spec["UPPER"]

    lines = [
        "// SPDX-License-Identifier: GPL-2.0",
        f"/*",
        f" * {spec['desc']}",
        f" *",
        f" * Mainline Linux V4L2 CSI-2 sensor driver for Motorola Moto X4 (payton).",
        f" */",
        "",
        "#include <linux/clk.h>",
        "#include <linux/delay.h>",
        "#include <linux/gpio/consumer.h>",
        "#include <linux/i2c.h>",
        "#include <linux/module.h>",
        "#include <linux/pm_runtime.h>",
        "#include <linux/regulator/consumer.h>",
        "#include <linux/units.h>",
        "#include <media/v4l2-cci.h>",
        "#include <media/v4l2-ctrls.h>",
        "#include <media/v4l2-device.h>",
        "#include <media/v4l2-fwnode.h>",
        "",
        f"#define {UP}_MCLK_FREQ_24MHZ\t\t(24 * HZ_PER_MHZ)",
        f"#define {UP}_DATA_LANES\t\t\t4",
        f"#define {UP}_REG_CHIP_ID\t\t\tCCI_REG16(0x0000)",
        f"#define {UP}_CHIP_ID\t\t\t0x{spec['chip_id']:04x}",
        f"#define {UP}_REG_EXPOSURE\t\tCCI_REG16(0x0202)",
        f"#define {UP}_REG_AGAIN\t\t\tCCI_REG16(0x0204)",
        f"#define {UP}_REG_VTS\t\t\tCCI_REG16(0x0340)",
        f"#define {UP}_REG_TEST_PATTERN\t\tCCI_REG16(0x0600)",
        f"#define {UP}_VTS_MAX\t\t\t0xffff",
        f"#define {UP}_EXPOSURE_MIN\t\t4",
        f"#define {UP}_EXPOSURE_MARGIN\t\t8",
        f"#define {UP}_AGAIN_MIN\t\t\t0x0020",
        f"#define {UP}_AGAIN_MAX\t\t\t0x0200",
        f"#define {UP}_AGAIN_DEFAULT\t\t0x0080",
        "",
        f"#define to_{drv}(_sd)\t\t\tcontainer_of(_sd, struct {drv}, sd)",
        "",
        f"static const s64 {drv}_link_freq_menu[] = {{",
    ]
    for lf in link_freqs:
        lines.append(f"\t{lf}ULL,")
    lines += [
        "};",
        "",
        f"static const char * const {drv}_supply_names[] = {{",
    ]
    for s in spec["supplies"]:
        lines.append(f'\t"{s}",')
    lines += [
        "};",
        f"#define {UP}_NUM_SUPPLIES\tARRAY_SIZE({drv}_supply_names)",
        "",
        f"static const char * const {drv}_test_pattern_menu[] = {{",
        '\t"Disabled",',
        '\t"Solid Color",',
        '\t"Color Bars",',
        '\t"Fade to Grey Color Bars",',
        '\t"PN9",',
        "};",
        "",
        f"struct {drv}_mode {{",
        "\tu32 width;",
        "\tu32 height;",
        "\tu32 hts;",
        "\tu32 vts;",
        "\tu32 link_freq_idx;",
        "\tu64 pixel_rate;",
        "\tconst struct cci_reg_sequence *regs;",
        "\tunsigned int num_regs;",
        "};",
        "",
        f"struct {drv} {{",
        "\tstruct device *dev;",
        "\tstruct regmap *regmap;",
        "\tstruct clk *mclk;",
        "\tstruct gpio_desc *reset_gpio;",
        f"\tstruct regulator_bulk_data supplies[{UP}_NUM_SUPPLIES];",
        "\tstruct v4l2_subdev sd;",
        "\tstruct media_pad pad;",
        "\tstruct v4l2_ctrl_handler ctrl_handler;",
        "\tstruct v4l2_ctrl *link_freq;",
        "\tstruct v4l2_ctrl *pixel_rate;",
        "\tstruct v4l2_ctrl *hblank;",
        "\tstruct v4l2_ctrl *vblank;",
        "\tstruct v4l2_ctrl *exposure;",
    ]
    if "vcm_addr" in spec:
        lines += [
            "\tstruct i2c_client *vcm_client;",
            "\tstruct v4l2_ctrl *focus;",
            "\tu16 vcm_pos;",
            "\tbool vcm_active;",
        ]
    lines += [
        f"\tconst struct {drv}_mode *mode;",
        "};",
        "",
    ]

    # Emit init segments
    for idx, (seg, _) in enumerate(init_segments):
        lines.append(f"static const struct cci_reg_sequence {drv}_init_seg{idx}[] = {{")
        for ra, rd, dt in seg:
            macro = "CCI_REG8" if dt == 1 else "CCI_REG16"
            val_fmt = f"0x{rd & 0xff:02x}" if dt == 1 else f"0x{rd:04x}"
            lines.append(f"\t{{ {macro}(0x{ra:04x}), {val_fmt} }},")
        lines.append("};")
        lines.append("")

    # Emit mode tables
    for m in modes:
        mname = f"{drv}_mode_{m['w']}x{m['h']}_{m['fps']}fps_regs"
        m["c_name"] = mname
        lines.append(f"static const struct cci_reg_sequence {mname}[] = {{")
        for ra, rd, _, dt in m["regs"]:
            macro = "CCI_REG8" if dt == 1 else "CCI_REG16"
            val_fmt = f"0x{rd & 0xff:02x}" if dt == 1 else f"0x{rd:04x}"
            lines.append(f"\t{{ {macro}(0x{ra:04x}), {val_fmt} }},")
        lines.append("};")
        lines.append("")

    lines.append(f"static const struct {drv}_mode {drv}_supported_modes[] = {{")
    for m in modes:
        lines += [
            "\t{",
            f"\t\t.width = {m['w']},",
            f"\t\t.height = {m['h']},",
            f"\t\t.hts = {m['hts']},",
            f"\t\t.vts = {m['vts']},",
            f"\t\t.link_freq_idx = {m['lf_idx']},",
            f"\t\t.pixel_rate = {m['vt_clk']}ULL,",
            f"\t\t.regs = {m['c_name']},",
            f"\t\t.num_regs = ARRAY_SIZE({m['c_name']}),",
            "\t},",
        ]
    lines += ["};", ""]

    # Helper functions: set_ctrl, power_on/off, enable/disable_streams, pad ops, probe
    power_on_seq = (
        """\tgpiod_set_value_cansleep(sensor->reset_gpio, 1);
\tusleep_range(1000, 2000);

\tret = regulator_bulk_enable(""" + UP + """_NUM_SUPPLIES, sensor->supplies);
\tif (ret)
\t\treturn ret;
\tusleep_range(2000, 3000);

\tgpiod_set_value_cansleep(sensor->reset_gpio, 0);
\tusleep_range(1000, 2000);

\tret = clk_set_rate(sensor->mclk, """ + UP + """_MCLK_FREQ_24MHZ);
\tif (ret)
\t\tgoto disable_regulators;

\tret = clk_prepare_enable(sensor->mclk);
\tif (ret)
\t\tgoto disable_regulators;

\tusleep_range(5000, 7000);"""
        if spec["reset_before_mclk"]
        else """\tgpiod_set_value_cansleep(sensor->reset_gpio, 1);
\tusleep_range(1000, 2000);

\tret = regulator_bulk_enable(""" + UP + """_NUM_SUPPLIES, sensor->supplies);
\tif (ret)
\t\treturn ret;
\tusleep_range(2000, 3000);

\tret = clk_set_rate(sensor->mclk, """ + UP + """_MCLK_FREQ_24MHZ);
\tif (ret)
\t\tgoto disable_regulators;

\tret = clk_prepare_enable(sensor->mclk);
\tif (ret)
\t\tgoto disable_regulators;

\tusleep_range(1500, 2500);
\tgpiod_set_value_cansleep(sensor->reset_gpio, 0);
\tusleep_range(5000, 7000);"""
    )

    init_write_calls = []
    for idx, (_, delay_us) in enumerate(init_segments):
        init_write_calls.append(
            f"\tcci_multi_reg_write(sensor->regmap, {drv}_init_seg{idx}, ARRAY_SIZE({drv}_init_seg{idx}), &ret);"
        )
        if delay_us > 0:
            init_write_calls.append("\tif (ret)\n\t\tgoto err_put;")
            init_write_calls.append(f"\tusleep_range({delay_us}, {delay_us + 2000});")
    init_writes_c = "\n".join(init_write_calls)

    has_vcm = "vcm_addr" in spec
    vcm_helpers_c = (
        f"""static int {drv}_vcm_write(struct {drv} *sensor, u8 addr, u16 data, u8 size)
{{
\tu8 buf[3];
\tint ret;

\tif (!sensor->vcm_client)
\t\treturn 0;
\tbuf[0] = addr;
\tif (size == 1) {{
\t\tbuf[1] = data & 0xff;
\t}} else {{
\t\tbuf[1] = (data >> 8) & 0xff;
\t\tbuf[2] = data & 0xff;
\t}}
\tret = i2c_master_send(sensor->vcm_client, (const char *)buf, size + 1);
\treturn (ret == size + 1) ? 0 : (ret < 0 ? ret : -EIO);
}}

static int {drv}_vcm_set_pos(struct {drv} *sensor, u16 target)
{{
\tint cur = sensor->vcm_pos;
\tint tgt = min_t(int, target, 1023);
\tint ret = 0;

\tif (!sensor->vcm_client || !sensor->vcm_active)
\t\treturn 0;

\twhile (cur != tgt) {{
\t\tif (abs(tgt - cur) > 32)
\t\t\tcur += (tgt > cur) ? 32 : -32;
\t\telse
\t\t\tcur = tgt;
\t\tret = {drv}_vcm_write(sensor, 0x00, (u16)(cur << 6), 2);
\t\tif (ret)
\t\t\treturn ret;
\t\tif (cur != tgt)
\t\t\tusleep_range(1000, 1500);
\t}}
\tsensor->vcm_pos = (u16)tgt;
\treturn 0;
}}

"""
        if has_vcm
        else ""
    )
    vcm_ctrl_case_c = (
        f"""\tcase V4L2_CID_FOCUS_ABSOLUTE:
\t\tret = {drv}_vcm_set_pos(sensor, (u16)ctrl->val);
\t\tbreak;\n"""
        if has_vcm
        else ""
    )
    vcm_ctrl_init_c = (
        f"""\tif (sensor->vcm_client)
\t\tsensor->focus = v4l2_ctrl_new_std(hdlr, &{drv}_ctrl_ops,
\t\t\t\t\t\t  V4L2_CID_FOCUS_ABSOLUTE,
\t\t\t\t\t\t  0, 1023, 1, 280);\n"""
        if has_vcm
        else ""
    )
    vcm_load_on_c = "\tif (sensor->vcm_client)\n\t\tregulator_set_load(sensor->supplies[0].consumer, 100000);\n" if has_vcm else ""
    vcm_power_off_c = (
        f"""\tif (sensor->vcm_client && sensor->vcm_active) {{
\t\t{drv}_vcm_set_pos(sensor, 0);
\t\t{drv}_vcm_write(sensor, 0x02, 0x40, 1);
\t\tsensor->vcm_active = false;
\t}}\n"""
        if has_vcm
        else ""
    )
    vcm_load_off_c = "\tif (sensor->vcm_client)\n\t\tregulator_set_load(sensor->supplies[0].consumer, 0);\n" if has_vcm else ""
    vcm_stream_on_c = (
        f"""\tif (sensor->vcm_client && !sensor->vcm_active) {{
\t\t{drv}_vcm_write(sensor, 0x02, 0x00, 1);
\t\tusleep_range(1000, 1500);
\t\tsensor->vcm_pos = 0;
\t\tsensor->vcm_active = true;
\t}}\n"""
        if has_vcm
        else ""
    )
    vcm_unreg_c = "\tif (sensor->vcm_client)\n\t\ti2c_unregister_device(sensor->vcm_client);\n" if has_vcm else ""

    lines.append(f"""{vcm_helpers_c}static int {drv}_set_ctrl(struct v4l2_ctrl *ctrl)
{{
\tstruct {drv} *sensor = container_of(ctrl->handler, struct {drv}, ctrl_handler);
\tconst struct {drv}_mode *mode = sensor->mode;
\ts64 exposure_max;
\tint ret = 0;

\tif (ctrl->id == V4L2_CID_VBLANK) {{
\t\texposure_max = mode->height + ctrl->val - {UP}_EXPOSURE_MARGIN;
\t\t__v4l2_ctrl_modify_range(sensor->exposure, {UP}_EXPOSURE_MIN,
\t\t\t\t\t exposure_max, 1,
\t\t\t\t\t min_t(s64, sensor->exposure->val, exposure_max));
\t}}

\tif (ctrl->id == V4L2_CID_LINK_FREQ ||
\t    ctrl->id == V4L2_CID_PIXEL_RATE ||
\t    ctrl->id == V4L2_CID_HBLANK)
\t\treturn 0;

\tif (pm_runtime_get_if_active(sensor->dev) <= 0)
\t\treturn 0;

\tswitch (ctrl->id) {{
\tcase V4L2_CID_ANALOGUE_GAIN:
\t\tret = cci_write(sensor->regmap, {UP}_REG_AGAIN, ctrl->val, NULL);
\t\tbreak;
\tcase V4L2_CID_EXPOSURE:
\t\tret = cci_write(sensor->regmap, {UP}_REG_EXPOSURE, ctrl->val, NULL);
\t\tbreak;
\tcase V4L2_CID_VBLANK:
\t\tret = cci_write(sensor->regmap, {UP}_REG_VTS, ctrl->val + mode->height, NULL);
\t\tbreak;
\tcase V4L2_CID_TEST_PATTERN:
\t\tret = cci_write(sensor->regmap, {UP}_REG_TEST_PATTERN, ctrl->val, NULL);
\t\tbreak;
{vcm_ctrl_case_c}\tdefault:
\t\tret = -EINVAL;
\t\tbreak;
\t}}

\tpm_runtime_put_autosuspend(sensor->dev);
\treturn ret;
}}

static const struct v4l2_ctrl_ops {drv}_ctrl_ops = {{
\t.s_ctrl = {drv}_set_ctrl,
}};

static int {drv}_init_controls(struct {drv} *sensor)
{{
\tstruct v4l2_ctrl_handler *hdlr = &sensor->ctrl_handler;
\tconst struct {drv}_mode *mode = sensor->mode;
\tstruct v4l2_fwnode_device_properties props;
\ts64 hblank, vblank, exp_max, exp_def;
\tint ret;

\tv4l2_ctrl_handler_init(hdlr, 10);

\tsensor->link_freq = v4l2_ctrl_new_int_menu(hdlr, &{drv}_ctrl_ops,
\t\t\t\t\t\t   V4L2_CID_LINK_FREQ,
\t\t\t\t\t\t   ARRAY_SIZE({drv}_link_freq_menu) - 1,
\t\t\t\t\t\t   mode->link_freq_idx,
\t\t\t\t\t\t   {drv}_link_freq_menu);
\tif (sensor->link_freq)
\t\tsensor->link_freq->flags |= V4L2_CTRL_FLAG_READ_ONLY;

\tsensor->pixel_rate = v4l2_ctrl_new_std(hdlr, &{drv}_ctrl_ops,
\t\t\t\t\t       V4L2_CID_PIXEL_RATE,
\t\t\t\t\t       mode->pixel_rate, mode->pixel_rate,
\t\t\t\t\t       1, mode->pixel_rate);
\tif (sensor->pixel_rate)
\t\tsensor->pixel_rate->flags |= V4L2_CTRL_FLAG_READ_ONLY;

\thblank = mode->hts - mode->width;
\tsensor->hblank = v4l2_ctrl_new_std(hdlr, &{drv}_ctrl_ops, V4L2_CID_HBLANK,
\t\t\t\t\t   hblank, hblank, 1, hblank);
\tif (sensor->hblank)
\t\tsensor->hblank->flags |= V4L2_CTRL_FLAG_READ_ONLY;

\tvblank = mode->vts - mode->height;
\tsensor->vblank = v4l2_ctrl_new_std(hdlr, &{drv}_ctrl_ops, V4L2_CID_VBLANK,
\t\t\t\t\t   vblank, {UP}_VTS_MAX - mode->height, 1, vblank);

\tv4l2_ctrl_new_std(hdlr, &{drv}_ctrl_ops, V4L2_CID_ANALOGUE_GAIN,
\t\t\t  {UP}_AGAIN_MIN, {UP}_AGAIN_MAX, 1, {UP}_AGAIN_DEFAULT);

\texp_max = mode->vts - {UP}_EXPOSURE_MARGIN;
\texp_def = min_t(s64, exp_max, max_t(s64, 512, mode->vts / 2));
\tsensor->exposure = v4l2_ctrl_new_std(hdlr, &{drv}_ctrl_ops, V4L2_CID_EXPOSURE,
\t\t\t\t\t     {UP}_EXPOSURE_MIN, exp_max, 1, exp_def);

\tv4l2_ctrl_new_std_menu_items(hdlr, &{drv}_ctrl_ops, V4L2_CID_TEST_PATTERN,
\t\t\t\t     ARRAY_SIZE({drv}_test_pattern_menu) - 1, 0, 0,
\t\t\t\t     {drv}_test_pattern_menu);

{vcm_ctrl_init_c}\tret = v4l2_fwnode_device_parse(sensor->dev, &props);
\tif (!ret)
\t\tv4l2_ctrl_new_fwnode_properties(hdlr, &{drv}_ctrl_ops, &props);

\tif (hdlr->error) {{
\t\tret = hdlr->error;
\t\tgoto err_free;
\t}}

\tsensor->sd.ctrl_handler = hdlr;
\treturn 0;

err_free:
\tv4l2_ctrl_handler_free(hdlr);
\treturn ret;
}}

static int {drv}_power_on(struct device *dev)
{{
\tstruct v4l2_subdev *sd = dev_get_drvdata(dev);
\tstruct {drv} *sensor = to_{drv}(sd);
\tint ret;

{vcm_load_on_c}{power_on_seq}
{vcm_load_on_c}\treturn 0;

disable_regulators:
\tgpiod_set_value_cansleep(sensor->reset_gpio, 1);
\tregulator_bulk_disable({UP}_NUM_SUPPLIES, sensor->supplies);
\treturn ret;
}}

static int {drv}_power_off(struct device *dev)
{{
\tstruct v4l2_subdev *sd = dev_get_drvdata(dev);
\tstruct {drv} *sensor = to_{drv}(sd);

{vcm_power_off_c}\tgpiod_set_value_cansleep(sensor->reset_gpio, 1);
\tclk_disable_unprepare(sensor->mclk);
\tregulator_bulk_disable({UP}_NUM_SUPPLIES, sensor->supplies);
{vcm_load_off_c}\treturn 0;
}}

static int {drv}_enable_streams(struct v4l2_subdev *sd,
\t\t\t\tstruct v4l2_subdev_state *state, u32 pad,
\t\t\t\tu64 streams_mask)
{{
\tstruct {drv} *sensor = to_{drv}(sd);
\tconst struct {drv}_mode *mode = sensor->mode;
\tint ret = 0;

\tret = pm_runtime_resume_and_get(sensor->dev);
\tif (ret)
\t\treturn ret;

{init_writes_c}
\tcci_multi_reg_write(sensor->regmap, mode->regs, mode->num_regs, &ret);
\tif (ret)
\t\tgoto err_put;

\t/* Program VTS before ctrl_handler_setup so long EXPOSURE > default VTS isn't clamped */
\tret = cci_write(sensor->regmap, {UP}_REG_VTS,
\t\t\tsensor->vblank->val + mode->height, NULL);
\tif (ret)
\t\tgoto err_put;

{vcm_stream_on_c}\tret = __v4l2_ctrl_handler_setup(sensor->sd.ctrl_handler);
\tif (ret)
\t\tgoto err_put;

{f'\tcci_write(sensor->regmap, {spec["pre_stream_reg"]}, {spec["pre_stream_val"]}, &ret);' if "pre_stream_reg" in spec else ""}
\tcci_write(sensor->regmap, {spec['stream_on_reg']}, {spec['stream_on_val']}, &ret);
\tif (ret)
\t\tgoto err_put;

\treturn 0;

err_put:
\tdev_err(sensor->dev, "failed to start streaming: %d\\n", ret);
\tpm_runtime_put_autosuspend(sensor->dev);
\treturn ret;
}}

static int {drv}_disable_streams(struct v4l2_subdev *sd,
\t\t\t\t struct v4l2_subdev_state *state, u32 pad,
\t\t\t\t u64 streams_mask)
{{
\tstruct {drv} *sensor = to_{drv}(sd);
\tint ret = 0;

{f'\tcci_write(sensor->regmap, {spec["pre_stream_reg"]}, {spec["pre_stream_val"]}, &ret);' if "pre_stream_reg" in spec else ""}
\tcci_write(sensor->regmap, {spec['stream_off_reg']}, 0, &ret);
\tif (ret) {{
\t\tdev_err(sensor->dev, "failed to stop streaming: %d\\n", ret);
\t}} else {{
\t\t/* Wait for Samsung ISOCELL FRM_CNT (0x0005) == 0xff (SW_STANDBY) */
\t\tunsigned int tries;
\t\tu64 frm_cnt = 0;

\t\tfor (tries = 0; tries < 60; ++tries) {{
\t\t\tif (cci_read(sensor->regmap, CCI_REG8(0x0005),
\t\t\t\t     &frm_cnt, NULL) ||
\t\t\t    (frm_cnt & 0xff) == 0xff)
\t\t\t\tbreak;
\t\t\tusleep_range(2000, 2500);
\t\t}}
\t\tusleep_range(2000, 3000);
\t}}

\tpm_runtime_put_autosuspend(sensor->dev);
\treturn ret;
}}

static void {drv}_fill_fmt(const struct {drv}_mode *mode,
\t\t\t   struct v4l2_mbus_framefmt *fmt)
{{
\tfmt->code = MEDIA_BUS_FMT_SGRBG10_1X10;
\tfmt->width = mode->width;
\tfmt->height = mode->height;
\tfmt->field = V4L2_FIELD_NONE;
\tfmt->colorspace = V4L2_COLORSPACE_RAW;
\tfmt->ycbcr_enc = V4L2_YCBCR_ENC_DEFAULT;
\tfmt->quantization = V4L2_QUANTIZATION_FULL_RANGE;
\tfmt->xfer_func = V4L2_XFER_FUNC_NONE;
}}

static int {drv}_set_pad_format(struct v4l2_subdev *sd,
\t\t\t\tstruct v4l2_subdev_state *state,
\t\t\t\tstruct v4l2_subdev_format *fmt)
{{
\tstruct {drv} *sensor = to_{drv}(sd);
\tconst struct {drv}_mode *mode;
\ts64 hblank, vblank, exp_max, exp_def;

\tif (fmt->which == V4L2_SUBDEV_FORMAT_ACTIVE &&
\t    v4l2_subdev_is_streaming(sd))
\t\treturn -EBUSY;

\tmode = v4l2_find_nearest_size({drv}_supported_modes,
\t\t\t\t      ARRAY_SIZE({drv}_supported_modes),
\t\t\t\t      width, height,
\t\t\t\t      fmt->format.width, fmt->format.height);

\t{drv}_fill_fmt(mode, &fmt->format);

\tif (fmt->which == V4L2_SUBDEV_FORMAT_ACTIVE && sensor->mode != mode) {{
\t\tsensor->mode = mode;
\t\t__v4l2_ctrl_s_ctrl(sensor->link_freq, mode->link_freq_idx);
\t\t__v4l2_ctrl_modify_range(sensor->pixel_rate, mode->pixel_rate,
\t\t\t\t\t mode->pixel_rate, 1, mode->pixel_rate);
\t\thblank = mode->hts - mode->width;
\t\t__v4l2_ctrl_modify_range(sensor->hblank, hblank, hblank, 1, hblank);
\t\tvblank = mode->vts - mode->height;
\t\t__v4l2_ctrl_modify_range(sensor->vblank, vblank,
\t\t\t\t\t {UP}_VTS_MAX - mode->height, 1, vblank);
\t\t__v4l2_ctrl_s_ctrl(sensor->vblank, vblank);
\t\texp_max = mode->vts - {UP}_EXPOSURE_MARGIN;
\t\texp_def = min_t(s64, exp_max, max_t(s64, 512, mode->vts / 2));
\t\t__v4l2_ctrl_modify_range(sensor->exposure, {UP}_EXPOSURE_MIN,
\t\t\t\t\t exp_max, 1, exp_def);
\t\t__v4l2_ctrl_s_ctrl(sensor->exposure, exp_def);
\t}}

\t*v4l2_subdev_state_get_format(state, 0) = fmt->format;
\treturn 0;
}}

static int {drv}_enum_mbus_code(struct v4l2_subdev *sd,
\t\t\t\tstruct v4l2_subdev_state *state,
\t\t\t\tstruct v4l2_subdev_mbus_code_enum *code)
{{
\tif (code->index > 0)
\t\treturn -EINVAL;
\tcode->code = MEDIA_BUS_FMT_SGRBG10_1X10;
\treturn 0;
}}

static int {drv}_enum_frame_size(struct v4l2_subdev *sd,
\t\t\t\t struct v4l2_subdev_state *state,
\t\t\t\t struct v4l2_subdev_frame_size_enum *fse)
{{
\tif (fse->index >= ARRAY_SIZE({drv}_supported_modes))
\t\treturn -EINVAL;
\tif (fse->code != MEDIA_BUS_FMT_SGRBG10_1X10)
\t\treturn -EINVAL;

\tfse->min_width = {drv}_supported_modes[fse->index].width;
\tfse->max_width = fse->min_width;
\tfse->min_height = {drv}_supported_modes[fse->index].height;
\tfse->max_height = fse->min_height;
\treturn 0;
}}

static int {drv}_init_state(struct v4l2_subdev *sd,
\t\t\t    struct v4l2_subdev_state *state)
{{
\tstruct v4l2_subdev_format fmt = {{
\t\t.which = V4L2_SUBDEV_FORMAT_TRY,
\t\t.pad = 0,
\t\t.format = {{
\t\t\t.width = {drv}_supported_modes[0].width,
\t\t\t.height = {drv}_supported_modes[0].height,
\t\t}},
\t}};

\treturn {drv}_set_pad_format(sd, state, &fmt);
}}

static const struct v4l2_subdev_video_ops {drv}_video_ops = {{
\t.s_stream = v4l2_subdev_s_stream_helper,
}};

static const struct v4l2_subdev_pad_ops {drv}_pad_ops = {{
\t.set_fmt = {drv}_set_pad_format,
\t.get_fmt = v4l2_subdev_get_fmt,
\t.enum_mbus_code = {drv}_enum_mbus_code,
\t.enum_frame_size = {drv}_enum_frame_size,
\t.enable_streams = {drv}_enable_streams,
\t.disable_streams = {drv}_disable_streams,
}};

static const struct v4l2_subdev_ops {drv}_subdev_ops = {{
\t.video = &{drv}_video_ops,
\t.pad = &{drv}_pad_ops,
}};

static const struct v4l2_subdev_internal_ops {drv}_internal_ops = {{
\t.init_state = {drv}_init_state,
}};

static const struct media_entity_operations {drv}_entity_ops = {{
\t.link_validate = v4l2_subdev_link_validate,
}};

static int {drv}_identify_sensor(struct {drv} *sensor)
{{
\tu64 val = 0;
\tint ret;

\tret = cci_read(sensor->regmap, {UP}_REG_CHIP_ID, &val, NULL);
\tif (ret)
\t\treturn dev_err_probe(sensor->dev, ret, "failed to read chip ID\\n");

\tif (val != {UP}_CHIP_ID) {{
\t\tdev_err(sensor->dev, "chip ID mismatch: expected 0x%04x, got 0x%04llx\\n",
\t\t\t{UP}_CHIP_ID, val);
\t\treturn -ENODEV;
\t}}

\tdev_info(sensor->dev, "detected {UP} camera sensor (chip ID 0x%04llx)\\n", val);
\treturn 0;
}}

static int {drv}_probe(struct i2c_client *client)
{{
\tstruct {drv} *sensor;
\tunsigned int i;
\tint ret;

\tsensor = devm_kzalloc(&client->dev, sizeof(*sensor), GFP_KERNEL);
\tif (!sensor)
\t\treturn -ENOMEM;

\tsensor->dev = &client->dev;
\tv4l2_i2c_subdev_init(&sensor->sd, client, &{drv}_subdev_ops);

\tsensor->regmap = devm_cci_regmap_init_i2c(client, 16);
\tif (IS_ERR(sensor->regmap))
\t\treturn dev_err_probe(sensor->dev, PTR_ERR(sensor->regmap),
\t\t\t\t     "failed to init CCI regmap\\n");

\tsensor->mclk = devm_clk_get(sensor->dev, NULL);
\tif (IS_ERR(sensor->mclk))
\t\treturn dev_err_probe(sensor->dev, PTR_ERR(sensor->mclk),
\t\t\t\t     "failed to get MCLK\\n");

\tsensor->reset_gpio = devm_gpiod_get_optional(sensor->dev, "reset",
\t\t\t\t\t\t     GPIOD_OUT_HIGH);
\tif (IS_ERR(sensor->reset_gpio))
\t\treturn dev_err_probe(sensor->dev, PTR_ERR(sensor->reset_gpio),
\t\t\t\t     "failed to get reset GPIO\\n");

\tfor (i = 0; i < {UP}_NUM_SUPPLIES; i++)
\t\tsensor->supplies[i].supply = {drv}_supply_names[i];

\tret = devm_regulator_bulk_get(sensor->dev, {UP}_NUM_SUPPLIES,
\t\t\t\t      sensor->supplies);
\tif (ret)
\t\treturn dev_err_probe(sensor->dev, ret, "failed to get regulators\\n");

{f'''\tsensor->vcm_client = i2c_new_ancillary_device(client, "vcm", 0x{spec["vcm_addr"]:02x});
\tif (IS_ERR(sensor->vcm_client)) {{
\t\tdev_warn(sensor->dev, "AK7371 VCM unavailable: %ld\\n", PTR_ERR(sensor->vcm_client));
\t\tsensor->vcm_client = NULL;
\t}} else {{
\t\tdev_info(sensor->dev, "bound AK7371 VCM autofocus actuator at 0x{spec["vcm_addr"]:02x}\\n");
\t}}''' if "vcm_addr" in spec else ""}

\tret = {drv}_power_on(sensor->dev);
\tif (ret) {{
{vcm_unreg_c.replace(chr(9), chr(9)+chr(9), 1).replace(chr(10)+chr(9), chr(10)+chr(9)+chr(9))}\t\treturn ret;
\t}}

\tret = {drv}_identify_sensor(sensor);
\tif (ret)
\t\tgoto err_power_off;

\tsensor->mode = &{drv}_supported_modes[0];
\tret = {drv}_init_controls(sensor);
\tif (ret)
\t\tgoto err_power_off;

\tsensor->sd.state_lock = sensor->ctrl_handler.lock;
\tsensor->sd.internal_ops = &{drv}_internal_ops;
\tsensor->sd.flags |= V4L2_SUBDEV_FL_HAS_DEVNODE;
\tsensor->sd.entity.ops = &{drv}_entity_ops;
\tsensor->sd.entity.function = MEDIA_ENT_F_CAM_SENSOR;
\tsensor->pad.flags = MEDIA_PAD_FL_SOURCE;

\tret = media_entity_pads_init(&sensor->sd.entity, 1, &sensor->pad);
\tif (ret)
\t\tgoto err_ctrl_free;

\tret = v4l2_subdev_init_finalize(&sensor->sd);
\tif (ret < 0)
\t\tgoto err_media_cleanup;

\tpm_runtime_set_active(sensor->dev);
\tpm_runtime_enable(sensor->dev);

\tret = v4l2_async_register_subdev_sensor(&sensor->sd);
\tif (ret < 0)
\t\tgoto err_subdev_cleanup;

\tpm_runtime_set_autosuspend_delay(sensor->dev, 1000);
\tpm_runtime_use_autosuspend(sensor->dev);
\tpm_runtime_idle(sensor->dev);
\treturn 0;

err_subdev_cleanup:
\tv4l2_subdev_cleanup(&sensor->sd);
\tpm_runtime_disable(sensor->dev);
\tpm_runtime_set_suspended(sensor->dev);
err_media_cleanup:
\tmedia_entity_cleanup(&sensor->sd.entity);
err_ctrl_free:
\tv4l2_ctrl_handler_free(sensor->sd.ctrl_handler);
err_power_off:
\t{drv}_power_off(sensor->dev);
{vcm_unreg_c}\treturn ret;
}}

static void {drv}_remove(struct i2c_client *client)
{{
\tstruct v4l2_subdev *sd = i2c_get_clientdata(client);
\tstruct {drv} *sensor = to_{drv}(sd);

\tv4l2_async_unregister_subdev(sd);
\tv4l2_subdev_cleanup(sd);
\tmedia_entity_cleanup(&sd->entity);
\tv4l2_ctrl_handler_free(sd->ctrl_handler);
\tpm_runtime_disable(sensor->dev);
\tif (!pm_runtime_status_suspended(sensor->dev)) {{
\t\t{drv}_power_off(sensor->dev);
\t\tpm_runtime_set_suspended(sensor->dev);
\t}}
{vcm_unreg_c}}}

static const struct dev_pm_ops {drv}_pm_ops = {{
\tSET_RUNTIME_PM_OPS({drv}_power_off, {drv}_power_on, NULL)
}};

static const struct of_device_id {drv}_of_match[] = {{
\t{{ .compatible = "{spec['compat']}" }},
\t{{ /* sentinel */ }}
}};
MODULE_DEVICE_TABLE(of, {drv}_of_match);

static struct i2c_driver {drv}_i2c_driver = {{
\t.driver = {{
\t\t.name = "{drv}",
\t\t.pm = &{drv}_pm_ops,
\t\t.of_match_table = {drv}_of_match,
\t}},
\t.probe = {drv}_probe,
\t.remove = {drv}_remove,
}};

module_i2c_driver({drv}_i2c_driver);

MODULE_DESCRIPTION("{spec['desc']}");
MODULE_LICENSE("GPL");
""")
    return "\n".join(lines)


for spec in SPECS:
    out_c = linux_dir / f"drivers/media/i2c/{spec['drv']}.c"
    code = generate_driver_c(spec)
    out_c.write_text(code)
    print(f"Generated {out_c} ({len(code)} bytes)")

# ==============================================================================
# 2. Wire drivers/media/i2c/{Kconfig,Makefile}
# ==============================================================================
kconfig_p = linux_dir / "drivers/media/i2c/Kconfig"
makefile_p = linux_dir / "drivers/media/i2c/Makefile"
subprocess.run(["git", "checkout", "motox4-cpufreq", "--", str(kconfig_p), str(makefile_p)], cwd=linux_dir, check=True)

kc = kconfig_p.read_text()
anchor_kc = "config VIDEO_S5KJN1"
new_kc = """config VIDEO_S5K2L7
\ttristate "Samsung S5K2L7 sensor support"
\tselect V4L2_CCI_I2C
\thelp
\t  V4L2 sensor driver for Samsung S5K2L7 12MP raw camera sensor.

config VIDEO_S5K3P8SP
\ttristate "Samsung S5K3P8SP sensor support"
\tselect V4L2_CCI_I2C
\thelp
\t  V4L2 sensor driver for Samsung S5K3P8SP 16MP raw camera sensor.

config VIDEO_S5K4H8
\ttristate "Samsung S5K4H8 sensor support"
\tselect V4L2_CCI_I2C
\thelp
\t  V4L2 sensor driver for Samsung S5K4H8 8MP raw camera sensor.

config VIDEO_S5KJN1"""
assert anchor_kc in kc
kconfig_p.write_text(kc.replace(anchor_kc, new_kc, 1))

mk = makefile_p.read_text()
anchor_mk = "obj-$(CONFIG_VIDEO_S5KJN1) += s5kjn1.o"
new_mk = """obj-$(CONFIG_VIDEO_S5K2L7) += s5k2l7.o
obj-$(CONFIG_VIDEO_S5K3P8SP) += s5k3p8sp.o
obj-$(CONFIG_VIDEO_S5K4H8) += s5k4h8.o
obj-$(CONFIG_VIDEO_S5KJN1) += s5kjn1.o"""
assert anchor_mk in mk
makefile_p.write_text(mk.replace(anchor_mk, new_mk, 1))

# Export patch 0010 for the 3 new V4L2 sensor drivers
subprocess.run(
    ["git", "add", "-N", "drivers/media/i2c/s5k2l7.c", "drivers/media/i2c/s5k4h8.c", "drivers/media/i2c/s5k3p8sp.c"],
    cwd=linux_dir, check=True,
)
diff_i2c = subprocess.run(
    ["git", "diff", "motox4-cpufreq", "--", "drivers/media/i2c/Kconfig", "drivers/media/i2c/Makefile",
     "drivers/media/i2c/s5k2l7.c", "drivers/media/i2c/s5k4h8.c", "drivers/media/i2c/s5k3p8sp.c"],
    cwd=linux_dir, capture_output=True, text=True, check=True,
).stdout
(patches_dir / "0010-media-i2c-add-samsung-s5k2l7-s5k4h8-s5k3p8sp-drivers.patch").write_text(
    """From: ikoniq <7425257+ikoniq93@users.noreply.github.com>
Subject: [PATCH] media: i2c: Add Samsung S5K2L7, S5K4H8, and S5K3P8SP CSI-2 sensor drivers

Add V4L2 subdev drivers using V4L2_CCI_I2C for the three Samsung ISOCELL
MIPI CSI-2 RAW10 camera sensors used on the Motorola Moto X4 (payton):
- S5K2L7 (12 MP Dual-Pixel rear main camera, chip ID 0x20c7)
- S5K4H8 (8 MP rear ultrawide camera, chip ID 0x4088)
- S5K3P8SP (16 MP front camera, chip ID 0x3108)

Signed-off-by: ikoniq <7425257+ikoniq93@users.noreply.github.com>
---
""" + diff_i2c
)
print("Wrote patch 0010 (s5k2l7, s5k4h8, s5k3p8sp drivers)")

# ==============================================================================
# 3. Update sdm630-motorola-payton.dtsi with CCI, CAMSS, regulators, & pinctrl
# ==============================================================================
dtsi = linux_dir / "arch/arm64/boot/dts/qcom/sdm630-motorola-payton.dtsi"
# Start cleanly from motox4-cpufreq + 0004 (Venus) + 0008 (Bluetooth) without
# ever invoking 41-enable-wcn3990-bluetooth.py (which would repack an intermediate
# camera-less boot.img).
base_dtsi_tmp = Path("/tmp/payton_before_cam.dtsi")
base_dtsi_tmp.write_text(
    subprocess.run(
        ["git", "show", "motox4-cpufreq:arch/arm64/boot/dts/qcom/sdm630-motorola-payton.dtsi"],
        cwd=linux_dir, capture_output=True, text=True, check=True,
    ).stdout
)
for pre_patch in [
    patches_dir / "0004-arm64-dts-qcom-payton-enable-venus.patch",
    patches_dir / "0008-arm64-dts-qcom-payton-enable-bluetooth.patch",
]:
    subprocess.run(
        ["patch", "-s", "-p1", str(base_dtsi_tmp)],
        input=pre_patch.read_bytes(), check=True,
    )
before_cam_dtsi = base_dtsi_tmp.read_text()
txt = before_cam_dtsi

# Add qcom,mmcc-sdm660.h include
inc_target = '#include <dt-bindings/pinctrl/qcom,pmic-gpio.h>'
inc_repl = '#include <dt-bindings/clock/qcom,mmcc-sdm660.h>\n#include <dt-bindings/pinctrl/qcom,pmic-gpio.h>'
assert inc_target in txt
txt = txt.replace(inc_target, inc_repl, 1)

# Add 5 GPIO-controlled camera fixed LDO regulators right after vph_pwr
vph_target = """\tvph_pwr: regulator-vph-pwr {
\t\tcompatible = "regulator-fixed";
\t\tregulator-name = "vph_pwr";

\t\tregulator-always-on;
\t\tregulator-boot-on;
\t};"""

vph_repl = vph_target + """

\tcam_rear0_vana: cam-rear0-vana-regulator {
\t\tcompatible = "regulator-fixed";
\t\tregulator-name = "cam_rear0_vana";
\t\tregulator-min-microvolt = <2800000>;
\t\tregulator-max-microvolt = <2800000>;
\t\tgpio = <&tlmm 51 GPIO_ACTIVE_HIGH>;
\t\tenable-active-high;
\t\tpinctrl-names = "default";
\t\tpinctrl-0 = <&cam_rear0_vana_default>;
\t};

\tcam_aux_front_vana: cam-aux-front-vana-regulator {
\t\tcompatible = "regulator-fixed";
\t\tregulator-name = "cam_aux_front_vana";
\t\tregulator-min-microvolt = <2800000>;
\t\tregulator-max-microvolt = <2800000>;
\t\tgpio = <&tlmm 49 GPIO_ACTIVE_HIGH>;
\t\tenable-active-high;
\t\tpinctrl-names = "default";
\t\tpinctrl-0 = <&cam_aux_front_vana_default>;
\t};

\tcam0_vdig: cam0-vdig-regulator {
\t\tcompatible = "regulator-fixed";
\t\tregulator-name = "cam0_vdig";
\t\tregulator-min-microvolt = <1050000>;
\t\tregulator-max-microvolt = <1050000>;
\t\tvin-supply = <&vreg_s5a_1p35>;
\t\tgpio = <&pm660l_gpios 4 GPIO_ACTIVE_HIGH>;
\t\tenable-active-high;
\t\tpinctrl-names = "default";
\t\tpinctrl-0 = <&cam0_vdig_default>;
\t};

\tcam1_vdig: cam1-vdig-regulator {
\t\tcompatible = "regulator-fixed";
\t\tregulator-name = "cam1_vdig";
\t\tregulator-min-microvolt = <1200000>;
\t\tregulator-max-microvolt = <1200000>;
\t\tvin-supply = <&vreg_s5a_1p35>;
\t\tgpio = <&pm660l_gpios 3 GPIO_ACTIVE_HIGH>;
\t\tenable-active-high;
\t\tpinctrl-names = "default";
\t\tpinctrl-0 = <&cam1_vdig_default>;
\t};

\tcam2_vdig: cam2-vdig-regulator {
\t\tcompatible = "regulator-fixed";
\t\tregulator-name = "cam2_vdig";
\t\tregulator-min-microvolt = <1050000>;
\t\tregulator-max-microvolt = <1050000>;
\t\tvin-supply = <&vreg_s5a_1p35>;
\t\tgpio = <&pm660l_gpios 8 GPIO_ACTIVE_HIGH>;
\t\tenable-active-high;
\t\tpinctrl-names = "default";
\t\tpinctrl-0 = <&cam2_vdig_default>;
\t};"""
assert vph_target in txt, "vph_pwr block not found"
txt = txt.replace(vph_target, vph_repl, 1)

# Add PM660L GPIO 3, 4, 8 pinctrl states
pm660l_target = """&pm660l_gpios {
\tvol_up_default: vol-up-default-state {"""
pm660l_repl = """&pm660l_gpios {
\tcam1_vdig_default: cam1-vdig-default-state {
\t\tpins = "gpio3";
\t\tfunction = PMIC_GPIO_FUNC_NORMAL;
\t\tpower-source = <0>;
\t\tbias-disable;
\t};

\tcam0_vdig_default: cam0-vdig-default-state {
\t\tpins = "gpio4";
\t\tfunction = PMIC_GPIO_FUNC_NORMAL;
\t\tpower-source = <0>;
\t\tbias-disable;
\t};

\tcam2_vdig_default: cam2-vdig-default-state {
\t\tpins = "gpio8";
\t\tfunction = PMIC_GPIO_FUNC_NORMAL;
\t\tpower-source = <0>;
\t\tbias-disable;
\t};

\tvol_up_default: vol-up-default-state {"""
assert pm660l_target in txt
txt = txt.replace(pm660l_target, pm660l_repl, 1)

# Add vreg_l3b_2p8 (AFVDD 2.8V) to regulators-0 and vreg_s5a_1p35 (1.35V) to regulators-1
l2b_target = """\t\tvreg_l2b_2p95: l2 {
\t\t\tregulator-min-microvolt = <350000>;
\t\t\tregulator-max-microvolt = <3100000>;
\t\t\tregulator-allow-set-load;
\t\t};"""
l2b_repl = l2b_target + """

\t\tvreg_l3b_2p8: l3 {
\t\t\tregulator-min-microvolt = <2800000>;
\t\t\tregulator-max-microvolt = <2800000>;
\t\t\tregulator-allow-set-load;
\t\t};"""
assert l2b_target in txt
txt = txt.replace(l2b_target, l2b_repl, 1)

s4a_target = """\t\tvdd_s4-supply = <&vph_pwr>;
\t\tvdd_l8_l9_l10_l11_l12_l13_l14-supply = <&vreg_s4a_2p04>;"""
s4a_repl = """\t\tvdd_s4-supply = <&vph_pwr>;
\t\tvdd_s5-supply = <&vph_pwr>;
\t\tvdd_l1_l6_l7-supply = <&vreg_s5a_1p35>;
\t\tvdd_l8_l9_l10_l11_l12_l13_l14-supply = <&vreg_s4a_2p04>;"""
assert s4a_target in txt
txt = txt.replace(s4a_target, s4a_repl, 1)

s4_node_target = """\t\tvreg_s4a_2p04: s4 {
\t\t\tregulator-min-microvolt = <1805000>;
\t\t\tregulator-max-microvolt = <2040000>;
\t\t};"""
s4_node_repl = s4_node_target + """

\t\tvreg_s5a_1p35: s5 {
\t\t\tregulator-min-microvolt = <1224000>;
\t\t\tregulator-max-microvolt = <1352000>;
\t\t\tregulator-always-on;
\t\t};"""
assert s4_node_target in txt
txt = txt.replace(s4_node_target, s4_node_repl, 1)

# Add TLMM pinctrl states for MCLK0 (gpio32), MCLK1 (gpio33), MCLK3 (gpio35),
# VANA enables (gpio49, gpio51), and sensor resets (gpio46, gpio47, gpio52)
tlmm_target = """&tlmm {
\t/* blsp_spi1 */
\tgpio-reserved-ranges = <0 4>;"""
tlmm_repl = tlmm_target + """

\tcam_mclk0_default: cam-mclk0-default-state {
\t\tpins = "gpio32";
\t\tfunction = "cam_mclk";
\t\tdrive-strength = <6>;
\t\tbias-disable;
\t};

\tcam_mclk1_default: cam-mclk1-default-state {
\t\tpins = "gpio33";
\t\tfunction = "cam_mclk";
\t\tdrive-strength = <2>;
\t\tbias-disable;
\t};

\tcam_mclk3_default: cam-mclk3-default-state {
\t\tpins = "gpio35";
\t\tfunction = "cam_mclk";
\t\tdrive-strength = <6>;
\t\tbias-disable;
\t};

\tcam_rear0_reset_default: cam-rear0-reset-default-state {
\t\tpins = "gpio46";
\t\tfunction = "gpio";
\t\tdrive-strength = <2>;
\t\tbias-disable;
\t};

\tcam_rear1_reset_default: cam-rear1-reset-default-state {
\t\tpins = "gpio47";
\t\tfunction = "gpio";
\t\tdrive-strength = <2>;
\t\tbias-disable;
\t};

\tcam_aux_front_vana_default: cam-aux-front-vana-default-state {
\t\tpins = "gpio49";
\t\tfunction = "gpio";
\t\tdrive-strength = <2>;
\t\tbias-disable;
\t};

\tcam_rear0_vana_default: cam-rear0-vana-default-state {
\t\tpins = "gpio51";
\t\tfunction = "gpio";
\t\tdrive-strength = <2>;
\t\tbias-disable;
\t};

\tcam_front_reset_default: cam-front-reset-default-state {
\t\tpins = "gpio52";
\t\tfunction = "gpio";
\t\tdrive-strength = <2>;
\t\tbias-disable;
\t};"""
assert tlmm_target in txt
txt = txt.replace(tlmm_target, tlmm_repl, 1)

# Append &camss and &cci nodes cleanly at end of sdm630-motorola-payton.dtsi
txt = txt.rstrip() + """

&camss {
\tpower-domains = <&mmcc CAMSS_VFE0_GDSC>,
\t\t\t<&mmcc CAMSS_VFE1_GDSC>,
\t\t\t<&mmcc CAMSS_TOP_GDSC>;
\tvdda-supply = <&vreg_l1a_1p225>;
\tvdd_sec-supply = <&vreg_l1b_0p925>;

\tstatus = "okay";

\tports {
\t\t/* CSIPHY0 <- Rear Ultrawide S5K4H8 (8 MP) */
\t\tport@0 {
\t\t\treg = <0>;

\t\t\tcamss_csiphy0_in: endpoint {
\t\t\t\tbus-type = <4>;
\t\t\t\tclock-lanes = <7>;
\t\t\t\tdata-lanes = <0 1 2 3>;
\t\t\t\tremote-endpoint = <&s5k4h8_ep>;
\t\t\t};
\t\t};

\t\t/* CSIPHY1 <- Rear Primary S5K2L7SA (12 MP) */
\t\tport@1 {
\t\t\treg = <1>;

\t\t\tcamss_csiphy1_in: endpoint {
\t\t\t\tbus-type = <4>;
\t\t\t\tclock-lanes = <7>;
\t\t\t\tdata-lanes = <0 1 2 3>;
\t\t\t\tremote-endpoint = <&s5k2l7_ep>;
\t\t\t};
\t\t};

\t\t/* CSIPHY2 <- Front Selfie S5K3P8SP (16 MP) */
\t\tport@2 {
\t\t\treg = <2>;

\t\t\tcamss_csiphy2_in: endpoint {
\t\t\t\tbus-type = <4>;
\t\t\t\tclock-lanes = <7>;
\t\t\t\tdata-lanes = <0 1 2 3>;
\t\t\t\tremote-endpoint = <&s5k3p8sp_ep>;
\t\t\t};
\t\t};
\t};
};

&cci {
\tstatus = "okay";
};

&cci_i2c0 {
\tcamera@2d {
\t\tcompatible = "samsung,s5k2l7";
\t\treg = <0x2d>;

\t\tclocks = <&mmcc CAMSS_MCLK0_CLK>;
\t\tassigned-clocks = <&mmcc CAMSS_MCLK0_CLK>;
\t\tassigned-clock-rates = <24000000>;

\t\treset-gpios = <&tlmm 46 GPIO_ACTIVE_LOW>;

\t\tafvdd-supply = <&vreg_l3b_2p8>;
\t\tvdda-supply = <&cam_rear0_vana>;
\t\tvddd-supply = <&cam0_vdig>;
\t\tvddio-supply = <&vreg_l11a_1p8>;

\t\tpinctrl-names = "default";
\t\tpinctrl-0 = <&cam_mclk0_default &cam_rear0_reset_default>;

\t\torientation = <1>;
\t\trotation = <90>;

\t\tport {
\t\t\ts5k2l7_ep: endpoint {
\t\t\t\tdata-lanes = <0 1 2 3>;
\t\t\t\tlink-frequencies = /bits/ 64 <666000000 351000000 550000000>;
\t\t\t\tremote-endpoint = <&camss_csiphy1_in>;
\t\t\t};
\t\t};
\t};
};

&cci_i2c1 {
\tcamera@10 {
\t\tcompatible = "samsung,s5k3p8sp";
\t\treg = <0x10>;

\t\tclocks = <&mmcc CAMSS_MCLK1_CLK>;
\t\tassigned-clocks = <&mmcc CAMSS_MCLK1_CLK>;
\t\tassigned-clock-rates = <24000000>;

\t\treset-gpios = <&tlmm 52 GPIO_ACTIVE_LOW>;

\t\tvdda-supply = <&cam_aux_front_vana>;
\t\tvddd-supply = <&cam2_vdig>;
\t\tvddio-supply = <&vreg_l11a_1p8>;

\t\tpinctrl-names = "default";
\t\tpinctrl-0 = <&cam_mclk1_default &cam_front_reset_default>;

\t\torientation = <0>;
\t\trotation = <270>;

\t\tport {
\t\t\ts5k3p8sp_ep: endpoint {
\t\t\t\tdata-lanes = <0 1 2 3>;
\t\t\t\tlink-frequencies = /bits/ 64 <672000000 684000000 360000000>;
\t\t\t\tremote-endpoint = <&camss_csiphy2_in>;
\t\t\t};
\t\t};
\t};

\tcamera@2d {
\t\tcompatible = "samsung,s5k4h8";
\t\treg = <0x2d>;

\t\tclocks = <&mmcc CAMSS_MCLK3_CLK>;
\t\tassigned-clocks = <&mmcc CAMSS_MCLK3_CLK>;
\t\tassigned-clock-rates = <24000000>;

\t\treset-gpios = <&tlmm 47 GPIO_ACTIVE_LOW>;

\t\tvdda-supply = <&cam_aux_front_vana>;
\t\tvddd-supply = <&cam1_vdig>;
\t\tvddio-supply = <&vreg_l11a_1p8>;

\t\tpinctrl-names = "default";
\t\tpinctrl-0 = <&cam_mclk3_default &cam_rear1_reset_default>;

\t\torientation = <1>;
\t\trotation = <90>;

\t\tport {
\t\t\ts5k4h8_ep: endpoint {
\t\t\t\tdata-lanes = <0 1 2 3>;
\t\t\t\tlink-frequencies = /bits/ 64 <350000000>;
\t\t\t\tremote-endpoint = <&camss_csiphy0_in>;
\t\t\t};
\t\t};
\t};
};
"""
dtsi.write_text(txt)

Path("/tmp/payton_before_cam.dtsi").write_text(before_cam_dtsi)
Path("/tmp/payton_after_cam.dtsi").write_text(txt)
diff_cam_dt = subprocess.run(
    ["git", "diff", "--no-index", "/tmp/payton_before_cam.dtsi", "/tmp/payton_after_cam.dtsi"],
    capture_output=True, text=True,
).stdout
diff_cam_dt = (
    diff_cam_dt
    .replace("a/tmp/payton_before_cam.dtsi", "a/arch/arm64/boot/dts/qcom/sdm630-motorola-payton.dtsi")
    .replace("b/tmp/payton_after_cam.dtsi", "b/arch/arm64/boot/dts/qcom/sdm630-motorola-payton.dtsi")
)
(patches_dir / "0009-arm64-dts-qcom-payton-enable-cameras.patch").write_text(
    """From: ikoniq <7425257+ikoniq93@users.noreply.github.com>
Subject: [PATCH] arm64: dts: qcom: sdm630-motorola-payton: Enable CAMSS, CCI, and 3 cameras

Enable Qualcomm CCI I2C buses, CAMSS CSI-2/VFE ISP pipeline, PM660/PM660L
and GPIO-switched camera LDOs, 24 MHz MCLK0/1/3 pinctrl, and all three
Samsung ISOCELL camera sensors on Motorola Moto X4 (payton):
- Rear Primary:   S5K2L7   (12 MP, cci_i2c0 @ 0x2d -> csiphy1)
- Rear Ultrawide: S5K4H8   (8 MP,  cci_i2c1 @ 0x2d -> csiphy0)
- Front Selfie:   S5K3P8SP (16 MP, cci_i2c1 @ 0x10 -> csiphy2)

Signed-off-by: ikoniq <7425257+ikoniq93@users.noreply.github.com>
---
""" + diff_cam_dt
)
print("Wrote patch 0009 (sdm630-motorola-payton camera DT)")

# ==============================================================================
# 3b. Fix upstream qcom-camss bugs on SDM630 / SDM660 (CAMSS_660):
#   1) Allocate camss->ispif for CAMSS_660 in camss_probe() so ISPIF routes CSID->VFE
#   2) Map csiphy->base_clk_mux for CAMSS_660 in msm_csiphy_subdev_init()
#   3) Guard vfe_parent_dev_ops_get/put when camss->ispif != NULL (4 CSIDs vs 2 VFEs)
#   4) Guard dev_pm_domain_detach(camss->genpd) when camss->genpd is NULL
# ==============================================================================
subprocess.run(
    [
        "git", "checkout", "motox4-cpufreq", "--",
        "drivers/media/platform/qcom/camss/camss.c",
        "drivers/media/platform/qcom/camss/camss-csiphy.c",
    ],
    cwd=linux_dir, check=True,
)

camss_c = linux_dir / "drivers/media/platform/qcom/camss/camss.c"
ct = camss_c.read_text()

old_probe_ispif = """\tif (camss->res->version == CAMSS_8x16 ||
\t    camss->res->version == CAMSS_8x39 ||
\t    camss->res->version == CAMSS_8x53 ||
\t    camss->res->version == CAMSS_8x96) {"""
new_probe_ispif = """\tif (camss->res->version == CAMSS_8x16 ||
\t    camss->res->version == CAMSS_8x39 ||
\t    camss->res->version == CAMSS_8x53 ||
\t    camss->res->version == CAMSS_8x96 ||
\t    camss->res->version == CAMSS_660) {"""
assert old_probe_ispif in ct
ct = ct.replace(old_probe_ispif, new_probe_ispif, 1)

old_parent_ops = """static int vfe_parent_dev_ops_get(struct camss *camss, int id)
{
\tint ret = -EINVAL;

\tif (id < camss->res->vfe_num) {
\t\tstruct vfe_device *vfe = &camss->vfe[id];

\t\tret = vfe_get(vfe);
\t}

\treturn ret;
}

static int vfe_parent_dev_ops_put(struct camss *camss, int id)
{
\tif (id < camss->res->vfe_num) {
\t\tstruct vfe_device *vfe = &camss->vfe[id];

\t\tvfe_put(vfe);
\t}

\treturn 0;
}"""
new_parent_ops = """static int vfe_parent_dev_ops_get(struct camss *camss, int id)
{
\tint ret = -EINVAL;

\t/* On SDM630/660 (CAMSS_660), CSID0..3 sit ahead of ISPIF in CAMSS_TOP_GDSC
\t * and route dynamically to VFE0..1 rather than 1:1 CSID[id]->VFE[id].
\t */
\tif (camss->res->version == CAMSS_660)
\t\treturn 0;

\tif (id < camss->res->vfe_num) {
\t\tstruct vfe_device *vfe = &camss->vfe[id];

\t\tret = vfe_get(vfe);
\t}

\treturn ret;
}

static int vfe_parent_dev_ops_put(struct camss *camss, int id)
{
\tif (camss->res->version == CAMSS_660)
\t\treturn 0;

\tif (id < camss->res->vfe_num) {
\t\tstruct vfe_device *vfe = &camss->vfe[id];

\t\tvfe_put(vfe);
\t}

\treturn 0;
}"""
assert old_parent_ops in ct
ct = ct.replace(old_parent_ops, new_parent_ops, 1)

old_genpd_detach = """\tif (camss->genpd_link)
\t\tdevice_link_del(camss->genpd_link);

\tdev_pm_domain_detach(camss->genpd, true);"""
new_genpd_detach = """\tif (camss->genpd_link)
\t\tdevice_link_del(camss->genpd_link);

\tif (camss->genpd)
\t\tdev_pm_domain_detach(camss->genpd, true);"""
assert old_genpd_detach in ct
ct = ct.replace(old_genpd_detach, new_genpd_detach, 1)

old_csiphy_rate = """\t\t.clock_rate = { { 0 },
\t\t\t\t{ 0 },
\t\t\t\t{ 0 },
\t\t\t\t{ 100000000, 200000000, 269333333 },
\t\t\t\t{ 0 } },"""
new_csiphy_rate = """\t\t.clock_rate = { { 0 },
\t\t\t\t{ 0 },
\t\t\t\t{ 0 },
\t\t\t\t{ 100000000, 200000000, 269333333 },
\t\t\t\t{ 164571429, 256000000, 274290000,
\t\t\t\t  300000000, 384000000 },
\t\t\t\t{ 0 } },"""
assert ct.count(old_csiphy_rate) == 3
ct = ct.replace(old_csiphy_rate, new_csiphy_rate)
camss_c.write_text(ct)

csiphy_c = linux_dir / "drivers/media/platform/qcom/camss/camss-csiphy.c"
pt = csiphy_c.read_text()
assert old_probe_ispif in pt
pt = pt.replace(old_probe_ispif, new_probe_ispif, 1)

old_timer_rate = """\t\t\tcsiphy->timer_clk_rate = round_rate;

\t\t\tret = clk_set_rate(clock->clk, csiphy->timer_clk_rate);"""
new_timer_rate = """\t\t\tif (strstr(clock->name, "timer"))
\t\t\t\tcsiphy->timer_clk_rate = round_rate;

\t\t\tret = clk_set_rate(clock->clk, round_rate);"""
assert old_timer_rate in pt
pt = pt.replace(old_timer_rate, new_timer_rate, 1)
csiphy_c.write_text(pt)

diff_camss = subprocess.run(
    [
        "git", "diff", "motox4-cpufreq", "--",
        "drivers/media/platform/qcom/camss/camss.c",
        "drivers/media/platform/qcom/camss/camss-csiphy.c",
    ],
    cwd=linux_dir, capture_output=True, text=True, check=True,
).stdout
(patches_dir / "0011-media-qcom-camss-fix-sdm660-ispif-csiphy-clkmux-and-csid.patch").write_text(
    """From: ikoniq <7425257+ikoniq93@users.noreply.github.com>
Subject: [PATCH] media: qcom: camss: Fix SDM630/SDM660 ISPIF, CSIPHY clocks, and CSID2/3

Fix five bugs preventing CSI-2 streaming on SDM630/SDM660 (CAMSS_660):
1. Allocate camss->ispif in camss_probe() for CAMSS_660 so ISPIF is probed,
   registered, and routes CSID0..3 to VFE0..1.
2. Map csiphy->base_clk_mux for CAMSS_660 in msm_csiphy_subdev_init() so
   csiphy0..2_clk_mux routes the D-PHY clock to the selected CSID.
3. Populate csiphy_res_660[].clock_rate[4] (164.57..384 MHz) for csi0..2_phy
   so csiphy_clk_src does not remain stuck at 19.2 MHz XO.
4. Preserve csiphy->timer_clk_rate when setting non-timer CSIPHY clocks.
5. Skip 1:1 CSID->VFE vfe_parent_dev_ops_get/put on CAMSS_660 (where CSID0..3
   sit in CAMSS_TOP_GDSC ahead of ISPIF and route dynamically to VFE0..1 rather
   than 1:1 CSID[id]->VFE[id]), and guard NULL camss->genpd on detach.

Signed-off-by: ikoniq <7425257+ikoniq93@users.noreply.github.com>
---
""" + diff_camss
)
print("Wrote patch 0011 (qcom-camss CAMSS_660 fixes)")

# ==============================================================================
# 4. Enable CONFIG_I2C_QCOM_CCI=m and CONFIG_VIDEO_S5K*=m, compile, and package
# ==============================================================================
cfg_text = (linux_dir / ".config").read_text()
if "CONFIG_VIDEO_S5K2L7=m" not in cfg_text or "CONFIG_I2C_QCOM_CCI=m" not in cfg_text:
    subprocess.run(
        [
            "./scripts/config",
            "-m", "I2C_QCOM_CCI",
            "-m", "V4L2_CCI",
            "-m", "V4L2_CCI_I2C",
            "-m", "VIDEO_QCOM_CAMSS",
            "-m", "VIDEO_S5K2L7",
            "-m", "VIDEO_S5K4H8",
            "-m", "VIDEO_S5K3P8SP",
        ],
        cwd=linux_dir, check=True,
    )
    subprocess.run(
        ["make", "ARCH=arm64", "CROSS_COMPILE=aarch64-linux-gnu-", "olddefconfig"],
        cwd=linux_dir, check=True,
    )

print("Building DTB and camera/CCI modules...")
subprocess.run(
    [
        "make", "-j12", "ARCH=arm64", "CROSS_COMPILE=aarch64-linux-gnu-",
        "Image.gz", "qcom/sdm630-motorola-payton-boe.dtb", "modules",
    ],
    cwd=linux_dir, check=True,
)

krel = (linux_dir / "include/config/kernel.release").read_text().strip()
print("Kernel release:", krel)

for meta in ["modules.builtin", "modules.builtin.modinfo", "modules.order"]:
    src_m = linux_dir / meta
    dst_m = rootfs_initrd / f"lib/modules/{krel}/{meta}"
    if src_m.exists() and dst_m.parent.exists():
        dst_m.write_bytes(src_m.read_bytes())

new_modules = [
    "drivers/i2c/busses/i2c-qcom-cci.ko",
    "drivers/media/v4l2-core/v4l2-cci.ko",
    "drivers/media/platform/qcom/camss/qcom-camss.ko",
    "drivers/media/i2c/s5k2l7.ko",
    "drivers/media/i2c/s5k4h8.ko",
    "drivers/media/i2c/s5k3p8sp.ko",
]

for rel_ko in new_modules:
    src = linux_dir / rel_ko
    assert src.exists(), f"Expected built module missing: {src}"
    stripped = mod_out / src.name
    zst = mod_out / f"{src.name}.zst"
    subprocess.run(["aarch64-linux-gnu-strip", "--strip-debug", "-o", str(stripped), str(src)], check=True)
    subprocess.run(["zstd", "-19", "-f", "-o", str(zst), str(stripped)], check=True)
    initrd_dst = rootfs_initrd / f"lib/modules/{krel}/kernel/{rel_ko}.zst"
    initrd_dst.parent.mkdir(parents=True, exist_ok=True)
    initrd_dst.write_bytes(zst.read_bytes())
    print(f"Packaged {zst.name}: {zst.stat().st_size} bytes")

img_gz = (linux_dir / "arch/arm64/boot/Image.gz").read_bytes()
dtb = (linux_dir / "arch/arm64/boot/dts/qcom/sdm630-motorola-payton-boe.dtb").read_bytes()
(build_dir / "Image.gz-dtb").write_bytes(img_gz + dtb)

subprocess.run(["bash", str(win_root / "scripts/21-build-switchroot-bootimg.sh")], check=True)
print("CAMERA KERNEL + DTB + 3 SAMSUNG ISOCELL DRIVERS BUILT SUCCESSFULLY!")
