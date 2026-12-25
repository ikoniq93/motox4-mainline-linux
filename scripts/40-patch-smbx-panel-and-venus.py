#!/usr/bin/env python3
import subprocess
from pathlib import Path

linux_dir = Path("/home/edward/moto-x4-build/linux")
rootfs_initrd = Path("/home/edward/moto-x4-build/rootfs-bulletproof")
win_root = Path("/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4")
patches_dir = win_root / "patches"
build_dir = win_root / "build"
mod_out = build_dir / "updated-modules"
mod_out.mkdir(parents=True, exist_ok=True)

# Reset the three target subsystems before applying clean idempotent patches
subprocess.run(
    [
        "git", "checkout", "--",
        "drivers/power/supply/qcom_smbx.c",
        "drivers/gpu/drm/panel/panel-boe-td4300.c",
        "drivers/media/platform/qcom/venus",
    ],
    cwd=linux_dir,
    check=True,
)

# ==============================================================================
# 1. Patch drivers/power/supply/qcom_smbx.c (Patch 0006)
# ==============================================================================
smbx_c = linux_dir / "drivers/power/supply/qcom_smbx.c"
txt = smbx_c.read_text()
old_smbx = (
    "\t{\n\t  .addr = CHARGING_ENABLE_CMD,"
    if "\t{\n\t  .addr = CHARGING_ENABLE_CMD," in txt
    else "\t{ .addr = CHARGING_ENABLE_CMD,\n"
         "\t  .mask = CHARGING_ENABLE_CMD_BIT,\n"
         "\t  .val = CHARGING_ENABLE_CMD_BIT },"
)
new_smbx = (
    "\t/*\n"
    "\t * Clear USBIN_SUSPEND_BIT in case the bootloader left USB input\n"
    "\t * suspended across reboot (e.g. Motorola ABL on payton), otherwise\n"
    "\t * the charger comes up in FORCE_DISCHARGE and drains the battery.\n"
    "\t */\n"
    "\t{ .addr = USBIN_CMD_IL,\n"
    "\t  .mask = USBIN_SUSPEND_BIT,\n"
    "\t  .val = 0 },\n"
    "\t{ .addr = CHARGING_ENABLE_CMD,\n"
    "\t  .mask = CHARGING_ENABLE_CMD_BIT,\n"
    "\t  .val = CHARGING_ENABLE_CMD_BIT },"
)
assert old_smbx in txt, "qcom_smbx.c CHARGING_ENABLE_CMD target not found"
smbx_c.write_text(txt.replace(old_smbx, new_smbx, 1))

diff_smbx = subprocess.run(
    ["git", "diff", "drivers/power/supply/qcom_smbx.c"],
    cwd=linux_dir, capture_output=True, text=True, check=True,
).stdout
(patches_dir / "0006-power-supply-qcom_smbx-unsuspend-usbin-on-init.patch").write_text(
    """From: Mainline Moto X4 Port <motox4@mainline.local>
Subject: [PATCH] power: supply: qcom_smbx: clear USBIN_SUSPEND_BIT during hw init

On Motorola SDM630 devices (Moto X4 / payton), the ABL bootloader leaves
USBIN_SUSPEND_BIT set in USBIN_CMD_IL across warm reboots while a USB-C
cable is attached. Because smb_init_seq[] sets CHARGING_ENABLE_CMD_BIT
without clearing USBIN_SUSPEND_BIT, the PM660 charger comes up in
POWER_SUPPLY_CHARGE_BEHAVIOUR_FORCE_DISCHARGE and drains the battery even
while connected to USB power.

Clear USBIN_SUSPEND_BIT in smb_init_seq[] so automatic USB charging works
out of the box on boot.
---
""" + diff_smbx
)
print("Wrote patch 0006 (qcom_smbx.c)")

# ==============================================================================
# 2. Patch drivers/gpu/drm/panel/panel-boe-td4300.c (Patch 0007)
# ==============================================================================
panel_c = linux_dir / "drivers/gpu/drm/panel/panel-boe-td4300.c"
txt = panel_c.read_text()

assert "#include <linux/delay.h>" in txt
txt = txt.replace(
    "#include <linux/delay.h>",
    "#include <linux/backlight.h>\n#include <linux/delay.h>",
    1,
)

old_on_tail = (
    "\tmipi_dsi_dcs_set_display_on_multi(&dsi_ctx);\n"
    "\tmipi_dsi_msleep(&dsi_ctx, 10);\n\n"
    "\treturn dsi_ctx.accum_err;\n"
    "}"
)
new_on_tail = (
    "\treturn dsi_ctx.accum_err;\n"
    "}"
)
assert old_on_tail in txt, "panel-boe-td4300.c boe_td4300_on tail not found"
txt = txt.replace(old_on_tail, new_on_tail, 1)

old_off_head = (
    "static int boe_td4300_off(struct boe_td4300 *ctx)\n"
    "{\n"
    "\tstruct mipi_dsi_multi_context dsi_ctx = { .dsi = ctx->dsi };\n\n"
    "\tmipi_dsi_dcs_set_display_off_multi(&dsi_ctx);\n"
    "\tmipi_dsi_msleep(&dsi_ctx, 35);\n\n"
)
new_off_head = (
    "static int boe_td4300_off(struct boe_td4300 *ctx)\n"
    "{\n"
    "\tstruct mipi_dsi_multi_context dsi_ctx = { .dsi = ctx->dsi };\n\n"
)
assert old_off_head in txt, "panel-boe-td4300.c boe_td4300_off head not found"
txt = txt.replace(old_off_head, new_off_head, 1)

old_funcs = (
    "static const struct drm_panel_funcs boe_td4300_panel_funcs = {\n"
    "\t.prepare = boe_td4300_prepare,\n"
    "\t.unprepare = boe_td4300_unprepare,\n"
    "\t.get_modes = boe_td4300_get_modes,\n"
    "};"
)
new_funcs = (
    "static int boe_td4300_enable(struct drm_panel *panel)\n"
    "{\n"
    "\tstruct boe_td4300 *ctx = to_boe_td4300(panel);\n"
    "\tstruct mipi_dsi_multi_context dsi_ctx = { .dsi = ctx->dsi };\n\n"
    "\t/*\n"
    "\t * Wait one video frame after DPU starts streaming DSI video sync\n"
    "\t * before enabling panel scanout and backlight, preventing 1-2 frames\n"
    "\t * of unsynchronized DDIC static on boot and wake from sleep.\n"
    "\t */\n"
    "\tmsleep(20);\n"
    "\tmipi_dsi_dcs_set_display_on_multi(&dsi_ctx);\n"
    "\tmipi_dsi_msleep(&dsi_ctx, 10);\n\n"
    "\treturn dsi_ctx.accum_err;\n"
    "}\n\n"
    "static int boe_td4300_disable(struct drm_panel *panel)\n"
    "{\n"
    "\tstruct boe_td4300 *ctx = to_boe_td4300(panel);\n"
    "\tstruct mipi_dsi_multi_context dsi_ctx = { .dsi = ctx->dsi };\n\n"
    "\tmipi_dsi_dcs_set_display_off_multi(&dsi_ctx);\n"
    "\tmipi_dsi_msleep(&dsi_ctx, 35);\n\n"
    "\treturn dsi_ctx.accum_err;\n"
    "}\n\n"
    "static const struct drm_panel_funcs boe_td4300_panel_funcs = {\n"
    "\t.prepare = boe_td4300_prepare,\n"
    "\t.enable = boe_td4300_enable,\n"
    "\t.disable = boe_td4300_disable,\n"
    "\t.unprepare = boe_td4300_unprepare,\n"
    "\t.get_modes = boe_td4300_get_modes,\n"
    "};"
)
assert old_funcs in txt, "panel-boe-td4300.c funcs not found"
txt = txt.replace(old_funcs, new_funcs, 1)

old_probe = (
    "\tctx->reset_gpio = devm_gpiod_get(dev, \"reset\", GPIOD_OUT_HIGH);\n"
    "\tif (IS_ERR(ctx->reset_gpio))\n"
    "\t\treturn dev_err_probe(dev, PTR_ERR(ctx->reset_gpio),\n"
    "\t\t\t\t     \"Failed to get reset-gpios\\n\");\n\n"
    "\tctx->dsi = dsi;\n"
    "\tmipi_dsi_set_drvdata(dsi, ctx);\n\n"
    "\tdsi->lanes = 4;\n"
    "\tdsi->format = MIPI_DSI_FMT_RGB888;\n"
    "\tdsi->mode_flags = MIPI_DSI_MODE_VIDEO | MIPI_DSI_MODE_VIDEO_BURST |\n"
    "\t\t\t  MIPI_DSI_CLOCK_NON_CONTINUOUS | MIPI_DSI_MODE_LPM;\n\n"
    "\tctx->panel.prepare_prev_first = true;\n\n"
    "\tret = drm_panel_of_backlight(&ctx->panel);\n"
    "\tif (ret)\n"
    "\t\treturn dev_err_probe(dev, ret, \"Failed to get backlight\\n\");"
)
new_probe = (
    "\tret = drm_panel_of_backlight(&ctx->panel);\n"
    "\tif (ret)\n"
    "\t\treturn dev_err_probe(dev, ret, \"Failed to get backlight\\n\");\n\n"
    "\t/* Blank bootloader-lit WLED before asserting panel hardware reset */\n"
    "\tbacklight_disable(ctx->panel.backlight);\n\n"
    "\tctx->reset_gpio = devm_gpiod_get(dev, \"reset\", GPIOD_OUT_HIGH);\n"
    "\tif (IS_ERR(ctx->reset_gpio))\n"
    "\t\treturn dev_err_probe(dev, PTR_ERR(ctx->reset_gpio),\n"
    "\t\t\t\t     \"Failed to get reset-gpios\\n\");\n\n"
    "\tctx->dsi = dsi;\n"
    "\tmipi_dsi_set_drvdata(dsi, ctx);\n\n"
    "\tdsi->lanes = 4;\n"
    "\tdsi->format = MIPI_DSI_FMT_RGB888;\n"
    "\tdsi->mode_flags = MIPI_DSI_MODE_VIDEO | MIPI_DSI_MODE_VIDEO_BURST |\n"
    "\t\t\t  MIPI_DSI_CLOCK_NON_CONTINUOUS | MIPI_DSI_MODE_LPM;\n\n"
    "\tctx->panel.prepare_prev_first = true;"
)
assert old_probe in txt, "panel-boe-td4300.c probe target not found"
txt = txt.replace(old_probe, new_probe, 1)
panel_c.write_text(txt)

diff_panel = subprocess.run(
    ["git", "diff", "drivers/gpu/drm/panel/panel-boe-td4300.c"],
    cwd=linux_dir, capture_output=True, text=True, check=True,
).stdout
(patches_dir / "0007-drm-panel-boe-td4300-sequence-display-on-with-video-stream.patch").write_text(
    """From: Mainline Moto X4 Port <motox4@mainline.local>
Subject: [PATCH] drm/panel: boe-td4300: sequence DISPLAY_ON/OFF with DSI video stream and blank backlight before reset

Fix two visual static glitches on the Motorola Moto X4 (BOE TD4300 1080p
MIPI DSI video-mode panel):

1. During boot handoff from simpledrm, boe_td4300_probe() asserted the
   panel hardware reset GPIO while the bootloader-enabled PMI8998 WLED
   backlight was still lit. Obtain the backlight first and blank it before
   asserting reset.
2. Sending MIPI_DCS_SET_DISPLAY_ON in .prepare (before DPU enables the DSI
   video timing generator) and MIPI_DCS_SET_DISPLAY_OFF in .unprepare
   (after DPU stops the DSI video stream) caused the video-mode DDIC to
   scan out 1-2 frames of unsynchronized static on modeset and wake from
   sleep. Move DISPLAY_ON/OFF into .enable/.disable while the DSI video
   stream is active.
---
""" + diff_panel
)
print("Wrote patch 0007 (panel-boe-td4300.c)")

# ==============================================================================
# 3. Patch drivers/media/platform/qcom/venus (Complete Patch 0005)
# ==============================================================================
venus_dir = linux_dir / "drivers/media/platform/qcom/venus"

# 3a. core.c
core_c = venus_dir / "core.c"
txt = core_c.read_text()
old = (
    "\tret = venus_reserve_iova_region(dev, &core->iova_state, VENUS_NP_RESERVE_IOVA_START,\n"
    "\t\t\t\t\tVENUS_NP_RESERVE_IOVA_SIZE);"
)
new = (
    "\tret = venus_reserve_iova_region(dev, &core->iova_state, VENUS_NP_RESERVE_IOVA_START,\n"
    "\t\t\t\t\tmax_t(unsigned long, core->res->cp_size,\n"
    "\t\t\t\t\t      VENUS_NP_RESERVE_IOVA_SIZE));"
)
assert old in txt
core_c.write_text(txt.replace(old, new, 1))

# 3b. helpers.c
helpers_c = venus_dir / "helpers.c"
txt = helpers_c.read_text()
old = "\tif (IS_V4(core) || IS_V6(core))\n\t\treturn true;"
new = (
    "\tif (IS_V4(core) || IS_V6(core))\n"
    "\t\treturn true;\n\n"
    "\t/*\n"
    "\t * HFI 1xx/3xx encoder firmware does not implement\n"
    "\t * HFI_PROPERTY_PARAM_BUFFER_ALLOC_MODE and operates in static output\n"
    "\t * buffer mode even when SYS_INIT capabilities list dynamic mode.\n"
    "\t */\n"
    "\tif (inst->session_type == VIDC_SESSION_TYPE_ENC &&\n"
    "\t    (IS_V1(core) || IS_V3(core)))\n"
    "\t\treturn false;"
)
assert old in txt
helpers_c.write_text(txt.replace(old, new, 1))

# 3c. vdec.c
vdec_c = venus_dir / "vdec.c"
txt = vdec_c.read_text()
txt = txt.replace(
    "\t\tif (IS_IRIS2(inst->core) && is_fw_rev_or_older(inst->core, 1, 0, 87))\n"
    "\t\t\tfdata.device_addr = 0;\n"
    "\t\telse\n"
    "\t\t\tfdata.device_addr = 0xdeadb000;",
    "\t\tif (IS_V1(inst->core) || IS_V3(inst->core) ||\n"
    "\t\t    (IS_IRIS2(inst->core) && is_fw_rev_or_older(inst->core, 1, 0, 87)))\n"
    "\t\t\tfdata.device_addr = 0;\n"
    "\t\telse\n"
    "\t\t\tfdata.device_addr = 0xdeadb000;",
    1,
)
txt = txt.replace(
    "\tif (inst->next_buf_last && V4L2_TYPE_IS_CAPTURE(vb->vb2_queue->type) &&\n"
    "\t    inst->codec_state == VENUS_DEC_STATE_DRC) {",
    "\tif (inst->next_buf_last && V4L2_TYPE_IS_CAPTURE(vb->vb2_queue->type) &&\n"
    "\t    (inst->codec_state == VENUS_DEC_STATE_DRC ||\n"
    "\t     inst->codec_state == VENUS_DEC_STATE_STOPPED)) {",
    1,
)
txt = txt.replace(
    "\tvbuf = venus_helper_find_buf(inst, type, tag);\n"
    "\tif (!vbuf) {\n"
    "\t\tvenus_helper_change_dpb_owner(inst, vbuf, type, buf_type, tag);\n"
    "\t\treturn;\n"
    "\t}",
    "\tvbuf = venus_helper_find_buf(inst, type, tag);\n"
    "\tif (!vbuf && type == V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE &&\n"
    "\t    (flags & V4L2_BUF_FLAG_LAST)) {\n"
    "\t\tvbuf = v4l2_m2m_dst_buf_remove(inst->m2m_ctx);\n"
    "\t\tif (!vbuf) {\n"
    "\t\t\tconst struct v4l2_event ev = { .type = V4L2_EVENT_EOS };\n\n"
    "\t\t\tinst->next_buf_last = true;\n"
    "\t\t\tif (inst->codec_state == VENUS_DEC_STATE_DRAIN) {\n"
    "\t\t\t\tinst->drain_active = false;\n"
    "\t\t\t\tinst->codec_state = VENUS_DEC_STATE_STOPPED;\n"
    "\t\t\t}\n"
    "\t\t\tv4l2_event_queue_fh(&inst->fh, &ev);\n"
    "\t\t\treturn;\n"
    "\t\t}\n"
    "\t}\n"
    "\tif (!vbuf) {\n"
    "\t\tvenus_helper_change_dpb_owner(inst, vbuf, type, buf_type, tag);\n"
    "\t\treturn;\n"
    "\t}",
    1,
)
vdec_c.write_text(txt)

# 3d. venc.c
venc_c = venus_dir / "venc.c"
txt = venc_c.read_text()

# NULL EOS input device_addr on V1/V3
old = (
    "\t\tfdata.buffer_type = HFI_BUFFER_INPUT;\n"
    "\t\tfdata.flags |= HFI_BUFFERFLAG_EOS;\n"
    "\t\tfdata.device_addr = 0xdeadb000;"
)
new = (
    "\t\tfdata.buffer_type = HFI_BUFFER_INPUT;\n"
    "\t\tfdata.flags |= HFI_BUFFERFLAG_EOS;\n"
    "\t\tif (IS_V1(inst->core) || IS_V3(inst->core))\n"
    "\t\t\tfdata.device_addr = 0;\n"
    "\t\telse\n"
    "\t\t\tfdata.device_addr = 0xdeadb000;"
)
assert old in txt
txt = txt.replace(old, new, 1)

# Disallow dynamic mid-stream VIDIOC_CREATE_BUFS on static HFI 1xx/3xx CAPTURE queue
old_ioctls = "\t.vidioc_create_bufs = v4l2_m2m_ioctl_create_bufs,"
new_ioctls = "\t.vidioc_create_bufs = venc_create_bufs,"
assert old_ioctls in txt
txt = txt.replace(
    "static const struct v4l2_ioctl_ops venc_ioctl_ops = {",
    "static int venc_create_bufs(struct file *file, void *fh,\n"
    "\t\t\t    struct v4l2_create_buffers *b)\n"
    "{\n"
    "\tstruct venus_inst *inst = to_inst(file);\n\n"
    "\tif (b->format.type == V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE &&\n"
    "\t    (IS_V1(inst->core) || IS_V3(inst->core)))\n"
    "\t\treturn -ENOTTY;\n\n"
    "\treturn v4l2_m2m_ioctl_create_bufs(file, fh, b);\n"
    "}\n\n"
    "static const struct v4l2_ioctl_ops venc_ioctl_ops = {",
    1,
).replace(old_ioctls, new_ioctls, 1)

# Pre-allocate min 8 static CAPTURE buffers on HFI 1xx/3xx so GStreamer mux pipelines never starve
old_cap_min = (
    "\tcase V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE:\n"
    "\t\t*num_planes = inst->fmt_cap->num_planes;\n"
    "\t\t*num_buffers = max(*num_buffers, min);"
)
new_cap_min = (
    "\tcase V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE:\n"
    "\t\tif (IS_V1(core) || IS_V3(core))\n"
    "\t\t\tmin = 8;\n"
    "\t\t*num_planes = inst->fmt_cap->num_planes;\n"
    "\t\t*num_buffers = max(*num_buffers, min);"
)
assert old_cap_min in txt
txt = txt.replace(old_cap_min, new_cap_min, 1)

# Process initial queued buffers once in venc_start_streaming and use no-op device_run like vdec.c
old_start = (
    "\tret = venus_helper_vb2_start_streaming(inst);\n"
    "\tif (ret)\n"
    "\t\tgoto error;\n\n"
    "\tinst->enc_state = VENUS_ENC_STATE_ENCODING;"
)
new_start = (
    "\tret = venus_helper_vb2_start_streaming(inst);\n"
    "\tif (ret)\n"
    "\t\tgoto error;\n\n"
    "\tret = venus_helper_process_initial_cap_bufs(inst);\n"
    "\tif (ret)\n"
    "\t\tgoto error;\n\n"
    "\tret = venus_helper_process_initial_out_bufs(inst);\n"
    "\tif (ret)\n"
    "\t\tgoto error;\n\n"
    "\tinst->enc_state = VENUS_ENC_STATE_ENCODING;"
)
assert old_start in txt
txt = txt.replace(old_start, new_start, 1)

old_m2m_ops = (
    "static const struct v4l2_m2m_ops venc_m2m_ops = {\n"
    "\t.device_run = venus_helper_m2m_device_run,\n"
    "\t.job_abort = venus_helper_m2m_job_abort,\n"
    "};"
)
new_m2m_ops = (
    "static void venc_m2m_device_run(void *priv)\n"
    "{\n"
    "}\n\n"
    "static const struct v4l2_m2m_ops venc_m2m_ops = {\n"
    "\t.device_run = venc_m2m_device_run,\n"
    "\t.job_abort = venus_helper_m2m_job_abort,\n"
    "};"
)
assert old_m2m_ops in txt
txt = txt.replace(old_m2m_ops, new_m2m_ops, 1)

# Deliver V4L2_BUF_FLAG_LAST and V4L2_EVENT_EOS cleanly on STOPPED/DRAIN completion
old_stopped_q = (
    "\tif (inst->enc_state == VENUS_ENC_STATE_STOPPED) {\n"
    "\t\tvbuf->sequence = inst->sequence_cap++;\n"
    "\t\tvbuf->field = V4L2_FIELD_NONE;"
)
new_stopped_q = (
    "\tif (inst->enc_state == VENUS_ENC_STATE_STOPPED && V4L2_TYPE_IS_CAPTURE(vb->vb2_queue->type)) {\n"
    "\t\tvbuf->flags |= V4L2_BUF_FLAG_LAST;\n"
    "\t\tvbuf->sequence = inst->sequence_cap++;\n"
    "\t\tvbuf->field = V4L2_FIELD_NONE;"
)
assert old_stopped_q in txt
txt = txt.replace(old_stopped_q, new_stopped_q, 1)

old_done = (
    "\tvbuf = venus_helper_find_buf(inst, type, tag);\n"
    "\tif (!vbuf)\n"
    "\t\treturn;\n\n"
    "\tvbuf->flags = flags;\n\n"
    "\tif (type == V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE) {\n"
    "\t\tvb = &vbuf->vb2_buf;\n"
    "\t\tvb2_set_plane_payload(vb, 0, bytesused + data_offset);\n"
    "\t\tvb->planes[0].data_offset = data_offset;\n"
    "\t\tvb->timestamp = timestamp_us * NSEC_PER_USEC;\n"
    "\t\tvbuf->sequence = inst->sequence_cap++;\n"
    "\t\tif ((vbuf->flags & V4L2_BUF_FLAG_LAST) &&\n"
    "\t\t    inst->enc_state == VENUS_ENC_STATE_DRAIN) {\n"
    "\t\t\tinst->enc_state = VENUS_ENC_STATE_STOPPED;\n"
    "\t\t}\n"
    "\t} else {"
)
new_done = (
    "\tvbuf = venus_helper_find_buf(inst, type, tag);\n"
    "\tif (!vbuf && type == V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE &&\n"
    "\t    (flags & V4L2_BUF_FLAG_LAST)) {\n"
    "\t\tvbuf = v4l2_m2m_dst_buf_remove(inst->m2m_ctx);\n"
    "\t\tif (!vbuf) {\n"
    "\t\t\tconst struct v4l2_event ev = { .type = V4L2_EVENT_EOS };\n\n"
    "\t\t\tif (inst->enc_state == VENUS_ENC_STATE_DRAIN)\n"
    "\t\t\t\tinst->enc_state = VENUS_ENC_STATE_STOPPED;\n"
    "\t\t\tv4l2_event_queue_fh(&inst->fh, &ev);\n"
    "\t\t\treturn;\n"
    "\t\t}\n"
    "\t}\n"
    "\tif (!vbuf)\n"
    "\t\treturn;\n\n"
    "\tvbuf->flags = flags;\n\n"
    "\tif (type == V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE) {\n"
    "\t\tvb = &vbuf->vb2_buf;\n"
    "\t\tvb2_set_plane_payload(vb, 0, bytesused + data_offset);\n"
    "\t\tvb->planes[0].data_offset = data_offset;\n"
    "\t\tvb->timestamp = timestamp_us * NSEC_PER_USEC;\n"
    "\t\tvbuf->sequence = inst->sequence_cap++;\n"
    "\t\tif (vbuf->flags & V4L2_BUF_FLAG_LAST) {\n"
    "\t\t\tconst struct v4l2_event ev = { .type = V4L2_EVENT_EOS };\n\n"
    "\t\t\tif (inst->enc_state == VENUS_ENC_STATE_DRAIN)\n"
    "\t\t\t\tinst->enc_state = VENUS_ENC_STATE_STOPPED;\n"
    "\t\t\tv4l2_event_queue_fh(&inst->fh, &ev);\n"
    "\t\t}\n"
    "\t} else {"
)
assert old_done in txt
txt = txt.replace(old_done, new_done, 1)
venc_c.write_text(txt)

# 3e. venc_ctrls.c: default H.264 level 4.2 & HEVC level 4.1 so 1080p60 works out of the box without manual -level
venc_ctrls_c = venus_dir / "venc_ctrls.c"
txt = venc_ctrls_c.read_text()
old_hevc_lvl = (
    "\tv4l2_ctrl_new_std_menu(&inst->ctrl_handler, &venc_ctrl_ops,\n"
    "\t\tV4L2_CID_MPEG_VIDEO_HEVC_LEVEL,\n"
    "\t\tV4L2_MPEG_VIDEO_HEVC_LEVEL_6_2,\n"
    "\t\t0, V4L2_MPEG_VIDEO_HEVC_LEVEL_1);"
)
new_hevc_lvl = (
    "\tv4l2_ctrl_new_std_menu(&inst->ctrl_handler, &venc_ctrl_ops,\n"
    "\t\tV4L2_CID_MPEG_VIDEO_HEVC_LEVEL,\n"
    "\t\tV4L2_MPEG_VIDEO_HEVC_LEVEL_6_2,\n"
    "\t\t0, V4L2_MPEG_VIDEO_HEVC_LEVEL_4_1);"
)
old_h264_lvl = (
    "\tv4l2_ctrl_new_std_menu(&inst->ctrl_handler, &venc_ctrl_ops,\n"
    "\t\tV4L2_CID_MPEG_VIDEO_H264_LEVEL,\n"
    "\t\tV4L2_MPEG_VIDEO_H264_LEVEL_5_1,\n"
    "\t\t0, V4L2_MPEG_VIDEO_H264_LEVEL_1_0);"
)
new_h264_lvl = (
    "\tv4l2_ctrl_new_std_menu(&inst->ctrl_handler, &venc_ctrl_ops,\n"
    "\t\tV4L2_CID_MPEG_VIDEO_H264_LEVEL,\n"
    "\t\tV4L2_MPEG_VIDEO_H264_LEVEL_5_1,\n"
    "\t\t0, V4L2_MPEG_VIDEO_H264_LEVEL_4_2);"
)
assert old_hevc_lvl in txt and old_h264_lvl in txt
venc_ctrls_c.write_text(txt.replace(old_hevc_lvl, new_hevc_lvl, 1).replace(old_h264_lvl, new_h264_lvl, 1))

# 3f. hfi_cmds.c
hfi_cmds_c = venus_dir / "hfi_cmds.c"
txt = hfi_cmds_c.read_text()
old_1x = "\tcase HFI_PROPERTY_PARAM_VENC_HDR10_PQ_SEI:\n\t\treturn -ENOTSUPP;"
new_1x = (
    "\tcase HFI_PROPERTY_PARAM_VENC_H264_TRANSFORM_8X8:\n"
    "\tcase HFI_PROPERTY_PARAM_VENC_HDR10_PQ_SEI:\n"
    "\t\treturn -ENOTSUPP;"
)
block_8x8 = (
    "\tcase HFI_PROPERTY_PARAM_VENC_H264_TRANSFORM_8X8: {\n"
    "\t\tstruct hfi_h264_8x8_transform *in = pdata, *tm = prop_data;\n\n"
    "\t\ttm->enable_type = in->enable_type;\n"
    "\t\tpkt->shdr.hdr.size += sizeof(u32) + sizeof(*tm);\n"
    "\t\tbreak;\n"
    "\t}\n"
)
old_3xx = "\tcase HFI_PROPERTY_PARAM_VDEC_CONTINUE_DATA_TRANSFER:\n\t\t/* for 3xx fw version session_continue is used */\n\t\tbreak;"
assert old_1x in txt and ("\n" + block_8x8) in txt and old_3xx in txt
txt = txt.replace(old_1x, new_1x, 1).replace("\n" + block_8x8, "", 1).replace(old_3xx, block_8x8 + old_3xx, 1)
hfi_cmds_c.write_text(txt)

diff_venus = subprocess.run(
    ["git", "diff", "drivers/media/platform/qcom/venus"],
    cwd=linux_dir, capture_output=True, text=True, check=True,
).stdout
(patches_dir / "0005-media-venus-fix-cp-iova-eos-addr-and-3xx-h264-8x8.patch").write_text(
    """From: Mainline Moto X4 Port <motox4@mainline.local>
Subject: [PATCH] media: venus: fix HFI 3xx static enc buffers, m2m double-submit, NULL EOS drain, CP IOVA, and H.264 8x8

Fix upstream bugs in qcom-venus uncovered on SDM630 (Motorola Moto X4,
Venus 4.4 / VIDEO.VE.4.4-00060, HFI_VERSION_3XX):

1. HFI 1xx/3xx static encoder CAPTURE buffer registration & m2m scheduling:
   - Return false in is_dynamic_bufmode() for encoder sessions on HFI 1xx/3xx
     and disallow mid-stream VIDIOC_CREATE_BUFS on CAPTURE so GStreamer
     allocates and registers all static CAPTURE buffers before STREAMON.
   - Process initial queued buffers once in venc_start_streaming() and use a
     no-op venc_m2m_device_run() (matching vdec.c) instead of
     venus_helper_m2m_device_run(), which otherwise re-submitted buffers
     already dispatched by venus_helper_vb2_buf_queue() and triggered a
     firmware assert in VBUF_ReleaseByPtrEx (vbuffer.c:1219).

2. HFI 1xx/3xx EOS input packet & untagged EOS FBD + V4L2_EVENT_EOS:
   - Send device_addr = 0 on IS_V1() || IS_V3() for empty EOS input packets
     so BufferChk(addr, 0) does not underflow.
   - Handle untagged EOS FBD packets (packet_buffer = 0, output_tag = -1)
     and queue V4L2_EVENT_EOS in both vdec_buf_done() and venc_buf_done().

3. CP IOVA reservation: reserve max(res->cp_size, VENUS_NP_RESERVE_IOVA_SIZE)
   in venus_probe() so 0x25800000..0x78ffffff is not allocated to non-pixel
   buffers on SDM630/SDM660.

4. HFI 3xx H.264 8x8 transform & sensible 1080p default codec levels:
   - Move HFI_PROPERTY_PARAM_VENC_H264_TRANSFORM_8X8 to 3xx (and return
     -ENOTSUPP on 1xx).
   - Default H.264 level to 4.2 and HEVC level to 4.1 instead of 1.0/1 so
     1080p60 encoding works when userspace does not explicitly set a level.
---
""" + diff_venus
)
print("Wrote patch 0005 (qcom-venus)")

# ==============================================================================
# 4. Incremental Build of Image.gz, DTB, and Modules
# ==============================================================================
print("Building Image.gz, sdm630-motorola-payton-boe.dtb, and modules...")
subprocess.run(
    [
        "make", "-j12", "ARCH=arm64", "CROSS_COMPILE=aarch64-linux-gnu-",
        "Image.gz", "qcom/sdm630-motorola-payton-boe.dtb", "modules",
    ],
    cwd=linux_dir,
    check=True,
)

krel = (linux_dir / "include/config/kernel.release").read_text().strip()
print("Kernel release:", krel)

# Sync modules.builtin.modinfo into rootfs-bulletproof
for meta in ["modules.builtin", "modules.builtin.modinfo", "modules.order"]:
    src_m = linux_dir / meta
    dst_m = rootfs_initrd / f"lib/modules/{krel}/{meta}"
    if src_m.exists() and dst_m.parent.exists():
        dst_m.write_bytes(src_m.read_bytes())

modules_to_package = [
    "drivers/gpu/drm/msm/msm.ko",
    "drivers/gpu/drm/panel/panel-boe-td4300.ko",
    "drivers/media/platform/qcom/venus/venus-core.ko",
    "drivers/media/platform/qcom/venus/venus-dec.ko",
    "drivers/media/platform/qcom/venus/venus-enc.ko",
]

for rel_ko in modules_to_package:
    src = linux_dir / rel_ko
    name = src.name
    stripped = mod_out / name
    zst = mod_out / f"{name}.zst"
    subprocess.run(["aarch64-linux-gnu-strip", "--strip-debug", "-o", str(stripped), str(src)], check=True)
    subprocess.run(["zstd", "-19", "-f", "-o", str(zst), str(stripped)], check=True)
    initrd_dst = rootfs_initrd / f"lib/modules/{krel}/kernel/{rel_ko}.zst"
    if initrd_dst.parent.exists():
        initrd_dst.write_bytes(zst.read_bytes())
    print(f"Packaged {zst.name}: {zst.stat().st_size} bytes")

# Concatenate Image.gz + sdm630-motorola-payton-boe.dtb and repack boot.img
img_gz = (linux_dir / "arch/arm64/boot/Image.gz").read_bytes()
dtb = (linux_dir / "arch/arm64/boot/dts/qcom/sdm630-motorola-payton-boe.dtb").read_bytes()
(build_dir / "Image.gz-dtb").write_bytes(img_gz + dtb)

subprocess.run(["bash", str(win_root / "scripts/21-build-switchroot-bootimg.sh")], check=True)
print("ALL KERNEL ARTIFACTS BUILT SUCCESSFULLY!")
