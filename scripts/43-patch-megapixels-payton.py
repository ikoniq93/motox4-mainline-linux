#!/usr/bin/env python3
"""
Patch Megapixels 1.8.2 for Qualcomm qcom-camss (SDM630 / Motorola Moto X4 payton):
  1. Native 8-byte RDI DMA row stride alignment (upstream mode.c % 8) for GRBG10P.
  2. Clean Media Controller link setup: reset mutable /dev/media0 links on startup,
     skip immutable links without EINVAL spam.
  3. Synchronous real-time software Auto-Exposure, Auto-Gain (V4L2_CID_ANALOGUE_GAIN + VBLANK),
     and Gray-World Auto-White-Balance for raw Bayer MIPI sensors without on-chip AEC,
     preserving converged exposure/gain across preview <-> full-res capture switches.
  4. 60 FPS 2-stage coarse + fine + parabolic-interpolated CDAF (tap-to-focus + continuous AF)
     driving AK7371 VCM (V4L2_CID_FOCUS_ABSOLUTE) with an OpenGL ES focus reticle.
  5. Adreno 508 GLES preview shader blacklevel clamp + live white-balance gain uniform +
     MIPI CSI-2 RAW10 LSB order + thread-safe shutdown & buffer guards + libtiff 4.5+ CFA fix.
"""
import sys
from pathlib import Path

root = Path(sys.argv[1])


def replace_exact(path: Path, old: str, new: str):
    txt = path.read_text(encoding="utf-8")
    if old not in txt:
        raise RuntimeError(f"Target not found in {path}:\n{old[:200]}")
    if txt.count(old) != 1:
        raise RuntimeError(f"Target matched {txt.count(old)} times in {path}")
    path.write_text(txt.replace(old, new, 1), encoding="utf-8")


# 1. Note: qcom-camss RDI aligns bytesperline to 8 bytes (matching upstream mode.c % 8).

# 2. src/device.h & src/device.c: clean link lookup + immutable check + reset_links
replace_exact(
    root / "src/device.h",
    "int mp_device_get_fd(const MPDevice *device);",
    "int mp_device_get_fd(const MPDevice *device);\nvoid mp_device_reset_links(MPDevice *device);",
)

replace_exact(
    root / "src/device.c",
    """bool
mp_device_setup_entity_link(MPDevice *device,
                            uint32_t source_entity_id,
                            uint32_t sink_entity_id,
                            uint32_t source_index,
                            uint32_t sink_index,
                            bool enabled)
{
        struct media_link_desc link = {};
        link.flags = enabled ? MEDIA_LNK_FL_ENABLED : 0;
        link.source.entity = source_entity_id;
        link.source.index = source_index;
        link.sink.entity = sink_entity_id;
        link.sink.index = sink_index;
        if (xioctl(device->fd, MEDIA_IOC_SETUP_LINK, &link) == -1) {
                errno_printerr("MEDIA_IOC_SETUP_LINK");
                return false;
        }

        return true;
}""",
    """static uint32_t
mp_device_find_entity_pad_id(const MPDevice *device,
                             uint32_t entity_id,
                             uint32_t pad_index)
{
        uint32_t idx = 0;
        for (size_t i = 0; i < device->num_pads; ++i) {
                if (device->pads[i].entity_id == entity_id) {
                        if (idx == pad_index)
                                return device->pads[i].id;
                        ++idx;
                }
        }
        return 0;
}

static bool
mp_device_pad_id_to_entity_index(const MPDevice *device,
                                 uint32_t pad_id,
                                 uint32_t *entity_id,
                                 uint32_t *pad_index)
{
        for (size_t i = 0; i < device->num_pads; ++i) {
                if (device->pads[i].id == pad_id) {
                        uint32_t ent = device->pads[i].entity_id;
                        uint32_t idx = 0;
                        for (size_t j = 0; j < i; ++j) {
                                if (device->pads[j].entity_id == ent)
                                        ++idx;
                        }
                        *entity_id = ent;
                        *pad_index = idx;
                        return true;
                }
        }
        return false;
}

void
mp_device_reset_links(MPDevice *device)
{
        for (size_t i = 0; i < device->num_links; ++i) {
                uint32_t fl = device->links[i].flags;
                if ((fl & MEDIA_LNK_FL_LINK_TYPE) != MEDIA_LNK_FL_DATA_LINK)
                        continue;
                if ((fl & MEDIA_LNK_FL_IMMUTABLE) || !(fl & MEDIA_LNK_FL_ENABLED))
                        continue;

                uint32_t src_ent = 0, src_idx = 0, sink_ent = 0, sink_idx = 0;
                if (!mp_device_pad_id_to_entity_index(
                            device, device->links[i].source_id, &src_ent, &src_idx))
                        continue;
                if (!mp_device_pad_id_to_entity_index(
                            device, device->links[i].sink_id, &sink_ent, &sink_idx))
                        continue;

                struct media_link_desc link = {};
                link.flags = 0;
                link.source.entity = src_ent;
                link.source.index = src_idx;
                link.sink.entity = sink_ent;
                link.sink.index = sink_idx;
                if (xioctl(device->fd, MEDIA_IOC_SETUP_LINK, &link) == 0)
                        device->links[i].flags &= ~MEDIA_LNK_FL_ENABLED;
        }
}

bool
mp_device_setup_entity_link(MPDevice *device,
                            uint32_t source_entity_id,
                            uint32_t sink_entity_id,
                            uint32_t source_index,
                            uint32_t sink_index,
                            bool enabled)
{
        uint32_t src_pad = mp_device_find_entity_pad_id(
                device, source_entity_id, source_index);
        uint32_t sink_pad = mp_device_find_entity_pad_id(
                device, sink_entity_id, sink_index);
        if (!src_pad || !sink_pad)
                return true;

        const struct media_v2_link *existing =
                mp_device_find_link_between(device, src_pad, sink_pad);
        if (!existing)
                return true;
        if (existing->flags & MEDIA_LNK_FL_IMMUTABLE)
                return true;

        struct media_link_desc link = {};
        link.flags = enabled ? MEDIA_LNK_FL_ENABLED : 0;
        link.source.entity = source_entity_id;
        link.source.index = source_index;
        link.sink.entity = sink_entity_id;
        link.sink.index = sink_index;
        if (xioctl(device->fd, MEDIA_IOC_SETUP_LINK, &link) == -1) {
                errno_printerr("MEDIA_IOC_SETUP_LINK");
                return false;
        }

        return true;
}""",
)

# 3. data/debayer.frag + src/gles2_debayer.h + src/gles2_debayer.c:
#    Adreno-safe blacklevel clamp (no inversesqrt NaN) + live white-balance uniform
replace_exact(
    root / "data/debayer.frag",
    """uniform sampler2D texture;
uniform mat3 color_matrix;""",
    """uniform sampler2D texture;
uniform mat3 color_matrix;
uniform float blacklevel;
uniform vec3 wb_gain;""",
)

replace_exact(
    root / "data/debayer.frag",
    """        // Some crude blacklevel correction to make the preview a bit nicer, this
        // should be an uniform
        vec3 corrected = color - 0.02;

        // Apply the color matrices
        // vec3 corrected = color_matrix * color2;

        // Fast SRGB estimate. See https://mimosa-pudica.net/fast-gamma/
        vec3 srgb_color =
                (vec3(1.138) * inversesqrt(corrected) - vec3(0.138)) * corrected;

        // Slow SRGB estimate
        // vec3 srgb_color = pow(color, vec3(1.0 / 2.2));

        gl_FragColor = vec4(srgb_color, 1);""",
    """        vec3 corrected = clamp((color - vec3(blacklevel)) * wb_gain, 0.0001, 1.0);

        // Fast SRGB estimate. See https://mimosa-pudica.net/fast-gamma/
        vec3 srgb_color =
                (vec3(1.138) * inversesqrt(corrected) - vec3(0.138)) * corrected;

        gl_FragColor = vec4(clamp(srgb_color, 0.0, 1.0), 1.0);""",
)

replace_exact(
    root / "src/gles2_debayer.h",
    "void gles2_debayer_process(GLES2Debayer *self, GLuint dst_id, GLuint source_id);",
    "void gles2_debayer_set_wb(GLES2Debayer *self, float r_gain, float g_gain, float b_gain);\n"
    "void gles2_debayer_process(GLES2Debayer *self, GLuint dst_id, GLuint source_id);",
)

replace_exact(
    root / "src/gles2_debayer.c",
    """        GLuint uniform_color_matrix;
        GLuint uniform_row_length;""",
    """        GLuint uniform_color_matrix;
        GLuint uniform_row_length;
        GLuint uniform_blacklevel;
        GLuint uniform_wb_gain;""",
)

replace_exact(
    root / "src/gles2_debayer.c",
    """        self->uniform_color_matrix =
                glGetUniformLocation(self->program, "color_matrix");""",
    """        self->uniform_color_matrix =
                glGetUniformLocation(self->program, "color_matrix");
        self->uniform_blacklevel =
                glGetUniformLocation(self->program, "blacklevel");
        self->uniform_wb_gain =
                glGetUniformLocation(self->program, "wb_gain");""",
)

replace_exact(
    root / "src/gles2_debayer.c",
    """        GLuint padding_bytes =
                mp_pixel_format_width_to_padding(self->format, src_width);
        GLfloat padding_ratio = (float)row_length / (row_length + padding_bytes);
        glUniform1f(self->uniform_padding_ratio, padding_ratio);
}""",
    """        GLuint padding_bytes =
                mp_pixel_format_width_to_padding(self->format, src_width);
        GLfloat padding_ratio = (float)row_length / (row_length + padding_bytes);
        glUniform1f(self->uniform_padding_ratio, padding_ratio);

        float max_val = (mp_pixel_format_bits_per_pixel(self->format) == 10) ?
                                1023.0f :
                                255.0f;
        float bl_norm = blacklevel > 0 ? ((float)blacklevel / max_val) : 0.02f;
        glUniform1f(self->uniform_blacklevel, bl_norm);
        glUniform3f(self->uniform_wb_gain, 1.72f, 1.0f, 1.61f);
}

void
gles2_debayer_set_wb(GLES2Debayer *self, float r_gain, float g_gain, float b_gain)
{
        if (!self)
                return;
        glUseProgram(self->program);
        glUniform3f(self->uniform_wb_gain, r_gain, g_gain, b_gain);
}""",
)

# 4. src/process_pipeline.h & src/process_pipeline.c:
#    libtiff 4.7 fix + MIPI RAW10 LSB order + live AWB AsShotNeutral & GLES preview WB
replace_exact(
    root / "src/process_pipeline.h",
    """        float balance_red;
        float balance_blue;""",
    """        float balance_red;
        float balance_blue;
        float awb_rg;
        float awb_bg;""",
)

replace_exact(
    root / "src/process_pipeline.c",
    "static float balance[3] = { 1.0f, 1.0f, 1.0f };",
    "static float balance[3] = { 1.0f, 1.0f, 1.0f };\n"
    "static float awb_neutral[3] = { 0.58f, 1.0f, 0.62f };",
)

replace_exact(
    root / "src/process_pipeline.c",
    """                /* Extract pixels from packed sensor format */
                pixels[0] = (src_buf[si] << 2) | (src_buf[si + 4] >> 6);
                pixels[1] = (src_buf[si + 1] << 2) | (src_buf[si + 4] >> 4 & 0x03);
                pixels[2] = (src_buf[si + 2] << 2) | (src_buf[si + 4] >> 2 & 0x03);
                pixels[3] = (src_buf[si + 3] << 2) | (src_buf[si + 4] & 0x03);""",
    """                /* Extract pixels from MIPI CSI-2 RAW10 packed format */
                pixels[0] = (src_buf[si] << 2) | (src_buf[si + 4] & 0x03);
                pixels[1] = (src_buf[si + 1] << 2) | (src_buf[si + 4] >> 2 & 0x03);
                pixels[2] = (src_buf[si + 2] << 2) | (src_buf[si + 4] >> 4 & 0x03);
                pixels[3] = (src_buf[si + 3] << 2) | (src_buf[si + 4] >> 6 & 0x03);""",
)

replace_exact(
    root / "src/process_pipeline.c",
    """        gles2_debayer_process(
                gles2_debayer, output_buffer->texture_id, input_texture);""",
    """        if (gles2_debayer) {
                float r_g = 1.0f / fmaxf(awb_neutral[0], 0.25f);
                float b_g = 1.0f / fmaxf(awb_neutral[2], 0.25f);
                float min_c = fminf(1.0f, fminf(r_g, b_g));
                gles2_debayer_set_wb(
                        gles2_debayer, r_g / min_c, 1.0f / min_c, b_g / min_c);
        }
        gles2_debayer_process(
                gles2_debayer, output_buffer->texture_id, input_texture);""",
)

replace_exact(
    root / "src/process_pipeline.c",
    """        static const float neutral[] = { 1.0, 1.0, 1.0 };
        TIFFSetField(tif, TIFFTAG_ASSHOTNEUTRAL, 3, neutral);""",
    """        TIFFSetField(tif, TIFFTAG_ASSHOTNEUTRAL, 3, awb_neutral);""",
)

replace_exact(
    root / "src/process_pipeline.c",
    """#if (TIFFLIB_VERSION > 20230000)
        static const short cfapatterndim[] = { 2, 2 };
        TIFFSetField(tif, TIFFTAG_CFAREPEATPATTERNDIM, 2, cfapatterndim);
        TIFFSetField(tif,
                     DNGTAG_CFAPATTERN,
                     4,
                     mp_pixel_format_cfa_pattern(mode.pixel_format));
#else
        static const short cfapatterndim[] = { 2, 2 };
        TIFFSetField(tif, TIFFTAG_CFAREPEATPATTERNDIM, cfapatterndim);
        TIFFSetField(tif,
                     DNGTAG_CFAPATTERN,
                     4,
                     mp_pixel_format_cfa_pattern(mode.pixel_format));
#endif""",
    """        static const short cfapatterndim[] = { 2, 2 };
        TIFFSetField(tif, TIFFTAG_CFAREPEATPATTERNDIM, cfapatterndim);
        TIFFSetField(tif,
                     DNGTAG_CFAPATTERN,
                     4,
                     mp_pixel_format_cfa_pattern(mode.pixel_format));""",
)

replace_exact(
    root / "src/process_pipeline.c",
    """        balance[0] = state->balance_red;
        balance[2] = state->balance_blue;""",
    """        balance[0] = state->balance_red;
        balance[2] = state->balance_blue;
        if (state->awb_rg > 0.1f && state->awb_bg > 0.1f) {
                awb_neutral[0] = state->awb_rg;
                awb_neutral[1] = 1.0f;
                awb_neutral[2] = state->awb_bg;
        }""",
)

# 5. src/io_pipeline.h, src/main.h, src/io_pipeline.c, & src/main.c:
#    - Reset mutable /dev/media0 links once at startup
#    - Quiet bridge lookup when media-links are present
#    - Real-time software AE/AGC (with dynamic VBLANK extension) & Gray-World AWB
#    - Preserve converged exposure & gain across preview <-> full-res capture switches
#    - 60 FPS Contrast-Detection Autofocus (Tap-to-Focus + Continuous AF + GLES reticle)
replace_exact(
    root / "src/io_pipeline.h",
    "void mp_io_pipeline_focus();",
    "void mp_io_pipeline_focus();\n"
    "void mp_io_pipeline_focus_at(float ui_x, float ui_y, float roi_x, float roi_y);",
)

replace_exact(
    root / "src/main.h",
    "void mp_main_set_zbar_result(MPZBarScanResult *result);",
    "void mp_main_set_zbar_result(MPZBarScanResult *result);\n"
    "void mp_main_set_focus_status(float ui_x, float ui_y, int status);",
)

replace_exact(
    root / "src/io_pipeline.c",
    '#include "flash.h"',
    '#include "flash.h"\n#include "main.h"',
)

replace_exact(
    root / "src/io_pipeline.c",
    """        int gain_ctrl;
        int gain_max;

        bool has_auto_focus_continuous;
        bool has_auto_focus_start;""",
    """        int gain_ctrl;
        int gain_min;
        int gain_max;

        bool has_auto_gain;
        bool has_auto_exposure;
        bool has_vblank;
        int base_vblank;
        int base_vts;
        int cur_vblank;

        int sw_ae_frame;
        bool sw_ae_initialized;
        int sw_exposure;
        int sw_gain;
        bool awb_initialized;
        float awb_rg;
        float awb_bg;

        bool has_focus_abs;
        int focus_min;
        int focus_max;
        int focus_pos;
        int cdaf_phase;
        int cdaf_step;
        int cdaf_wait;
        int cdaf_num_pts;
        int cdaf_pts[10];
        double cdaf_scores[10];
        int cdaf_best_idx;
        double cdaf_best_score;
        double cdaf_locked_score;
        double cdaf_locked_luma;
        int cdaf_idle_ticks;
        int cdaf_change_streak;
        int cdaf_startup_wait;
        bool cdaf_show_ui;
        float cdaf_ui_x;
        float cdaf_ui_y;
        float cdaf_roi_x;
        float cdaf_roi_y;

        bool has_auto_focus_continuous;
        bool has_auto_focus_start;""",
)

replace_exact(
    root / "src/io_pipeline.c",
    """        const struct media_v2_entity *bridge =
                mp_device_find_entity_type(device, MEDIA_ENT_F_VID_IF_BRIDGE);
        if (!bridge) {
                g_printerr("Could not find device bridge entity\\n");
                return -1;
        }""",
    """        const struct media_v2_entity *bridge =
                mp_device_find_entity_type(device, MEDIA_ENT_F_VID_IF_BRIDGE);
        if (!bridge) {
                return -1;
        }""",
)

replace_exact(
    root / "src/io_pipeline.c",
    """                const struct media_v2_entity *bridge = mp_device_find_entity_type(
                        info->device, MEDIA_ENT_F_VID_IF_BRIDGE);
                if (!bridge) {
                        g_printerr("Could not find device bridge entity\\n");
                        bridge = entity;
                }""",
    """                const struct media_v2_entity *bridge = mp_device_find_entity_type(
                        info->device, MEDIA_ENT_F_VID_IF_BRIDGE);
                if (!bridge) {
                        bridge = entity;
                }""",
)

replace_exact(
    root / "src/io_pipeline.c",
    """                MPControl control;
                if (mp_camera_query_control(info->camera, V4L2_CID_GAIN, &control)) {
                        info->gain_ctrl = V4L2_CID_GAIN;
                        info->gain_max = control.max;
                } else if (mp_camera_query_control(
                                   info->camera, V4L2_CID_ANALOGUE_GAIN, &control)) {
                        info->gain_ctrl = V4L2_CID_ANALOGUE_GAIN;
                        info->gain_max = control.max;
                }""",
    """                info->has_auto_gain = mp_camera_query_control(
                        info->camera, V4L2_CID_AUTOGAIN, NULL);
                info->has_auto_exposure = mp_camera_query_control(
                        info->camera, V4L2_CID_EXPOSURE_AUTO, NULL);

                MPControl control;
                if (mp_camera_query_control(info->camera, V4L2_CID_GAIN, &control)) {
                        info->gain_ctrl = V4L2_CID_GAIN;
                        info->gain_min = control.min > 0 ? control.min : 1;
                        info->gain_max = control.max;
                } else if (mp_camera_query_control(
                                   info->camera, V4L2_CID_ANALOGUE_GAIN, &control)) {
                        info->gain_ctrl = V4L2_CID_ANALOGUE_GAIN;
                        info->gain_min = control.min > 0 ? control.min : 32;
                        info->gain_max = control.max;
                }

                info->awb_rg = 0.58f;
                info->awb_bg = 0.62f;
                info->sw_exposure = 1200;
                info->sw_gain = info->gain_min * 2;

                if (mp_camera_query_control(
                            info->camera, V4L2_CID_FOCUS_ABSOLUTE, &control)) {
                        info->has_focus_abs = true;
                        info->focus_min = control.min;
                        info->focus_max = control.max > 0 ? control.max : 1023;
                        info->focus_pos = 280;
                        info->cdaf_roi_x = 0.5f;
                        info->cdaf_roi_y = 0.5f;
                        info->cdaf_ui_x = 0.5f;
                        info->cdaf_ui_y = 0.5f;
                        info->has_auto_focus_start = true;
                }""",
)

replace_exact(
    root / "src/io_pipeline.c",
    """static void
setup(MPPipeline *pipeline, const void *data)
{
        for (size_t i = 0; i < MP_MAX_CAMERAS; ++i) {""",
    """static void update_process_pipeline();

static void
sync_sensor_timing_and_exposure(struct camera_info *info,
                                const MPMode *m,
                                int target_exp,
                                int target_gain)
{
        MPControl vb_ctrl;
        if (mp_camera_query_control(info->camera, V4L2_CID_VBLANK, &vb_ctrl)) {
                info->has_vblank = true;
                info->base_vblank = vb_ctrl.min;
                info->base_vts = (int)m->height + vb_ctrl.min;

                int needed_vts = info->base_vts;
                if (target_exp > 0 && target_exp + 16 > needed_vts)
                        needed_vts = target_exp + 16;

                int max_vts = info->base_vts * 4;
                if (max_vts < 6800)
                        max_vts = 6800;
                if (needed_vts > max_vts)
                        needed_vts = max_vts;

                int needed_vb = needed_vts - (int)m->height;
                if (needed_vb < vb_ctrl.min)
                        needed_vb = vb_ctrl.min;
                if (needed_vb > vb_ctrl.max)
                        needed_vb = vb_ctrl.max;

                mp_camera_control_set_int32(
                        info->camera, V4L2_CID_VBLANK, needed_vb);
                info->cur_vblank = needed_vb;
        }

        if (target_exp > 0) {
                MPControl exp_ctrl;
                int clamped_exp = target_exp;
                if (mp_camera_query_control(
                            info->camera, V4L2_CID_EXPOSURE, &exp_ctrl)) {
                        if (clamped_exp < exp_ctrl.min)
                                clamped_exp = exp_ctrl.min;
                        if (clamped_exp > exp_ctrl.max)
                                clamped_exp = exp_ctrl.max;
                }
                mp_camera_control_set_int32(
                        info->camera, V4L2_CID_EXPOSURE, clamped_exp);
                info->sw_exposure = clamped_exp;
                current_controls.exposure = clamped_exp;
        }

        if (target_gain > 0 && info->gain_ctrl) {
                int clamped_gain = target_gain;
                if (clamped_gain < info->gain_min)
                        clamped_gain = info->gain_min;
                if (clamped_gain > info->gain_max)
                        clamped_gain = info->gain_max;
                mp_camera_control_set_int32(
                        info->camera, info->gain_ctrl, clamped_gain);
                info->sw_gain = clamped_gain;
                current_controls.gain = clamped_gain;
        }
}

static void
run_software_ae_awb(struct camera_info *info, const MPBuffer *buffer)
{
        if (mp_pixel_format_bits_per_pixel(mode.pixel_format) != 10)
                return;

        /* Run every 3rd preview frame (~10-20 Hz) for smooth, low-CPU convergence */
        ++info->sw_ae_frame;
        if (info->sw_ae_initialized && (info->sw_ae_frame % 3 != 0))
                return;

        uint32_t stride =
                mp_pixel_format_width_to_bytes(mode.pixel_format, mode.width) +
                mp_pixel_format_width_to_padding(mode.pixel_format, mode.width);
        uint32_t quad_w = mode.width / 4;
        uint32_t pair_h = mode.height / 2;
        if (quad_w < 16 || pair_h < 16)
                return;

        /* Sample a 32x24 grid across the middle 75% of the frame */
        const float bl = camera->blacklevel > 0 ? (float)camera->blacklevel : 64.0f;
        double sum_y = 0.0;
        int cnt_y = 0;
        double sum_r = 0.0, sum_g = 0.0, sum_b = 0.0;
        int cnt_wb = 0;

        uint32_t x_start = quad_w / 8;
        uint32_t x_end = quad_w - x_start;
        uint32_t y_start = pair_h / 8;
        uint32_t y_end = pair_h - y_start;
        uint32_t x_step = MAX(1, (x_end - x_start) / 32);
        uint32_t y_step = MAX(1, (y_end - y_start) / 24);

        for (uint32_t py = y_start; py < y_end; py += y_step) {
                const uint8_t *r0 = buffer->data + (size_t)(py * 2) * stride;
                const uint8_t *r1 = r0 + stride;
                for (uint32_t qx = x_start; qx < x_end; qx += x_step) {
                        const uint8_t *p0 = r0 + (size_t)qx * 5;
                        const uint8_t *p1 = r1 + (size_t)qx * 5;
                        uint16_t c00 = (p0[0] << 2) | (p0[4] & 0x03);
                        uint16_t c01 = (p0[1] << 2) | ((p0[4] >> 2) & 0x03);
                        uint16_t c10 = (p1[0] << 2) | (p1[4] & 0x03);
                        uint16_t c11 = (p1[1] << 2) | ((p1[4] >> 2) & 0x03);

                        float r, g, b;
                        switch (mode.pixel_format) {
                        case MP_PIXEL_FMT_GBRG10P:
                                g = 0.5f * ((float)c00 + (float)c11);
                                b = (float)c01;
                                r = (float)c10;
                                break;
                        case MP_PIXEL_FMT_GRBG10P:
                                g = 0.5f * ((float)c00 + (float)c11);
                                r = (float)c01;
                                b = (float)c10;
                                break;
                        case MP_PIXEL_FMT_BGGR10P:
                                b = (float)c00;
                                g = 0.5f * ((float)c01 + (float)c10);
                                r = (float)c11;
                                break;
                        default:
                                r = (float)c00;
                                g = 0.5f * ((float)c01 + (float)c10);
                                b = (float)c11;
                                break;
                        }

                        float rl = fmaxf(0.0f, r - bl);
                        float gl = fmaxf(0.0f, g - bl);
                        float blv = fmaxf(0.0f, b - bl);

                        /* Center-weight inner 40% 2x */
                        int w = (qx > quad_w * 3 / 10 && qx < quad_w * 7 / 10 &&
                                 py > pair_h * 3 / 10 && py < pair_h * 7 / 10) ?
                                        2 :
                                        1;
                        sum_y += (double)gl * w;
                        cnt_y += w;

                        /* Exclude clipped highlights and deep shadow noise from AWB */
                        if (r < 950.0f && g < 950.0f && b < 950.0f &&
                            gl > 16.0f && rl > 8.0f && blv > 8.0f) {
                                sum_r += rl;
                                sum_g += gl;
                                sum_b += blv;
                                ++cnt_wb;
                        }
                }
        }

        bool state_dirty = false;

        if (cnt_wb >= 24 && sum_g > 100.0) {
                float rg = (float)(sum_r / sum_g);
                float bg = (float)(sum_b / sum_g);
                if (rg < 0.36f)
                        rg = 0.36f;
                if (rg > 1.05f)
                        rg = 1.05f;
                if (bg < 0.38f)
                        bg = 0.38f;
                if (bg > 1.15f)
                        bg = 1.15f;

                if (!info->awb_initialized) {
                        info->awb_rg = rg;
                        info->awb_bg = bg;
                        info->awb_initialized = true;
                        state_dirty = true;
                } else {
                        float n_rg = 0.80f * info->awb_rg + 0.20f * rg;
                        float n_bg = 0.80f * info->awb_bg + 0.20f * bg;
                        if (fabsf(n_rg - info->awb_rg) > 0.012f ||
                            fabsf(n_bg - info->awb_bg) > 0.012f) {
                                info->awb_rg = n_rg;
                                info->awb_bg = n_bg;
                                state_dirty = true;
                        }
                }
        }

        if (!info->has_auto_exposure && info->cdaf_phase == 0 && cnt_y > 0 &&
            (!current_controls.exposure_is_manual ||
             !current_controls.gain_is_manual)) {
                float y_mean = (float)(sum_y / cnt_y);
                const float y_target = 210.0f;

                if (!info->sw_ae_initialized || y_mean < 180.0f || y_mean > 245.0f) {
                        info->sw_ae_initialized = true;
                        float ratio = y_target / fmaxf(y_mean, 3.0f);
                        if (ratio < 0.45f)
                                ratio = 0.45f;
                        if (ratio > 2.40f)
                                ratio = 2.40f;
                        float step = 1.0f + 0.60f * (ratio - 1.0f);

                        int cur_exp = current_controls.exposure_is_manual ?
                                              (current_controls.exposure > 0 ?
                                                       current_controls.exposure :
                                                       info->sw_exposure) :
                                              (info->sw_exposure > 0 ?
                                                       info->sw_exposure :
                                                       current_controls.exposure);
                        int cur_gain = current_controls.gain_is_manual ?
                                               (current_controls.gain > 0 ?
                                                        current_controls.gain :
                                                        info->sw_gain) :
                                               (info->sw_gain > 0 ?
                                                        info->sw_gain :
                                                        current_controls.gain);
                        int g_min = info->gain_min > 0 ? info->gain_min : 32;
                        int g_max = info->gain_max > 0 ? info->gain_max : 512;
                        int base_exp_max =
                                info->base_vts > 24 ? (info->base_vts - 12) : 1500;
                        int ext_exp_max = MAX(base_exp_max, 4600);
                        int lowlight_exp_max = MAX(ext_exp_max, 6400);

                        double total_ev = (double)cur_exp * (double)cur_gain * step;
                        int new_exp = cur_exp;
                        int new_gain = cur_gain;

                        if (current_controls.exposure_is_manual) {
                                new_gain = (int)round(total_ev / fmax(1, cur_exp));
                        } else if (current_controls.gain_is_manual) {
                                new_exp = (int)round(total_ev / fmax(1, cur_gain));
                                if (new_exp > lowlight_exp_max)
                                        new_exp = lowlight_exp_max;
                        } else {
                                if (total_ev <= (double)base_exp_max * g_min) {
                                        new_gain = g_min;
                                        new_exp = (int)round(total_ev / g_min);
                                } else if (total_ev <=
                                           (double)ext_exp_max * (g_min * 2)) {
                                        new_exp = (int)round(
                                                fmin((double)ext_exp_max,
                                                     total_ev / g_min));
                                        new_gain = (int)round(total_ev /
                                                              fmax(1, new_exp));
                                } else if (total_ev <=
                                           (double)ext_exp_max * g_max) {
                                        new_exp = ext_exp_max;
                                        new_gain = (int)round(total_ev / ext_exp_max);
                                } else {
                                        new_gain = g_max;
                                        new_exp = (int)round(total_ev / g_max);
                                        if (new_exp > lowlight_exp_max)
                                                new_exp = lowlight_exp_max;
                                }
                        }

                        if (new_exp < 8)
                                new_exp = 8;
                        if (new_gain < g_min)
                                new_gain = g_min;
                        if (new_gain > g_max)
                                new_gain = g_max;

                        int needed_vb = info->cur_vblank;
                        bool vb_changed = false;
                        if (info->has_vblank && !current_controls.exposure_is_manual) {
                                int needed_vts = MAX(info->base_vts, new_exp + 16);
                                needed_vb = needed_vts - (int)mode.height;
                                if (needed_vb < info->base_vblank)
                                        needed_vb = info->base_vblank;
                                vb_changed = abs(needed_vb - info->cur_vblank) >= 8;
                        }
                        bool exp_changed = !current_controls.exposure_is_manual &&
                                           abs(new_exp - cur_exp) >= 2;

                        /* Synchronous V4L2 writes (zero fork()): raise VBLANK before EXPOSURE,
                         * lower EXPOSURE before VBLANK so kernel range clamping never truncates. */
                        if (vb_changed && needed_vb >= info->cur_vblank) {
                                mp_camera_control_set_int32(
                                        info->camera, V4L2_CID_VBLANK, needed_vb);
                                info->cur_vblank = needed_vb;
                        }
                        if (exp_changed) {
                                mp_camera_control_set_int32(
                                        info->camera, V4L2_CID_EXPOSURE, new_exp);
                                info->sw_exposure = new_exp;
                                current_controls.exposure = new_exp;
                                state_dirty = true;
                        }
                        if (vb_changed && needed_vb < info->cur_vblank) {
                                mp_camera_control_set_int32(
                                        info->camera, V4L2_CID_VBLANK, needed_vb);
                                info->cur_vblank = needed_vb;
                        }

                        if (!current_controls.gain_is_manual && info->gain_ctrl &&
                            abs(new_gain - cur_gain) >= 1) {
                                mp_camera_control_set_int32(
                                        info->camera, info->gain_ctrl, new_gain);
                                info->sw_gain = new_gain;
                                current_controls.gain = new_gain;
                                state_dirty = true;
                        }
                }
        }

        if (state_dirty)
                update_process_pipeline();
}

static double
measure_bayer_focus(const MPBuffer *buffer,
                    float roi_x,
                    float roi_y,
                    double *out_luma)
{
        if (mp_pixel_format_bits_per_pixel(mode.pixel_format) != 10)
                return 0.0;

        uint32_t stride =
                mp_pixel_format_width_to_bytes(mode.pixel_format, mode.width) +
                mp_pixel_format_width_to_padding(mode.pixel_format, mode.width);
        int quad_w = (int)(mode.width / 4);
        int pair_h = (int)(mode.height / 2);
        if (quad_w < 32 || pair_h < 32)
                return 0.0;

        if (roi_x < 0.16f)
                roi_x = 0.16f;
        if (roi_x > 0.84f)
                roi_x = 0.84f;
        if (roi_y < 0.16f)
                roi_y = 0.16f;
        if (roi_y > 0.84f)
                roi_y = 0.84f;

        int qx0 = MAX(2, (int)((roi_x - 0.13f) * quad_w));
        int qx1 = MIN(quad_w - 3, (int)((roi_x + 0.13f) * quad_w));
        int py0 = MAX(2, (int)((roi_y - 0.13f) * pair_h));
        int py1 = MIN(pair_h - 3, (int)((roi_y + 0.13f) * pair_h));

        const int bl = camera->blacklevel > 0 ? (int)camera->blacklevel : 64;
        const int g_col = (mode.pixel_format == MP_PIXEL_FMT_RGGB10P ||
                           mode.pixel_format == MP_PIXEL_FMT_BGGR10P) ?
                                  1 :
                                  0;
        double hf = 0.0, mf = 0.0, sum_g = 0.0;
        int cnt = 0;

        for (int py = py0; py < py1; py += 2) {
                const uint8_t *r_up =
                        buffer->data + (size_t)((py - 1) * 2) * stride;
                const uint8_t *r0 = buffer->data + (size_t)(py * 2) * stride;
                const uint8_t *r_dn =
                        buffer->data + (size_t)((py + 1) * 2) * stride;

                for (int qx = qx0; qx < qx1; ++qx) {
                        const uint8_t *p0 = r0 + (size_t)qx * 5;
                        const uint8_t *pu = r_up + (size_t)qx * 5;
                        const uint8_t *pd = r_dn + (size_t)qx * 5;

                        int g0 = (p0[g_col] << 2) |
                                 ((p0[4] >> (2 * g_col)) & 0x03);
                        int g1 = (p0[2 + g_col] << 2) |
                                 ((p0[4] >> (2 * (2 + g_col))) & 0x03);
                        int g2 = (p0[5 + g_col] << 2) |
                                 ((p0[9] >> (2 * g_col)) & 0x03);
                        int gu = (pu[g_col] << 2) |
                                 ((pu[4] >> (2 * g_col)) & 0x03);
                        int gd = (pd[g_col] << 2) |
                                 ((pd[4] >> (2 * g_col)) & 0x03);

                        int dh = abs(2 * g1 - g0 - g2);
                        int dv = abs(2 * g0 - gu - gd);
                        int gh = abs(g2 - g0);
                        int gv = abs(gd - gu);

                        if (dh > 12)
                                hf += (double)(dh - 12) * (dh - 12);
                        if (dv > 12)
                                hf += (double)(dv - 12) * (dv - 12);
                        if (gh > 10)
                                mf += (double)(gh - 10) * (gh - 10);
                        if (gv > 10)
                                mf += (double)(gv - 10) * (gv - 10);

                        sum_g += MAX(0, g0 - bl);
                        ++cnt;
                }
        }

        double mean_g = cnt > 0 ? (sum_g / cnt) : 1.0;
        if (out_luma)
                *out_luma = mean_g;

        double norm = fmax(mean_g * mean_g, 400.0) * MAX(cnt, 1);
        return ((hf + 0.35 * mf) / norm) * 10000.0;
}

static void
cdaf_begin_sweep(struct camera_info *info,
                 float ui_x,
                 float ui_y,
                 float roi_x,
                 float roi_y,
                 bool show_ui)
{
        if (!info->has_focus_abs)
                return;

        static const int coarse_dac[8] = { 60, 170, 280, 390, 500, 610, 720, 830 };
        info->cdaf_ui_x = ui_x;
        info->cdaf_ui_y = ui_y;
        info->cdaf_roi_x = roi_x;
        info->cdaf_roi_y = roi_y;
        info->cdaf_show_ui = show_ui;
        info->cdaf_phase = 1;
        info->cdaf_step = 0;
        info->cdaf_num_pts = 8;
        info->cdaf_best_idx = 0;
        info->cdaf_best_score = -1.0;
        for (int i = 0; i < 8; ++i) {
                info->cdaf_pts[i] = CLAMP(coarse_dac[i],
                                          info->focus_min,
                                          info->focus_max);
                info->cdaf_scores[i] = 0.0;
        }

        mp_camera_control_set_int32(
                info->camera, V4L2_CID_FOCUS_ABSOLUTE, info->cdaf_pts[0]);
        info->focus_pos = info->cdaf_pts[0];
        info->cdaf_wait = 3;

        if (show_ui)
                mp_main_set_focus_status(ui_x, ui_y, 1);
}

static void
cdaf_start_fine(struct camera_info *info)
{
        int center = info->cdaf_pts[info->cdaf_best_idx];
        info->cdaf_phase = 2;
        info->cdaf_step = 0;
        info->cdaf_num_pts = 5;
        info->cdaf_best_idx = 0;
        info->cdaf_best_score = -1.0;

        for (int i = 0; i < 5; ++i) {
                int p = center + (i - 2) * 28;
                info->cdaf_pts[i] = CLAMP(p, info->focus_min, info->focus_max);
                info->cdaf_scores[i] = 0.0;
        }

        mp_camera_control_set_int32(
                info->camera, V4L2_CID_FOCUS_ABSOLUTE, info->cdaf_pts[0]);
        info->focus_pos = info->cdaf_pts[0];
        info->cdaf_wait = 2;
}

static void
run_software_cdaf(struct camera_info *info, const MPBuffer *buffer)
{
        if (!info->has_focus_abs)
                return;

        if (info->cdaf_startup_wait > 0) {
                --info->cdaf_startup_wait;
                if (info->cdaf_startup_wait == 0 && info->cdaf_phase == 0) {
                        cdaf_begin_sweep(info, 0.5f, 0.5f, 0.5f, 0.5f, true);
                        return;
                }
        }

        if (info->cdaf_phase == 0) {
                ++info->cdaf_idle_ticks;
                if (info->cdaf_idle_ticks % 15 != 0 ||
                    info->cdaf_locked_score <= 0.0)
                        return;

                double cur_luma = 0.0;
                double cur_score = measure_bayer_focus(
                        buffer, info->cdaf_roi_x, info->cdaf_roi_y, &cur_luma);
                bool defocus = cur_score < info->cdaf_locked_score * 0.55;
                bool luma_shift =
                        fabs(cur_luma - info->cdaf_locked_luma) >
                        fmax(28.0, info->cdaf_locked_luma * 0.35);

                if (defocus || luma_shift) {
                        ++info->cdaf_change_streak;
                        if (info->cdaf_change_streak >= 3) {
                                info->cdaf_change_streak = 0;
                                cdaf_begin_sweep(info,
                                                 info->cdaf_ui_x,
                                                 info->cdaf_ui_y,
                                                 info->cdaf_roi_x,
                                                 info->cdaf_roi_y,
                                                 false);
                        }
                } else {
                        info->cdaf_change_streak = 0;
                }
                return;
        }

        if (info->cdaf_wait > 0) {
                --info->cdaf_wait;
                return;
        }

        double luma = 0.0;
        double score = measure_bayer_focus(
                buffer, info->cdaf_roi_x, info->cdaf_roi_y, &luma);
        int idx = info->cdaf_step;
        info->cdaf_scores[idx] = score;
        if (score > info->cdaf_best_score) {
                info->cdaf_best_score = score;
                info->cdaf_best_idx = idx;
        }

        if (info->cdaf_phase == 1) {
                bool passed_peak =
                        (idx >= 3 && info->cdaf_best_idx <= idx - 2 &&
                         score < info->cdaf_best_score * 0.58 &&
                         info->cdaf_scores[idx - 1] <
                                 info->cdaf_best_score * 0.80);
                if (idx + 1 >= info->cdaf_num_pts || passed_peak) {
                        cdaf_start_fine(info);
                        return;
                }
                ++info->cdaf_step;
                int next_pos = info->cdaf_pts[info->cdaf_step];
                mp_camera_control_set_int32(
                        info->camera, V4L2_CID_FOCUS_ABSOLUTE, next_pos);
                info->focus_pos = next_pos;
                info->cdaf_wait = 2;
                return;
        }

        if (idx + 1 < info->cdaf_num_pts) {
                ++info->cdaf_step;
                int next_pos = info->cdaf_pts[info->cdaf_step];
                mp_camera_control_set_int32(
                        info->camera, V4L2_CID_FOCUS_ABSOLUTE, next_pos);
                info->focus_pos = next_pos;
                info->cdaf_wait = 2;
                return;
        }

        int k = info->cdaf_best_idx;
        int final_pos = info->cdaf_pts[k];
        if (k > 0 && k + 1 < info->cdaf_num_pts) {
                double s_l = info->cdaf_scores[k - 1];
                double s_c = info->cdaf_scores[k];
                double s_r = info->cdaf_scores[k + 1];
                double denom = s_l - 2.0 * s_c + s_r;
                if (denom < -1e-6) {
                        double delta = 0.5 * (s_l - s_r) / denom;
                        if (delta < -0.5)
                                delta = -0.5;
                        if (delta > 0.5)
                                delta = 0.5;
                        final_pos += (int)round(delta * 28.0);
                }
        }
        final_pos = CLAMP(final_pos, info->focus_min, info->focus_max);
        mp_camera_control_set_int32(
                info->camera, V4L2_CID_FOCUS_ABSOLUTE, final_pos);
        info->focus_pos = final_pos;
        info->cdaf_locked_score = info->cdaf_best_score;
        info->cdaf_locked_luma = luma;
        info->cdaf_phase = 0;
        info->cdaf_change_streak = 0;
        printf("CDAF locked focus at DAC=%d (score=%.2f)\\n",
               final_pos,
               info->cdaf_best_score);
        fflush(stdout);

        if (info->cdaf_show_ui)
                mp_main_set_focus_status(info->cdaf_ui_x, info->cdaf_ui_y, 2);
}

static void
setup(MPPipeline *pipeline, const void *data)
{
        /* Reset all mutable media links once before opening cameras */
        MPDeviceList *init_list = mp_device_list_new();
        for (MPDeviceList *it = init_list; it != NULL;
             it = mp_device_list_next(it)) {
                mp_device_reset_links(mp_device_list_get(it));
        }
        mp_device_list_free(init_list);

        for (size_t i = 0; i < MP_MAX_CAMERAS; ++i) {""",
)

replace_exact(
    root / "src/io_pipeline.c",
    """void
mp_io_pipeline_stop()
{
        if (capture_source) {
                g_source_destroy(capture_source);
        }

        clean_cameras();

        mp_pipeline_free(pipeline);

        mp_process_pipeline_stop();
}""",
    """static void
stop_io_cb(MPPipeline *pl, const void *data)
{
        if (capture_source) {
                g_source_destroy(capture_source);
                capture_source = NULL;
        }
        if (camera) {
                struct camera_info *info = &cameras[camera->index];
                if (info->camera && mp_camera_is_capturing(info->camera)) {
                        mp_camera_stop_capture(info->camera);
                }
        }
}

void
mp_io_pipeline_stop()
{
        if (!pipeline)
                return;

        mp_pipeline_invoke(pipeline, stop_io_cb, NULL, 0);
        mp_pipeline_sync(pipeline);
        mp_process_pipeline_sync();
        mp_process_pipeline_stop();

        mp_pipeline_invoke(pipeline, (MPPipelineCallback)clean_cameras, NULL, 0);
        mp_pipeline_free(pipeline);
        pipeline = NULL;
}""",
)

replace_exact(
    root / "src/io_pipeline.c",
    """static void
release_buffer(MPPipeline *pipeline, const uint32_t *buffer_index)
{
        struct camera_info *info = &cameras[camera->index];

        mp_camera_release_buffer(info->camera, *buffer_index);
}

void
mp_io_pipeline_release_buffer(uint32_t buffer_index)
{
        mp_pipeline_invoke(pipeline,
                           (MPPipelineCallback)release_buffer,
                           &buffer_index,
                           sizeof(uint32_t));
}""",
    """static void
release_buffer(MPPipeline *pipeline, const uint32_t *buffer_index)
{
        if (!camera)
                return;
        struct camera_info *info = &cameras[camera->index];
        if (!info->camera)
                return;

        mp_camera_release_buffer(info->camera, *buffer_index);
}

void
mp_io_pipeline_release_buffer(uint32_t buffer_index)
{
        if (!pipeline)
                return;
        mp_pipeline_invoke(pipeline,
                           (MPPipelineCallback)release_buffer,
                           &buffer_index,
                           sizeof(uint32_t));
}""",
)

replace_exact(
    root / "src/io_pipeline.c",
    """        // Grab the latest control values
        if (!current_controls.gain_is_manual) {
                current_controls.gain =
                        mp_camera_control_get_int32(info->camera, info->gain_ctrl);
        }
        if (!current_controls.exposure_is_manual) {
                current_controls.exposure =
                        mp_camera_control_get_int32(info->camera, V4L2_CID_EXPOSURE);
        }""",
    """        // Grab the latest control values
        if (!current_controls.gain_is_manual && info->has_auto_gain) {
                current_controls.gain =
                        mp_camera_control_get_int32(info->camera, info->gain_ctrl);
        } else if (!current_controls.gain_is_manual && current_controls.gain == 0) {
                current_controls.gain = info->sw_gain;
        }
        if (!current_controls.exposure_is_manual && info->has_auto_exposure) {
                current_controls.exposure =
                        mp_camera_control_get_int32(info->camera, V4L2_CID_EXPOSURE);
        } else if (!current_controls.exposure_is_manual &&
                   current_controls.exposure == 0) {
                current_controls.exposure = info->sw_exposure;
        }""",
)

replace_exact(
    root / "src/io_pipeline.c",
    """static void
focus(MPPipeline *pipeline, const void *data)
{
        want_focus = true;
}""",
    """struct focus_req {
        float ui_x;
        float ui_y;
        float roi_x;
        float roi_y;
};

static void
focus_at_cb(MPPipeline *pipeline, const struct focus_req *req)
{
        if (!camera || captures_remaining > 0)
                return;
        struct camera_info *info = &cameras[camera->index];
        if (info->has_focus_abs) {
                cdaf_begin_sweep(
                        info, req->ui_x, req->ui_y, req->roi_x, req->roi_y, true);
        } else {
                want_focus = true;
        }
}

void
mp_io_pipeline_focus_at(float ui_x, float ui_y, float roi_x, float roi_y)
{
        struct focus_req req = {
                .ui_x = ui_x,
                .ui_y = ui_y,
                .roi_x = roi_x,
                .roi_y = roi_y,
        };
        mp_pipeline_invoke(pipeline,
                           (MPPipelineCallback)focus_at_cb,
                           &req,
                           sizeof(struct focus_req));
}

static void
focus(MPPipeline *pipeline, const void *data)
{
        struct focus_req req = { 0.5f, 0.5f, 0.5f, 0.5f };
        focus_at_cb(pipeline, &req);
}""",
)

replace_exact(
    root / "src/io_pipeline.c",
    """                .balance_red = balance_red,
                .balance_blue = balance_blue,""",
    """                .balance_red = balance_red,
                .balance_blue = balance_blue,
                .awb_rg = info->awb_rg,
                .awb_bg = info->awb_bg,""",
)

replace_exact(
    root / "src/io_pipeline.c",
    """        // Disable the autogain/exposure while taking the burst
        mp_camera_control_set_int32(info->camera, V4L2_CID_AUTOGAIN, 0);
        mp_camera_control_set_int32(
                info->camera, V4L2_CID_EXPOSURE_AUTO, V4L2_EXPOSURE_MANUAL);

        // Get current gain to calculate a burst length;
        // with low gain there's 3, with the max automatic gain of the ov5640
        // the value seems to be 248 which creates a 5 frame burst
        // for manual gain you can go up to 11 frames
        gain = mp_camera_control_get_int32(info->camera, V4L2_CID_GAIN);
        gain_norm = (float)gain / (float)info->gain_max;
        burst_length = (int)fmax(sqrt(gain_norm) * 10, 2) + 1;
        captures_remaining = burst_length;

        // Change camera mode for capturing
        mp_process_pipeline_sync();
        mp_camera_stop_capture(info->camera);

        mode = camera->capture_mode;
        if (camera->num_media_links)
                mp_setup_media_link_pad_formats(dev_info,
                                                camera->media_links,
                                                camera->num_media_links,
                                                &mode);
        mp_camera_set_mode(info->camera, &mode);
        just_switched_mode = true;""",
    """        if (info->has_focus_abs && info->cdaf_phase != 0) {
                int best_pos = info->cdaf_pts[info->cdaf_best_idx];
                mp_camera_control_set_int32(
                        info->camera, V4L2_CID_FOCUS_ABSOLUTE, best_pos);
                info->focus_pos = best_pos;
                info->cdaf_phase = 0;
                mp_main_set_focus_status(info->cdaf_ui_x, info->cdaf_ui_y, 0);
        }

        int saved_exp = current_controls.exposure_is_manual ?
                                (current_controls.exposure > 0 ?
                                         current_controls.exposure :
                                         info->sw_exposure) :
                                (info->sw_exposure > 0 ?
                                         info->sw_exposure :
                                         current_controls.exposure);
        int saved_gain = current_controls.gain_is_manual ?
                                 (current_controls.gain > 0 ?
                                          current_controls.gain :
                                          info->sw_gain) :
                                 (info->sw_gain > 0 ?
                                          info->sw_gain :
                                          current_controls.gain);

        // Disable the autogain/exposure while taking the burst
        if (info->has_auto_gain)
                mp_camera_control_set_int32(info->camera, V4L2_CID_AUTOGAIN, 0);
        if (info->has_auto_exposure)
                mp_camera_control_set_int32(info->camera,
                                            V4L2_CID_EXPOSURE_AUTO,
                                            V4L2_EXPOSURE_MANUAL);

        gain = saved_gain > 0 ? (uint32_t)saved_gain : 32;
        gain_norm = info->gain_max > 0 ? ((float)gain / (float)info->gain_max) : 0.1f;
        burst_length = (gain_norm > 0.35f) ? 3 : 2;
        captures_remaining = burst_length;

        // Change camera mode for capturing
        mp_process_pipeline_sync();
        mp_camera_stop_capture(info->camera);

        mode = camera->capture_mode;
        if (camera->num_media_links)
                mp_setup_media_link_pad_formats(dev_info,
                                                camera->media_links,
                                                camera->num_media_links,
                                                &mode);
        mp_camera_set_mode(info->camera, &mode);
        sync_sensor_timing_and_exposure(info, &mode, saved_exp, saved_gain);
        just_switched_mode = true;""",
)

replace_exact(
    root / "src/io_pipeline.c",
    """        if (current_controls.gain_is_manual != desired_controls.gain_is_manual) {
                mp_camera_control_set_bool_bg(info->camera,
                                              V4L2_CID_AUTOGAIN,
                                              !desired_controls.gain_is_manual);
        }

        if (desired_controls.gain_is_manual &&
            current_controls.gain != desired_controls.gain) {
                mp_camera_control_set_int32_bg(
                        info->camera, info->gain_ctrl, desired_controls.gain);
        }

        if (current_controls.exposure_is_manual !=
            desired_controls.exposure_is_manual) {
                mp_camera_control_set_int32_bg(info->camera,
                                               V4L2_CID_EXPOSURE_AUTO,
                                               desired_controls.exposure_is_manual ?
                                                       V4L2_EXPOSURE_MANUAL :
                                                       V4L2_EXPOSURE_AUTO);
        }

        if (desired_controls.exposure_is_manual &&
            current_controls.exposure != desired_controls.exposure) {
                mp_camera_control_set_int32_bg(
                        info->camera, V4L2_CID_EXPOSURE, desired_controls.exposure);
        }

        current_controls = desired_controls;""",
    """        if (info->has_auto_gain &&
            current_controls.gain_is_manual != desired_controls.gain_is_manual) {
                mp_camera_control_set_bool(info->camera,
                                           V4L2_CID_AUTOGAIN,
                                           !desired_controls.gain_is_manual);
        }

        if (desired_controls.gain_is_manual &&
            current_controls.gain != desired_controls.gain) {
                int g = MAX(info->gain_min, desired_controls.gain);
                mp_camera_control_set_int32(info->camera, info->gain_ctrl, g);
                info->sw_gain = g;
        }

        if (info->has_auto_exposure &&
            current_controls.exposure_is_manual !=
                    desired_controls.exposure_is_manual) {
                mp_camera_control_set_int32(info->camera,
                                            V4L2_CID_EXPOSURE_AUTO,
                                            desired_controls.exposure_is_manual ?
                                                    V4L2_EXPOSURE_MANUAL :
                                                    V4L2_EXPOSURE_AUTO);
        }

        if (desired_controls.exposure_is_manual &&
            current_controls.exposure != desired_controls.exposure) {
                if (info->has_vblank) {
                        int needed_vts =
                                MAX(info->base_vts, desired_controls.exposure + 16);
                        int needed_vb =
                                MAX(info->base_vblank, needed_vts - (int)mode.height);
                        if (needed_vb != info->cur_vblank) {
                                mp_camera_control_set_int32(
                                        info->camera, V4L2_CID_VBLANK, needed_vb);
                                info->cur_vblank = needed_vb;
                        }
                }
                mp_camera_control_set_int32(
                        info->camera, V4L2_CID_EXPOSURE, desired_controls.exposure);
                info->sw_exposure = desired_controls.exposure;
        }

        current_controls = desired_controls;
        if (!desired_controls.exposure_is_manual && !info->has_auto_exposure)
                current_controls.exposure = info->sw_exposure;
        if (!desired_controls.gain_is_manual && !info->has_auto_gain)
                current_controls.gain = info->sw_gain;""",
)

replace_exact(
    root / "src/io_pipeline.c",
    """                        if (image_is_blank) {
                                ++blank_frame_count;
                                return;
                        }""",
    """                        if (image_is_blank) {
                                ++blank_frame_count;
                                if (camera && cameras[camera->index].camera) {
                                        mp_camera_release_buffer(
                                                cameras[camera->index].camera,
                                                buffer.index);
                                }
                                return;
                        }""",
)

replace_exact(
    root / "src/io_pipeline.c",
    """        // Send the image off for processing
        mp_process_pipeline_process_image(buffer);""",
    """        if (captures_remaining == 0) {
                run_software_cdaf(&cameras[camera->index], &buffer);
                run_software_ae_awb(&cameras[camera->index], &buffer);
        }

        // Send the image off for processing
        mp_process_pipeline_process_image(buffer);""",
)

replace_exact(
    root / "src/io_pipeline.c",
    """                        // Restore the auto exposure and gain if needed
                        if (!current_controls.exposure_is_manual) {
                                mp_camera_control_set_int32_bg(
                                        info->camera,
                                        V4L2_CID_EXPOSURE_AUTO,
                                        V4L2_EXPOSURE_AUTO);
                        }

                        if (!current_controls.gain_is_manual) {
                                mp_camera_control_set_bool_bg(
                                        info->camera, V4L2_CID_AUTOGAIN, true);
                        }

                        // Go back to preview mode
                        mp_process_pipeline_sync();
                        mp_camera_stop_capture(info->camera);

                        mode = camera->preview_mode;
                        if (camera->num_media_links)
                                mp_setup_media_link_pad_formats(
                                        dev_info,
                                        camera->media_links,
                                        camera->num_media_links,
                                        &mode);
                        mp_camera_set_mode(info->camera, &mode);
                        just_switched_mode = true;""",
    """                        if (info->has_focus_abs && info->cdaf_phase != 0) {
                int best_pos = info->cdaf_pts[info->cdaf_best_idx];
                mp_camera_control_set_int32(
                        info->camera, V4L2_CID_FOCUS_ABSOLUTE, best_pos);
                info->focus_pos = best_pos;
                info->cdaf_phase = 0;
                mp_main_set_focus_status(info->cdaf_ui_x, info->cdaf_ui_y, 0);
        }

        int saved_exp = current_controls.exposure_is_manual ?
                                                (current_controls.exposure > 0 ?
                                                         current_controls.exposure :
                                                         info->sw_exposure) :
                                                (info->sw_exposure > 0 ?
                                                         info->sw_exposure :
                                                         current_controls.exposure);
                        int saved_gain = current_controls.gain_is_manual ?
                                                 (current_controls.gain > 0 ?
                                                          current_controls.gain :
                                                          info->sw_gain) :
                                                 (info->sw_gain > 0 ?
                                                          info->sw_gain :
                                                          current_controls.gain);

                        // Restore the auto exposure and gain if needed
                        if (!current_controls.exposure_is_manual &&
                            info->has_auto_exposure) {
                                mp_camera_control_set_int32_bg(
                                        info->camera,
                                        V4L2_CID_EXPOSURE_AUTO,
                                        V4L2_EXPOSURE_AUTO);
                        }

                        if (!current_controls.gain_is_manual &&
                            info->has_auto_gain) {
                                mp_camera_control_set_bool_bg(
                                        info->camera, V4L2_CID_AUTOGAIN, true);
                        }

                        // Go back to preview mode
                        mp_process_pipeline_sync();
                        mp_camera_stop_capture(info->camera);

                        mode = camera->preview_mode;
                        if (camera->num_media_links)
                                mp_setup_media_link_pad_formats(
                                        dev_info,
                                        camera->media_links,
                                        camera->num_media_links,
                                        &mode);
                        mp_camera_set_mode(info->camera, &mode);
                        sync_sensor_timing_and_exposure(
                                info, &mode, saved_exp, saved_gain);
                        just_switched_mode = true;""",
)

replace_exact(
    root / "src/io_pipeline.c",
    """                        mode = camera->preview_mode;
                        if (camera->num_media_links)
                                mp_setup_media_link_pad_formats(
                                        dev_info,
                                        camera->media_links,
                                        camera->num_media_links,
                                        &mode);
                        mp_camera_set_mode(info->camera, &mode);

                        mp_camera_start_capture(info->camera);
                        capture_source = mp_pipeline_add_capture_source(
                                pipeline, info->camera, on_frame, NULL);

                        current_controls.gain_is_manual =
                                mp_camera_control_get_bool(info->camera,
                                                           V4L2_CID_AUTOGAIN) == 0;
                        current_controls.gain = mp_camera_control_get_int32(
                                info->camera, info->gain_ctrl);

                        current_controls.exposure_is_manual =
                                mp_camera_control_get_int32(
                                        info->camera, V4L2_CID_EXPOSURE_AUTO) ==
                                V4L2_EXPOSURE_MANUAL;
                        current_controls.exposure = mp_camera_control_get_int32(
                                info->camera, V4L2_CID_EXPOSURE);""",
    """                        mode = camera->preview_mode;
                        if (camera->num_media_links)
                                mp_setup_media_link_pad_formats(
                                        dev_info,
                                        camera->media_links,
                                        camera->num_media_links,
                                        &mode);
                        mp_camera_set_mode(info->camera, &mode);

                        int init_exp = current_controls.exposure_is_manual ?
                                               desired_controls.exposure :
                                               info->sw_exposure;
                        int init_gain = current_controls.gain_is_manual ?
                                                desired_controls.gain :
                                                info->sw_gain;
                        sync_sensor_timing_and_exposure(
                                info, &mode, init_exp, init_gain);

                        mp_camera_start_capture(info->camera);
                        capture_source = mp_pipeline_add_capture_source(
                                pipeline, info->camera, on_frame, NULL);

                        if (info->has_focus_abs) {
                                info->cdaf_phase = 0;
                                info->cdaf_startup_wait = 12;
                        } else {
                                mp_main_set_focus_status(0.5f, 0.5f, 0);
                        }

                        if (info->has_auto_gain) {
                                current_controls.gain_is_manual =
                                        mp_camera_control_get_bool(
                                                info->camera, V4L2_CID_AUTOGAIN) == 0;
                                current_controls.gain = mp_camera_control_get_int32(
                                        info->camera, info->gain_ctrl);
                        } else {
                                current_controls.gain_is_manual =
                                        desired_controls.gain_is_manual;
                                current_controls.gain = init_gain;
                        }

                        if (info->has_auto_exposure) {
                                current_controls.exposure_is_manual =
                                        mp_camera_control_get_int32(
                                                info->camera,
                                                V4L2_CID_EXPOSURE_AUTO) ==
                                        V4L2_EXPOSURE_MANUAL;
                                current_controls.exposure =
                                        mp_camera_control_get_int32(
                                                info->camera, V4L2_CID_EXPOSURE);
                        } else {
                                current_controls.exposure_is_manual =
                                        desired_controls.exposure_is_manual;
                                current_controls.exposure = init_exp;
                        }""",
)

# 6. src/camera.c & src/main.c:
#    - Guard stale asynchronous release_buffer() calls across preview<->capture switches
#    - Always stop io_pipeline cleanly on application shutdown
replace_exact(
    root / "src/camera.c",
    """        struct video_buffer buffers[MAX_VIDEO_BUFFERS];
        uint32_t num_buffers;""",
    """        struct video_buffer buffers[MAX_VIDEO_BUFFERS];
        bool buffer_dequeued[MAX_VIDEO_BUFFERS];
        uint32_t num_buffers;""",
)

replace_exact(
    root / "src/camera.c",
    """                // Queue the buffer for capture
                if (xioctl(camera->video_fd, VIDIOC_QBUF, &buf) == -1) {
                        errno_printerr("VIDIOC_QBUF");
                        goto error;
                }
        }""",
    """                camera->buffer_dequeued[i] = false;
                // Queue the buffer for capture
                if (xioctl(camera->video_fd, VIDIOC_QBUF, &buf) == -1) {
                        errno_printerr("VIDIOC_QBUF");
                        goto error;
                }
        }""",
)

replace_exact(
    root / "src/camera.c",
    """        camera->num_buffers = 0;

        struct v4l2_requestbuffers req = {};""",
    """        memset(camera->buffer_dequeued, 0, sizeof(camera->buffer_dequeued));
        camera->num_buffers = 0;

        struct v4l2_requestbuffers req = {};""",
)

replace_exact(
    root / "src/camera.c",
    """        buffer->index = buf.index;
        buffer->data = camera->buffers[buf.index].data;
        buffer->fd = camera->buffers[buf.index].fd;

        return true;""",
    """        camera->buffer_dequeued[buf.index] = true;
        buffer->index = buf.index;
        buffer->data = camera->buffers[buf.index].data;
        buffer->fd = camera->buffers[buf.index].fd;

        return true;""",
)

replace_exact(
    root / "src/camera.c",
    """bool
mp_camera_release_buffer(MPCamera *camera, uint32_t buffer_index)
{
        const enum v4l2_buf_type buftype = get_buf_type(camera);""",
    """bool
mp_camera_release_buffer(MPCamera *camera, uint32_t buffer_index)
{
        if (!camera || buffer_index >= camera->num_buffers ||
            !camera->buffer_dequeued[buffer_index]) {
                return true;
        }
        camera->buffer_dequeued[buffer_index] = false;

        const enum v4l2_buf_type buftype = get_buf_type(camera);""",
)

replace_exact(
    root / "src/main.c",
    "static MPZBarScanResult *zbar_result = NULL;",
    "#include <math.h>\n"
    "static MPZBarScanResult *zbar_result = NULL;\n"
    "static int focus_ui_status = 0;\n"
    "static float focus_ui_x = 0.5f;\n"
    "static float focus_ui_y = 0.5f;\n"
    "static guint focus_hide_timer = 0;",
)

replace_exact(
    root / "src/main.c",
    """void
mp_main_set_zbar_result(MPZBarScanResult *result)
{
        g_main_context_invoke_full(g_main_context_default(),
                                   G_PRIORITY_DEFAULT_IDLE,
                                   (GSourceFunc)set_zbar_result,
                                   result,
                                   NULL);
}""",
    """void
mp_main_set_zbar_result(MPZBarScanResult *result)
{
        g_main_context_invoke_full(g_main_context_default(),
                                   G_PRIORITY_DEFAULT_IDLE,
                                   (GSourceFunc)set_zbar_result,
                                   result,
                                   NULL);
}

struct focus_status_msg {
        float x;
        float y;
        int status;
};

static gboolean
hide_focus_box_cb(gpointer data)
{
        focus_hide_timer = 0;
        focus_ui_status = 0;
        if (preview)
                gtk_widget_queue_draw(preview);
        return G_SOURCE_REMOVE;
}

static gboolean
apply_focus_status(struct focus_status_msg *msg)
{
        if (focus_hide_timer) {
                g_source_remove(focus_hide_timer);
                focus_hide_timer = 0;
        }
        focus_ui_x = msg->x;
        focus_ui_y = msg->y;
        focus_ui_status = msg->status;
        if (focus_ui_status == 2) {
                focus_hide_timer = g_timeout_add(750, hide_focus_box_cb, NULL);
        }
        if (preview)
                gtk_widget_queue_draw(preview);
        return G_SOURCE_REMOVE;
}

void
mp_main_set_focus_status(float ui_x, float ui_y, int status)
{
        struct focus_status_msg *msg = malloc(sizeof(struct focus_status_msg));
        msg->x = ui_x;
        msg->y = ui_y;
        msg->status = status;
        g_main_context_invoke_full(g_main_context_default(),
                                   G_PRIORITY_DEFAULT_IDLE,
                                   (GSourceFunc)apply_focus_status,
                                   msg,
                                   free);
}""",
)

replace_exact(
    root / "src/main.c",
    """        glFlush();""",
    """        if (focus_ui_status > 0 && gtk_gl_area_get_use_es(area)) {
                glUseProgram(solid_program);
                glEnable(GL_BLEND);
                glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
                if (focus_ui_status == 1)
                        glUniform4f(solid_uniform_color, 1.0f, 0.78f, 0.15f, 0.90f);
                else
                        glUniform4f(solid_uniform_color, 0.18f, 0.92f, 0.36f, 0.92f);

                float off_x, off_y, sz_x, sz_y;
                position_preview(&off_x, &off_y, &sz_x, &sz_y);
                float aspect = sz_x / fmaxf(1.0f, sz_y);
                float cx = 2.0f * focus_ui_x - 1.0f;
                float cy = 1.0f - 2.0f * focus_ui_y;
                float rx = 0.12f;
                float ry = rx * aspect;
                float tx = 0.010f;
                float ty = tx * aspect;
                float bars[4][8] = {
                        { cx - rx, cy + ry, cx + rx, cy + ry,
                          cx - rx, cy + ry - ty, cx + rx, cy + ry - ty },
                        { cx - rx, cy - ry + ty, cx + rx, cy - ry + ty,
                          cx - rx, cy - ry, cx + rx, cy - ry },
                        { cx - rx, cy + ry, cx - rx + tx, cy + ry,
                          cx - rx, cy - ry, cx - rx + tx, cy - ry },
                        { cx + rx - tx, cy + ry, cx + rx, cy + ry,
                          cx + rx - tx, cy - ry, cx + rx, cy - ry },
                };
                for (int b = 0; b < 4; ++b) {
                        glVertexAttribPointer(GL_UTIL_VERTEX_ATTRIBUTE,
                                              2,
                                              GL_FLOAT,
                                              0,
                                              0,
                                              bars[b]);
                        glEnableVertexAttribArray(GL_UTIL_VERTEX_ATTRIBUTE);
                        glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
                }
                glDisable(GL_BLEND);
        }

        glFlush();""",
)

replace_exact(
    root / "src/main.c",
    """        // Tapped preview image itself, try focussing
        if (has_auto_focus_start) {
                mp_io_pipeline_focus();
        }""",
    """        // Tapped preview image itself: map tap to sensor ROI and run CDAF
        if (has_auto_focus_start && camera) {
                float offset_x, offset_y, size_x, size_y;
                position_preview(&offset_x, &offset_y, &size_x, &size_y);
                float ux = (float)((x * scale_factor - offset_x) / fmaxf(1.0f, size_x));
                float uy = (float)((y * scale_factor - offset_y) / fmaxf(1.0f, size_y));
                if (ux >= 0.0f && ux <= 1.0f && uy >= 0.0f && uy <= 1.0f) {
                        int rot = ((camera->rotate - device_rotation) % 360 + 360) % 360;
                        float mx = camera->mirrored ? (1.0f - ux) : ux;
                        float sx = mx, sy = uy;
                        if (rot == 270) {
                                sx = uy;
                                sy = 1.0f - mx;
                        } else if (rot == 90) {
                                sx = 1.0f - uy;
                                sy = mx;
                        } else if (rot == 180) {
                                sx = 1.0f - mx;
                                sy = 1.0f - uy;
                        }
                        mp_io_pipeline_focus_at(ux, uy, sx, sy);
                } else {
                        mp_io_pipeline_focus();
                }
        }""",
)

replace_exact(
    root / "src/main.c",
    '        create_simple_action(app, "capture", G_CALLBACK(run_capture_action));',
    '        create_simple_action(app, "capture", G_CALLBACK(run_capture_action));\n'
    '        create_simple_action(app, "focus", G_CALLBACK(mp_io_pipeline_focus));',
)

replace_exact(
    root / "src/main.c",
    """static void
shutdown(GApplication *app, gpointer data)
{
        // Only do cleanup in development, let the OS clean up otherwise
#ifdef DEBUG
        mp_io_pipeline_stop();
        mp_flash_gtk_clean();

        g_clear_object(&fb_settings);
        g_clear_object(&capture_event);
        lfb_uninit();
#endif
}""",
    """static void
shutdown(GApplication *app, gpointer data)
{
        mp_io_pipeline_stop();
}""",
)

print("Patched Megapixels 1.8.2 successfully!")
