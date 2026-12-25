#!/usr/bin/env python3
import subprocess
from pathlib import Path

linux_dir = Path("/home/edward/moto-x4-build/linux")
venus_dir = linux_dir / "drivers/media/platform/qcom/venus"
win_root = Path("/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4")
patch_out = win_root / "patches/0005-media-venus-fix-cp-iova-eos-addr-and-3xx-h264-8x8.patch"
out_dir = win_root / "build/venus-modules"
out_dir.mkdir(parents=True, exist_ok=True)

# Reset drivers/media/platform/qcom/venus for clean idempotent patch generation
subprocess.run(["git", "checkout", "--", "drivers/media/platform/qcom/venus"], cwd=linux_dir, check=True)

# 1. Patch core.c: reserve full res->cp_size CP IOVA region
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
assert old in txt, "core.c venus_reserve_iova_region target not found"
txt = txt.replace(old, new, 1)
core_c.write_text(txt)

# 2. Patch helpers.c: HFI 1xx/3xx encoder uses static CAPTURE buffer registration
helpers_c = venus_dir / "helpers.c"
txt = helpers_c.read_text()
old = (
    "\tif (IS_V4(core) || IS_V6(core))\n"
    "\t\treturn true;"
)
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
assert old in txt, "helpers.c is_dynamic_bufmode target not found"
txt = txt.replace(old, new, 1)
helpers_c.write_text(txt)

# 3. Patch vdec.c: NULL EOS input addr on HFI 1xx/3xx + untagged EOS FBD handling
vdec_c = venus_dir / "vdec.c"
txt = vdec_c.read_text()
old = (
    "\t\tif (IS_IRIS2(inst->core) && is_fw_rev_or_older(inst->core, 1, 0, 87))\n"
    "\t\t\tfdata.device_addr = 0;\n"
    "\t\telse\n"
    "\t\t\tfdata.device_addr = 0xdeadb000;"
)
new = (
    "\t\tif (IS_V1(inst->core) || IS_V3(inst->core) ||\n"
    "\t\t    (IS_IRIS2(inst->core) && is_fw_rev_or_older(inst->core, 1, 0, 87)))\n"
    "\t\t\tfdata.device_addr = 0;\n"
    "\t\telse\n"
    "\t\t\tfdata.device_addr = 0xdeadb000;"
)
assert old in txt, "vdec.c EOS target not found"
txt = txt.replace(old, new, 1)

old = (
    "\tif (inst->next_buf_last && V4L2_TYPE_IS_CAPTURE(vb->vb2_queue->type) &&\n"
    "\t    inst->codec_state == VENUS_DEC_STATE_DRC) {"
)
new = (
    "\tif (inst->next_buf_last && V4L2_TYPE_IS_CAPTURE(vb->vb2_queue->type) &&\n"
    "\t    (inst->codec_state == VENUS_DEC_STATE_DRC ||\n"
    "\t     inst->codec_state == VENUS_DEC_STATE_STOPPED)) {"
)
assert old in txt, "vdec.c next_buf_last target not found"
txt = txt.replace(old, new, 1)

old = (
    "\tvbuf = venus_helper_find_buf(inst, type, tag);\n"
    "\tif (!vbuf) {\n"
    "\t\tvenus_helper_change_dpb_owner(inst, vbuf, type, buf_type, tag);\n"
    "\t\treturn;\n"
    "\t}"
)
new = (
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
    "\t}"
)
assert old in txt, "vdec.c vdec_buf_done target not found"
txt = txt.replace(old, new, 1)
vdec_c.write_text(txt)

# 4. Patch venc.c: NULL EOS input addr on HFI 1xx/3xx + untagged EOS FBD handling
venc_c = venus_dir / "venc.c"
txt = venc_c.read_text()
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
assert old in txt, "venc.c EOS target not found"
txt = txt.replace(old, new, 1)

old = (
    "\tif (inst->enc_state == VENUS_ENC_STATE_STOPPED) {\n"
    "\t\tvbuf->sequence = inst->sequence_cap++;\n"
    "\t\tvbuf->field = V4L2_FIELD_NONE;"
)
new = (
    "\tif (inst->enc_state == VENUS_ENC_STATE_STOPPED && V4L2_TYPE_IS_CAPTURE(vb->vb2_queue->type)) {\n"
    "\t\tvbuf->flags |= V4L2_BUF_FLAG_LAST;\n"
    "\t\tvbuf->sequence = inst->sequence_cap++;\n"
    "\t\tvbuf->field = V4L2_FIELD_NONE;"
)
assert old in txt, "venc.c stopped buf_queue target not found"
txt = txt.replace(old, new, 1)

old = (
    "\tvbuf = venus_helper_find_buf(inst, type, tag);\n"
    "\tif (!vbuf)\n"
    "\t\treturn;"
)
new = (
    "\tvbuf = venus_helper_find_buf(inst, type, tag);\n"
    "\tif (!vbuf && type == V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE &&\n"
    "\t    (flags & V4L2_BUF_FLAG_LAST)) {\n"
    "\t\tvbuf = v4l2_m2m_dst_buf_remove(inst->m2m_ctx);\n"
    "\t\tif (!vbuf) {\n"
    "\t\t\tif (inst->enc_state == VENUS_ENC_STATE_DRAIN)\n"
    "\t\t\t\tinst->enc_state = VENUS_ENC_STATE_STOPPED;\n"
    "\t\t\treturn;\n"
    "\t\t}\n"
    "\t}\n"
    "\tif (!vbuf)\n"
    "\t\treturn;"
)
assert old in txt, "venc.c venc_buf_done target not found"
txt = txt.replace(old, new, 1)
venc_c.write_text(txt)

# 5. Patch hfi_cmds.c: move HFI_PROPERTY_PARAM_VENC_H264_TRANSFORM_8X8 to 3xx & -ENOTSUPP on 1xx
hfi_cmds_c = venus_dir / "hfi_cmds.c"
txt = hfi_cmds_c.read_text()

old_1x = "\tcase HFI_PROPERTY_PARAM_VENC_HDR10_PQ_SEI:\n\t\treturn -ENOTSUPP;"
new_1x = (
    "\tcase HFI_PROPERTY_PARAM_VENC_H264_TRANSFORM_8X8:\n"
    "\tcase HFI_PROPERTY_PARAM_VENC_HDR10_PQ_SEI:\n"
    "\t\treturn -ENOTSUPP;"
)
assert old_1x in txt, "hfi_cmds.c 1x target not found"
txt = txt.replace(old_1x, new_1x, 1)

block_8x8 = (
    "\tcase HFI_PROPERTY_PARAM_VENC_H264_TRANSFORM_8X8: {\n"
    "\t\tstruct hfi_h264_8x8_transform *in = pdata, *tm = prop_data;\n\n"
    "\t\ttm->enable_type = in->enable_type;\n"
    "\t\tpkt->shdr.hdr.size += sizeof(u32) + sizeof(*tm);\n"
    "\t\tbreak;\n"
    "\t}\n"
)
assert "\n" + block_8x8 in txt, "hfi_cmds.c 4xx TRANSFORM_8X8 block not found"
txt = txt.replace("\n" + block_8x8, "", 1)

old_3xx = "\tcase HFI_PROPERTY_PARAM_VDEC_CONTINUE_DATA_TRANSFER:\n\t\t/* for 3xx fw version session_continue is used */\n\t\tbreak;"
new_3xx = block_8x8 + old_3xx
assert old_3xx in txt, "hfi_cmds.c 3xx target not found"
txt = txt.replace(old_3xx, new_3xx, 1)
hfi_cmds_c.write_text(txt)

# Export clean upstream patch
diff = subprocess.run(
    ["git", "diff", "drivers/media/platform/qcom/venus"],
    cwd=linux_dir,
    capture_output=True,
    text=True,
    check=True,
).stdout
header = """From: Mainline Moto X4 Port <motox4@mainline.local>
Subject: [PATCH] media: venus: fix HFI 3xx static enc buffers, NULL EOS drain, CP IOVA, and H.264 8x8

Fix four upstream bugs in qcom-venus uncovered on SDM630 (Motorola Moto X4,
Venus 4.4 / VIDEO.VE.4.4-00060, HFI_VERSION_3XX):

1. HFI 3xx encoder static CAPTURE buffer mode: SYS_INIT advertises
   HFI_BUFFER_MODE_DYNAMIC in BUFFER_ALLOC_MODE_SUPPORTED for the encoder,
   causing is_dynamic_bufmode() to return true and skip
   session_register_bufs(), even though venc never sets dynamic buffer mode
   and HFI 3xx venc_SessionSetProperty does not implement
   HFI_PROPERTY_PARAM_BUFFER_ALLOC_MODE (0x00201008). As soon as CAPTURE
   buffers wrap around and are re-queued to venc_FillThisBuffer, firmware
   asserts in VBUF_ReleaseByPtrEx (vbuffer.c:1219). Return false from
   is_dynamic_bufmode() for encoder sessions on HFI 1xx/3xx.

2. HFI 1xx/3xx EOS input packet & untagged EOS FBD completion: On HFI 3xx
   firmware, BufferChk(addr, len=0) underflows (addr + 0 - 1 < addr) for
   every non-zero address (and 0xdeadb000 exceeds dma_mask on SDM630/660
   and MSM8916/8939/8996/8998), while vDec_EmptyBuffer and
   VenusVencFWValidateBuffer explicitly accept device_addr == 0 for empty
   HFI_BUFFERFLAG_EOS packets. When draining finishes, firmware emits an
   empty FBD with packet_buffer = 0, output_tag = -1, and
   HFI_BUFFERFLAG_EOS, which vdec_buf_done()/venc_buf_done() previously
   dropped because venus_helper_find_buf() returned NULL. Send
   device_addr = 0 on IS_V1() || IS_V3() and deliver V4L2_BUF_FLAG_LAST /
   V4L2_EVENT_EOS when an untagged EOS FBD arrives.

3. CP IOVA reservation: venus_probe() hardcoded VENUS_NP_RESERVE_IOVA_SIZE
   (0x25800000) instead of max(res->cp_size, VENUS_NP_RESERVE_IOVA_SIZE),
   leaving 0x25800000..0x78ffffff unreserved on SDM630/SDM660.

4. HFI 3xx H.264 8x8 transform: venc_set_properties() unconditionally sets
   HFI_PROPERTY_PARAM_VENC_H264_TRANSFORM_8X8 (0x02005025), which Venus 4.4
   supports, but hfi_cmds.c only packetized it in 4xx, failing HFI 3xx/1xx
   H.264 VIDIOC_REQBUFS with -EINVAL. Move it to 3xx and return -ENOTSUPP
   on 1xx.
---
"""
patch_out.write_text(header + diff)
print(f"Wrote patch: {patch_out} ({len(diff)} bytes diff)")

print("Building kernel modules incrementally...")
subprocess.run(
    ["make", "-j12", "ARCH=arm64", "CROSS_COMPILE=aarch64-linux-gnu-", "modules"],
    cwd=linux_dir,
    check=True,
)

for mod in ["venus-core.ko", "venus-dec.ko", "venus-enc.ko"]:
    src = venus_dir / mod
    dst_ko = out_dir / mod
    dst_zst = out_dir / f"{mod}.zst"
    subprocess.run(
        ["aarch64-linux-gnu-strip", "--strip-debug", "-o", str(dst_ko), str(src)],
        check=True,
    )
    subprocess.run(
        ["zstd", "-19", "-f", "-o", str(dst_zst), str(dst_ko)],
        check=True,
    )
    print(f"Packaged {dst_zst.name}: {dst_zst.stat().st_size} bytes")
