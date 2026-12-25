# Moto X4 (`motorola-payton`) Hardware & Porting Profile

Captured directly via rooted ADB from the target hardware (`ZY225B3WRX`).

## 1. Device Identity & Bootloader
* **Model / Codename:** Motorola Moto X4 (`payton`, SKU `XT1900-1`, Carrier `retus` / Google Fi Android One)
* **Hardware Revision:** `p4` (`androidboot.hwrev=0x8400`)
* **Qualcomm IDs (matched by ABL when selecting appended DTB):**
  * `qcom,msm-id = <318 0>` (`QCOM_ID_SDM630 0`, raw LE words `3e010000 00000000` / BE `0x0000013e 0x0`)
  * `qcom,board-id = <0x42 0x82b0>`
* **Bootloader:** `MBM-3.0-payton_fi-eca8056931-200820` (Unlocked, `orange` verified boot state)
* **Active A/B Slot & Current OS:** Slot `_a` (`boot_a` -> `/dev/mmcblk1p44`) running **Mainline Linux `7.3.6-sdm660+`** with a persistent **Alpine Linux `3.21` + Phosh** rootfs on microSD (`/dev/mmcblk2p1`, `LABEL=motox4_root`)
* **Fallback Slot:** Slot `_b` (`boot_b` -> `/dev/mmcblk1p45`) preserves **LineageOS 22.1** (`22.1-20250222-NIGHTLY-payton`, Android 15 `userdebug`, kernel `4.4.302-perf+`). *(Note: Do not apply LineageOS A/B OTA updates while booted into Slot `_b`, as Android A/B OTAs write to inactive Slot `_a`. Guaranteed recovery to Android: hold `Vol-Down` at power-on -> Fastboot -> `set_active b`.)*

## 2. Android `boot.img` Packaging Parameters (Verified from `boot_b` Header)
Motorola's ABL (`MBM-3.0-payton_fi`) expects **Android Boot Image Header v0** with an **appended DTB (`Image.gz-dtb`)**:
* **Header Version:** `0`
* **Page Size:** `4096` (`0x1000`)
* **Base Address:** `0x00000000`
* **Kernel Offset:** `0x00008000`
* **Ramdisk Offset:** `0x01000000`
* **Tags Offset:** `0x00000100`
* **Bootloader Quirk:** ABL rewrites any `console=...` argument on the kernel command line to `console=null`. Early boot debugging relies on `simple-framebuffer` (`0x9d400000`), `ramoops` (`0xaf000000`), and USB gadget networking (`a800000.dwc3`).

## 3. Display, Touch & GPU (100% Match with `sdm630-motorola-payton-boe.dts`)
* **Display Panel:** `qcom,mdss_dsi_mot_boe_520_1080p_vid_v0` (`mipi_mot_vid_boe_1080p_520`)
  * Mainline compatible: **`boe,td4300`** (`sdm630-motorola-payton-boe.dts`)
  * Continuous splash framebuffer (`simple-framebuffer`): `0x9d400000`, size `0x2400000` (`1080x1920`, `a8r8g8b8`)
* **Touchscreen:** Synaptics RMI4 TDDI (`synaptics_dsx_i2c` / `syna,rmi4-i2c`) on BLSP1 I2C3 (`c177000.i2c`) at `0x20`, IRQ `gpio67`
* **GPU:** Qualcomm Adreno 508 (`a508_zap.mdt` + `.b00`–`.b02` -> squash to `qcom/sdm630/motorola/payton/a508_zap.mbn`)

## 4. Physical 4 GB RAM & Reserved Memory Map
Bootloader-populated `/memory/reg`:
* **Bank 0:** `0x00000000_80000000` size `0x80000000` (2,048 MB: `0x80000000` – `0xffffffff`)
* **Bank 1:** `0x00000001_00000000` size `0x7e4c0000` (2,020.75 MB: `0x1_00000000` – `0x1_7e4bffff`)

Fixed downstream `reserved-memory` regions:
| Region | Start Address | Size | Notes |
| :--- | :--- | :--- | :--- |
| `wlan_msa_guard` | `0x85600000` | `0x00100000` | Wi-Fi MSA guard |
| `wlan_msa_mem` | `0x85700000` | `0x00100000` | Wi-Fi MSA memory |
| `removed_region0` | `0x85800000` | `0x03700000` | XBL/Hyp/TZ (`tz_mem` at `0x86200000`, size `0x2d00000`) |
| `modem_fw_region` | `0x8ac00000` | `0x07e00000` | Modem PIL (`mba.mbn` + `modem.mbn`) |
| `adsp_fw_region` | `0x92a00000` | `0x01e00000` | ADSP PIL (`adsp.mbn`) |
| `pil_mba_region` | `0x94800000` | `0x00200000` | MBA |
| `buffer_region` | `0x94a00000` | `0x00100000` | Buffer |
| `cont_splash_region` | `0x9d400000` | `0x02400000` | Bootloader display splash (`0x23ff000` + `0x1000` dfps) |
| `tzlog_bck_region` | `0xaefcf000` | `0x00003000` | Firmware writes here (`no-map` required) |
| `wdog_cpuctx_region` | `0xaefd2000` | `0x0002e000` | Firmware writes here (`no-map` required) |
| `ramoops_mem_region` | `0xaf000000` | `0x000c0000` | Persistent pstore crash/console logs |

*Note on `zap_shader_region` (`0xf7c00000`, size `0x2000` in `sdm630-motorola-payton.dtsi`):* Confirmed safe and inside Bank 0 System RAM (`0xaf0c0000` – `0xffffffff`) on the 4 GB variant. (The upstream `sdm630.dtsi` default failed because Bank 1 ends at `0x1_7e4c0000` rather than `0x1_80000000`.)

## 5. Additional Peripherals Discovered on Hardware (Status Noted per Item)
Discovered on the live I2C/UART/audio/multimedia buses:
* **Bluetooth:** `WCN3990` (**Enabled & Verified** — `blsp2_uart1` at `3.2 Mbps`, `patches/0008-arm64-dts-qcom-payton-enable-bluetooth.patch`)
* **Cameras (All 3 Physical Sensors):** Samsung `S5K2L7SA` (12 MP rear primary + `AK7371` VCM AF), `S5K4H8` (8 MP 120° rear ultrawide), and `S5K3P8SP` (16 MP front selfie) (**Enabled & Live-Capture Verified** — `i2c-qcom-cci` + `qcom-camss` + `s5k2l7` / `s5k4h8` / `s5k3p8sp`, `patches/0009`–`0011`)
* **Video Hardware Decoder/Encoder:** Qualcomm Venus 4.4 (**Enabled & Verified** — `qcom/sdm630/motorola/payton/venus.mbn`, `patches/0004`–`0005`)
* **SAR / Proximity Sensor:** Semtech `sx9310` on `i2c-2` at `0x28` (not yet enabled; mainline driver: `CONFIG_SX9310`)
* **Speaker Amplifier:** Cirrus Logic `cs35l35` on `i2c-2` at `0x40` (not yet enabled; mainline driver: `CONFIG_SND_SOC_CS35L35`)
* **Audio Hub Codec:** Cirrus Logic Madera (`sdm660-madera-snd-card`) + Qualcomm QDSP6 (`adsp.mbn`, not yet enabled)
* **NFC Controller:** NXP NCI (`nq-nci`) on `i2c-6` at `0x28` (not yet enabled; mainline driver: `CONFIG_NFC_NXP_NCI_I2C`)

## 6. Local Device Dump Inventory (`device-dump/`)
* `downstream-payton.dtb` & `downstream-payton.dts` — Live flattened Device Tree from `/sys/firmware/fdt` and its decompiled DTS source.
* `firmware_mnt_image/` — All Motorola-signed split `.mdt`/`.bXX` & `.mbn` firmware (`a508_zap`, `adsp`, `mba.mbn`, `modem`, `venus`, `wlanmdsp.mbn`, `bdwlan*`).
* `bt_firmware_image/`, `vendor_firmware/`, `vendor_dsp/` — Bluetooth, Wi-Fi config, and ADSP runtime files.
* `lineage22_boot_b.img` — Full 64 MiB backup of the working LineageOS 22.1 `boot_b` partition.
* `original_boot_a.img`, `abl_b.elf`, `hyp_b.mbn`, `tz_b.mbn`, `pstore-boot1/` — Bootloader, QHEE hypervisor, TrustZone images, and early pstore logs used to analyze ABL load limits and Stage-2 SMMU context-bank permissions.
* `partitions-by-name.txt`, `proc-iomem.txt`, `proc-cmdline.txt`, `getprop.txt` — Reference system maps.

## 7. Mainline Linux 7.3.6 Bring-Up Findings & Upstream Fixes
* **Motorola `ABL` (`LinuxLoader.efi`) Limits:**
  * Physical `boot_a` / `boot_b` partitions are `64 MiB` (`67,108,864` bytes), while `scripts/21-build-switchroot-bootimg.sh` and `scripts/flash-boot-a.sh` enforce **`<= 30,720,000` bytes (`30,000 KiB`)** as a conservative safety margin under the ~30 MiB (`31,457,280` B) `ABL` `BootImageBuffer` load cap observed during early bring-up.
  * Fixed physical load offsets observed on device: Kernel `Image` at `0x80080000`, `DTB` at `0x84000000`, `Ramdisk` at `0x84200000`.
  * `CONFIG_CMDLINE_EXTEND=y` with `CONFIG_CMDLINE="console=tty0 rw loglevel=7"` overrides `ABL`'s `console=null` rewrite.
* **Upstream SDM630 SMMU Context-Bank Bug (`drivers/iommu/arm/arm-smmu/arm-smmu-qcom.c`):**
  * On actual SDM630 silicon, `anoc2_smmu@16c0000` (`"qcom,sdm630-smmu-v2"`) reports `IDR1.NUMCB == 11` (versus `21` on SDM660/SDM636), while QHEE (`hyp_b.mbn` Stage-2 page table at `0x0315e0`) maps only **7** context banks (`CB 0..6`, `0x016e0000..0x016e6fff`) to HLOS.
  * Summary of all four SDM630 SMMUs verified against `hyp_b.mbn` and Mainline Linux `7.3.6-sdm660+`:
    | SMMU Instance | Base Address | Hardware `IDR1.NUMCB` | HLOS Mapped CBs | Upstream `arm-smmu-qcom.c` Quirk |
    | :--- | :--- | :---: | :---: | :--- |
    | `anoc2_smmu` (`A2NOC`) | `0x016c0000` | `11` | `7` (`CB 0..6`) | **Fixed:** clamp `num_context_banks == 11` to `7` |
    | `kgsl_smmu` (`GPU`) | `0x05040000` | `5` | `2` (`CB 0..1`) | Existing: clamp `num_context_banks == 5` to `2` |
    | `lpass_smmu` (`LPASS`) | `0x05100000` | `13` | `13` (`CB 0..12`) | Hardware already reports `13` (`14 -> 13` clamp not triggered) |
    | `mmss_smmu` (`MMSS`) | `0x0cd00000` | `17` | `17` (`CB 0..16`) | No clamp needed |
  * Patch saved at `patches/0001-iommu-arm-smmu-qcom-fix-sdm630-a2noc-context-banks.patch`.
* **Upstream Adreno 508 (`A508`) UCHE Highest-Bank-Bit Macrotile Corruption Bug (`drivers/gpu/drm/msm/adreno/a5xx_gpu.c`):**
  * `a5xx_hw_init()` programmed `hbb = highest_bank_bit - 13` (`14 - 13 = 1`) into `REG_A5XX_TPL1_MODE_CNTL` and `REG_A5XX_RB_MODE_CNTL`, but omitted `adreno_is_a508()` when writing `REG_A5XX_UCHE_DBG_ECO_CNTL_2` (only checking `a509`, `a512`, `a540`), corrupting `TILE5_3` macrotiled textures in Mesa Freedreno (`fd5`).
  * Adding `adreno_is_a508(adreno_gpu)` eliminates all `TILE5_3` icon/texture corruption with full hardware GPU tiling enabled.
  * Patch saved at `patches/0002-drm-msm-a5xx-set-UCHE-highest-bank-bit-on-Adreno-508.patch`.
* **SDM630 Dynamic CPU Frequency & Voltage Scaling (`qcom-cprh` + `qcom-cpufreq-osm` + SAWv4.1 L2 AVS):**
  * Hardware-verified Qualcomm's `v16` (`2026-12-19`) CPRh + OSM CPUFreq patch series (`20261219-cpr3-gfx-v16`) together with the 3 SAWv4.1 L2 AVS prerequisite fixes (`20261019-fix-qcom-saw-v1`) and SDM630 passive CPU thermal cooling maps on real SDM630 silicon (`motorola-payton`, QFPROM Speed Bin 1).
  * `179c4000.power-controller` (`qcom,sdm630-cprh`) initializes Thread 0 (`CPU0..CPU3` perf cluster, 10 OPPs: `300.0 MHz` – `2,208.0 MHz`) and Thread 1 (`CPU4..CPU7` power cluster, 8 OPPs: `300.0 MHz` – `1,843.2 MHz`), handing closed-loop AVS control to `qcom-cpufreq-osm` under `schedutil`.
  * Measured on-device single-core instruction throughput (`200M subs` loop, `/usr/local/bin/bench_cpufreq`):
    * **Power cluster (`CPU4..CPU7`):** `0.3350 s` (`~614.4 MHz` bootloader clock) -> **`0.1087 s` (`1,839.8 MHz` -> `1.8432 GHz` hardware PLL, 3.08× speedup)**; drops cleanly to **`300 MHz`** (`0.6742 s`) at idle.
    * **Perf cluster (`CPU0..CPU3`):** `0.1197 s` (`~1,670.4 MHz` bootloader clock) -> **`0.0907 s` (`2,204.6 MHz` -> `2.208 GHz` hardware PLL, +32.0% speedup)**; drops cleanly to **`300–787 MHz`** at idle.
  * Switched `boot_a` initramfs compression from `gzip` to `zstd -19` (`CONFIG_RD_ZSTD=y`), keeping `motox4-linux7.3-persistent-boot.img` at `~27.6 MiB` (`<= 30,720,000` bytes) with SHA-256 manifest-gated pre-`switch_root` boot-module sync (`.boot-modules.sha256` in `scripts/initramfs-init.sh`) and health-checked GPT Slot `A` boot confirmation (`qbootctl -m` in `scripts/10-motox4-hardware.start`).
* **Adreno 508 (`FD508`) Idle Stability, Mesa `24.2.8` Register-Clobber Fix & GTK4 Rendering:**
  * Raised `inactive_period` from `80 ms` to `250 ms` for Adreno 508 (`patches/0003-drm-msm-a5xx-a508-inactive-period.patch`; an earlier `TWO_PASS_USE_WFI` + UCHE-invalidate experiment was reverted by `scripts/38-rebuild-clean-msm.py`), alongside a `370 MHz` interactive GPU devfreq floor and `16 ms` (1-frame @ 60 Hz, reduced from `50 ms`) `simple_ondemand` polling interval (`scripts/apply-gpu-perf.sh` -> `/etc/local.d/20-gpu-performance.start`) for immediate `700 MHz` UI animation boost.
  * Binary-patched `>= 6` AArch64 `PKT4` register-emission sites in `/usr/lib/libgallium-24.2.8.so` (`scripts/39-patch-mesa-fd5-a508.py`, backup at `/usr/lib/libgallium-24.2.8.so.orig`) so Freedreno `fd5` (`fd5_emit.c`, `fd5_blitter.c`) no longer overwrites Adreno 508's `hbb = 1` (`RB_MODE_CNTL`, `TPL1_MODE_CNTL`), 1-SP sampler DP2 clock-gating workaround (`RB_DBG_ECO_CNTL` `BIT(9)`), or `LMLOADKILL_DISABLE` (`VPC_DBG_ECO_CNTL` `BIT(23)`).
  * Set `FD_MESA_DEBUG=gmem`, `GSK_RENDERER=cairo`, and `allow_rgb10_configs=false` in `/etc/profile.d/90-adreno-a508-fixes.sh` (`scripts/apply-gpu-perf.sh`, plus `vo=wlshm`, `hwdec=v4l2m2m-copy`, `border=no` in on-device `/etc/mpv/mpv.conf`):
    * **Why `FD_MESA_DEBUG=gmem` (without `noscis,noblit`):** Freedreno's `SYSMEM` (`BYPASS`) render path outputs scrambled static on Adreno 508 (`FD508`) (`99/512` valid pixels on single-draw opaque FBOs vs `512/512` with `gmem`). Forcing `gmem` alone fixes both `mpv` App Switcher thumbnail static and single-draw opaque swipe damage while keeping GMEM partial-scissor bin culling and hardware 2D `CP_BLIT` enabled (measured on device: `1,791.4 FPS` / `0.56 ms` partial-damage pass vs `340.8 FPS` / `2.93 ms` under `gmem,noscis,noblit` — **5.26× faster**).
    * **Why `GSK_RENDERER=cairo` & `allow_rgb10_configs=false`:** Renders GTK `4.16` client widgets (`gnome-control-center` / `Settings`, `kgx`) with crisp glyph/icon edges while keeping `phoc` and `phosh` (GTK3) 100% hardware GLES-accelerated on 8-bit `RGB888` EGL surfaces.
* **BOE TD4300 (`panel-boe-td4300`) Boot & Wake-from-Sleep Static Fix (`drivers/gpu/drm/panel/panel-boe-td4300.c`):**
  * Fixed 1–2 frames of unsynchronized DDIC static during `simpledrm -> msm_dpu` boot handoff and DPMS wake-from-sleep by blanking the bootloader-lit PM660L WLED (`PMI8998`-compatible WLED4) backlight before asserting `reset_gpio` in `boe_td4300_probe()`, and moving `MIPI_DCS_SET_DISPLAY_ON` / `MIPI_DCS_SET_DISPLAY_OFF` out of `.prepare`/`.unprepare` into `.enable`/`.disable` while the DPU DSI video stream is active.
  * Patch saved at `patches/0007-drm-panel-boe-td4300-sequence-display-on-with-video-stream.patch`.
* **Qualcomm PM660 (`qcom_smbx`) USB-C Battery Charging Fix (`drivers/power/supply/qcom_smbx.c`):**
  * Motorola's `ABL` bootloader leaves `USBIN_SUSPEND_BIT` set in `USBIN_CMD_IL` (`0x1340`) across warm reboots while USB-C is attached. Because upstream `smb_init_seq[]` enabled `CHARGING_ENABLE_CMD_BIT` without clearing `USBIN_SUSPEND_BIT`, `pm660-charger` booted into `force-discharge` and drained the battery on USB power.
  * Cleared `USBIN_SUSPEND_BIT` in `smb_init_seq[]` (`patches/0006-power-supply-qcom_smbx-unsuspend-usbin-on-init.patch`) and added a boot safeguard in `/etc/local.d/10-motox4-hardware.start`; verified automatic USB-C fast charging (`STATUS=Charging`, `CHARGE_BEHAVIOUR=auto`, `+1.40 A` to `+1.94 A` into battery) across cold/warm reboots.
* **Qualcomm Venus 4.4 (`VIDEO.VE.4.4-00060`, `HFI_VERSION_3XX`) Hardware Video Acceleration (`vdec` & `venc`):**
  * Enabled `&venus` (`qcom/sdm630/motorola/payton/venus.mbn`) in `sdm630-motorola-payton.dtsi` (`patches/0004-arm64-dts-qcom-payton-enable-venus.patch`).
  * Reverse-engineered `venus.b02` (`HFI_VERSION_3XX`) and fixed four upstream `qcom-venus` issue groups (`patches/0005-media-venus-fix-cp-iova-eos-addr-and-3xx-h264-8x8.patch`):
    1. Reserved `max(res->cp_size, VENUS_NP_RESERVE_IOVA_SIZE)` (`0x79000000`) on `IS_V3(core)` (`HFI_VERSION_3XX`) in `venus_probe()`.
    2. Returned `false` from `is_dynamic_bufmode()` for HFI 1xx/3xx encoder sessions, disallowed mid-stream `VIDIOC_CREATE_BUFS` on static `CAPTURE` queues, and switched `venc` to one-shot `venus_helper_process_initial_{cap,out}_bufs()` + no-op `device_run` (preventing duplicate `FTB`/`ETB` submissions and `VBUF_ReleaseByPtrEx` `vbuffer.c:1219` firmware assertions).
    3. Sent `device_addr = 0` (`NULL`) on `IS_V1() || IS_V3()` for empty `HFI_BUFFERFLAG_EOS` drain packets (avoiding `BufferChk(addr, 0)` unsigned underflow and `0xdeadb000 > dma_mask` errors), handled 0-byte `VIDIOC_QBUF(OUTPUT)` EOS drain buffers, and delivered untagged EOS `FBD` completions (`V4L2_BUF_FLAG_LAST` + `V4L2_EVENT_EOS`) in both `vdec` and `venc`.
    4. Moved `HFI_PROPERTY_PARAM_VENC_H264_TRANSFORM_8X8` (`0x02005025`) packetization from `4xx` to `3xx` (`-ENOTSUPP` on `1xx`) and defaulted H.264/HEVC encoder levels to `4.2`/`4.1` so `1080p60` streams negotiate without manual level overrides.
  * Measured on-device zero-error 1080p hardware decode & encode throughput on SDM630 silicon:
    | Workload | Codec & Pipeline | Resolution | Measured Throughput | Real-Time Multiple / CPU Comparison |
    | :--- | :--- | :---: | :---: | :--- |
    | **HW Decode** | H.264 (`v4l2h264dec`) | `1920×1080 @ 60` | **`521.7 FPS`** (`120 frames / 0.230 s`) | Hardware real-time `8.7×` 60p |
    | **HW Decode** | HEVC / H.265 (`v4l2h265dec`) | `1920×1080 @ 60` | **`571.4 – 750.0 FPS`** (`120 frames / 0.160–0.210 s`) | Hardware real-time `9.5–12.5×` 60p |
    | **HW Decode** | VP9 (`v4l2vp9dec`) | `1920×1080 @ 30` | **`352.9 – 428.6 FPS`** (`60 frames / 0.140–0.170 s`) | Hardware real-time `11.8–14.3×` 30p |
    | **HW Encode** | H.264 (`v4l2h264enc`) | `1920×1080` | **`53.6 FPS`** (`120 frames / 2.240 s`) | Zero-CPU-encode hardware M2M |
    | **HW Encode** | HEVC / H.265 (`v4l2h265enc`) | `1920×1080 @ 60` | **`63.2 FPS`** (`120 frames / 1.900 s`) | **`10.2×` faster** than `6.20 FPS` CPU `x265` |
* **Qualcomm WCN3990 Bluetooth 5.0 (`hci_qca` / `btqca` on `blsp2_uart1`):**
  * Enabled `&blsp2_uart1` (`0x0c1af000`, `ttyMSM1` with `blsp2_dma` BAM DMA at `3.2 Mbps`) and `serial1 = &blsp2_uart1` alias in `sdm630-motorola-payton.dtsi` (`patches/0008-arm64-dts-qcom-payton-enable-bluetooth.patch`), avoiding a port-0 collision with `serial0 = &blsp1_uart2` in `msm_serial_probe()`.
  * Wired PM660 regulators `vddio` (`vreg_l13a_1p8`, marked `regulator-boot-on; regulator-always-on;` as it is shared with LPDDR4), `vddxo` (`vreg_l9a_1p8`), `vddrf` (`vreg_l6a_1p3`), and `vddch0` (`vreg_l19a_3p3`), and added `regulator-allow-set-load;` to `l6`, `l9`, and `l19` so `hci_qca`'s `regulator_set_load()` transitions the RF/XO LDOs into Normal Power Mode.
  * Installed `bluez` (`5.79-r0`), `bluez-btmgmt`, and `pulseaudio-bluez` (`17.0-r4`), autoloaded `hci_uart`, and added PTY-wrapped automatic factory `BD_ADDR` provisioning (`/usr/local/sbin/motox4-set-btmac` via `/etc/local.d/15-motox4-bluetooth.start`, reading `androidboot.btmacaddr` from `/proc/cmdline`).
  * Verified automatic cold-boot `qca/crbtfw21.tlv` + `qca/crnv21.bin` firmware download (`QCA controller version 0x01400201`, Bluetooth 5.0 + AOSP extensions `v0.96`), public address `C0:8C:71:13:2B:86` (`Name: Moto X4`, `Powered: yes`), and live BR/EDR + BLE device discovery coexisting cleanly with `wlan0` Wi-Fi.
* **Triple Samsung ISOCELL Camera Bring-Up (`qcom-camss` + `i2c-qcom-cci` + `s5k2l7` / `s5k4h8` / `s5k3p8sp`):**
  * Decoded Qualcomm's `sensor_lib_t` tables from Motorola's stock libraries (`libmmcamera_mot_s5k2l7sa.so`, `libmmcamera_s5k4h8_aux.so`, `libmmcamera_mot_s5k3p8sp.so`) and `/etc/camera/camera_config.xml`, and generated three V4L2 CCI subdev sensor drivers (`drivers/media/i2c/s5k2l7.c`, `s5k4h8.c`, `s5k3p8sp.c`; `patches/0010-media-i2c-add-samsung-s5k2l7-s5k4h8-s5k3p8sp-drivers.patch`):
    | Camera | Sensor & Chip ID | CCI Bus & Addr | CAMSS Pipeline (4-Lane MIPI D-PHY) | Verified RAW10 Capture (`SGRBG10P`) & Modes | Power Rails & GPIOs |
    | :--- | :--- | :--- | :--- | :--- | :--- |
    | **Rear Primary (12 MP f/2.0 + AF)** | Samsung `S5K2L7SA` (`0x20c7`) + Asahi Kasei `AK7371` VCM (`0x0c`) | `cci_i2c0 @ 0x2d` (`VCM @ 0x0c`) | `CSIPHY1 -> CSID1 -> ISPIF -> VFE0` | **`4032×3024 @ 30`** (`666 MHz`), `2016×1136 @ 60` (`351 MHz`) | `MCLK0` (`gpio32` `24 MHz`), `reset` (`tlmm 46`), `vdda` (`tlmm 51` 2.8V), `vddd` (`pm660l_gpio 4` 1.05V), `vddio` (`pm660_l11` 1.8V), `afvdd` (`pm660l_l3` 2.8V `100 mA` HPM) |
    | **Rear Ultrawide (8 MP 120° f/2.2, FF)** | Samsung `S5K4H8` (`0x4088`) | `cci_i2c1 @ 0x2d` | `CSIPHY0 -> CSID0 -> ISPIF -> VFE0` | **`3264×2448 @ 30`** (`350 MHz`), `1920×1080 @ 60`, `816×612 @ 117` | `MCLK3` (`gpio35` `24 MHz`), `reset` (`tlmm 47`), `vdda` (`tlmm 49` 2.8V), `vddd` (`pm660l_gpio 3` 1.2V), `vddio` (`pm660_l11` 1.8V) |
    | **Front Selfie (16 MP f/2.0, FF)** | Samsung `S5K3P8SP` (`0x3108`) | `cci_i2c1 @ 0x10` | `CSIPHY2 -> CSID2 -> ISPIF -> VFE0` | **`4608×3456 @ 30`** (`672 MHz`), `2304×1728 @ 30` (`684 MHz`), `1280×720 @ 120` (`360 MHz`) | `MCLK1` (`gpio33` `24 MHz`), `reset` (`tlmm 52`), `vdda` (`tlmm 49` 2.8V), `vddd` (`pm660l_gpio 8` 1.05V), `vddio` (`pm660_l11` 1.8V) |
  * Enabled `&cci`, `&camss` (adding `<&mmcc CAMSS_TOP_GDSC>` as the 3rd power domain alongside `CAMSS_VFE0_GDSC` and `CAMSS_VFE1_GDSC`, `vreg_s5a_1p35` `<1224000>`..`<1352000>` `regulator-always-on` supplying PM660 `L1/L6/L7` and the `cam0/1/2` `vdig` GPIO switches, `camss` `vdda = vreg_l1a_1p225` and `vdd_sec = vreg_l1b_0p925`, and `clock-lanes = <7>` with 0-based `data-lanes = <0 1 2 3>`) in `sdm630-motorola-payton.dtsi` (`patches/0009-arm64-dts-qcom-payton-enable-cameras.patch`).
  * Found and fixed five upstream `qcom-camss` bugs blocking CSI-2 streaming on SDM630 / SDM660 (`CAMSS_660`) (`patches/0011-media-qcom-camss-fix-sdm660-ispif-csiphy-clkmux-and-csid.patch`):
    1. Allocated `camss->ispif` for `CAMSS_660` in `camss_probe()` so `msm_ispif0..3` probes and routes `CSID0..3 -> VFE0..1`.
    2. Mapped `csiphy->base_clk_mux` (`0x0ca00120..0x0ca00128`) for `CAMSS_660` in `msm_csiphy_subdev_init()`.
    3. Populated `csiphy_res_660[].clock_rate[4]` (`164.57..384 MHz`) so `csiphy_clk_src` scales out of its `19.2 MHz` XO reset state.
    4. Guarded `csiphy->timer_clk_rate` in `csiphy_set_clock_rates()` so non-timer clocks (`csi0..2_phy`) do not overwrite the D-PHY `t_hs_settle` timer reference frequency.
    5. Bypassed 1:1 `vfe_parent_dev_ops_get/put` on `CAMSS_660` (where `CSID0..3` sit in `CAMSS_TOP_GDSC` ahead of `ISPIF` and route dynamically to `VFE0..1` rather than `1:1` `CSID[id] -> VFE[id]`, leaving all other SoCs untouched), and guarded NULL `camss->genpd` on module unload.
  * Updated the generated sensor drivers in `patches/0010-media-i2c-add-samsung-s5k2l7-s5k4h8-s5k3p8sp-drivers.patch` (`scripts/42-enable-payton-cameras.py`, sourcing vendor tables from `vendor-blobs/`) to:
    * Report `vt_clk` in `V4L2_CID_PIXEL_RATE` (matching `HTS × VTS × FPS`), reject active pad-format changes with `-EBUSY` while streaming, guard `pm_runtime_get_if_active() <= 0`, allow `V4L2_CID_LINK_FREQ` updates during live mode transitions, and poll Samsung ISOCELL `FRM_CNT (0x0005) == 0xff` (`SW_STANDBY`).
    * Compute `s5k3p8sp` MIPI `link_freq` directly from its PLL registers `0x030c` / `0x030e` (`24 MHz / 4 * 114 = 684 MHz` for `2304×1728 @ 30 FPS` Mode 1, correcting vendor metadata's erroneous `366 MHz` entry).
    * Bind the rear primary (`s5k2l7`) Asahi Kasei `AK7371` VCM autofocus actuator on `cci_i2c0 @ 0x0c` (`V4L2_CID_FOCUS_ABSOLUTE` `0..1023`, 10-bit `DAC << 6` to reg `0x00..0x01`, mode reg `0x02`: `0x00` active during streaming / `0x40` standby) with `regulator-allow-set-load` + `regulator_set_load(..., 100000)` (`100 mA` HPM) on `vreg_l3b_2p8` (`pm660l_l3` = `afvdd`). (`s5k4h8` 120° ultrawide and `s5k3p8sp` front are fixed-focus hardware per `camera_config.xml`.)
  * Installed `/usr/local/bin/capture_payton_cameras.py` (2-pass auto-exposure + full 10-bit `SGRBG10P` demosaicer) on the persistent rootfs and saved verified live full-resolution captures in `build/camera-samples/`.
  * **Mobile Touch Camera App (`Megapixels 1.8.2` + `Loupe`):**
    * Configured `/etc/megapixels/config/motorola,payton-boe.ini` (`build/motorola,payton-boe.ini`) routing all three sensors (`rear` `s5k2l7`, `ultrawide` `s5k4h8`, `front` `s5k3p8sp`) through `ISPIF` to `msm_vfe0_rdi0` (`8`-byte RDI stride alignment, `GRBG10P`) with 60 FPS binned preview (`2016×1136` / `1920×1080`) on rear cameras, 30 FPS binned preview (`2304×1728`) with display flash on the front camera, and full 12 MP / 8 MP / 16 MP 10-bit RAW capture.
    * Built `/usr/local/bin/megapixels-payton` (`scripts/43-patch-megapixels-payton.py`) wrapped by `/usr/local/bin/megapixels` (`GSK_RENDERER=gl FD_MESA_DEBUG=gmem` for hardware OpenGL ES 3.1 viewfinder rendering on Adreno 508), adding clean `/dev/media0` mutable link reset/switching, synchronous zero-`fork()` software auto-exposure / auto-gain / dynamic `VBLANK` low-light shutter + gray-world auto-white-balance (`AsShotNeutral`), 60 FPS 2-stage coarse+fine + parabolic-interpolated Contrast-Detection Autofocus (**Tap-to-Focus** + **Continuous Auto-Focus** + **OpenGL ES amber/green square focus reticle**) driving `V4L2_CID_FOCUS_ABSOLUTE` on `s5k2l7`'s `AK7371` VCM, thread-safe pipeline shutdown, Adreno-safe GLSL blacklevel clamping, and `/etc/megapixels/postprocess.sh` (`scripts/postprocess.sh`: `dcraw_emu -w +M` + ARMv8 NEON `cjpeg`) paired with GNOME Image Viewer (`loupe`).
* **GUI Package Manager (`GNOME Software` + `apk-polkit-rs`):**
  * Installed `gnome-software`, `gnome-software-plugin-apk`, `apk-polkit-rs` (`apk-polkit-server` OpenRC service), and `alpine-appstream-downloader` so `wheel` user `moto` can browse, install, and remove Alpine APK packages directly from Phosh.
* **Qualcomm Hexagon MPSS Baseband, 4G LTE & Multi-Constellation GNSS (`GPS` + `GLONASS`):**
  * Brought up `4080000.remoteproc` (`MPSS.AT.2.3.c8.6-00065-SDM660_GEN_PACK-1` / Motorola `M660_7048.65.01.101R` + `SDR660` RF transceiver) into full **`Mode: 'online'`** with **100% RAM-shadowed read-only eMMC EFS & `persist` access** (`modemst1`, `modemst2`, `fsc`, `fsg_b`, and `persist` on `/dev/mmcblk1` are never mounted read-write or modified):
    1. **Motorola `ext4` `fsg` Golden EFS & `linux-msm/rmtfs` Fixes (`scripts/44-build-motorola-rmtfs.sh`, `scripts/10-motox4-hardware.start`):**
       * Disassembly of Motorola's `/vendor/bin/rmt_storage` revealed that `fsg_a`/`fsg_b` on `payton` are `ext4` filesystems containing gzipped signed EFS golden images (`payton_na.img.gz` for `/boot/modem_fsg` and `0.img.gz` for `/boot/modem_fsg_oem_1` & `/boot/modem_fsg_oem_2`), not raw EFS partitions.
       * Added `/boot/modem_fsg_oem_1` and `/boot/modem_fsg_oem_2` to `partition_table[]` in `rmtfs/storage.c`, fixed an upstream inverted pointer check in `rmtfs_get_dev_error()` (`if (rmtfd)` -> `if (!rmtfd)` in `rmtfs.c:319`), and staged decompressed golden EFS images alongside `modemst1`/`modemst2`/`fsc` in `/run/rmtfs-ram` (`rmtfs -r -o /run/rmtfs-ram -s`).
    2. **Motorola Factory `shob.bin` / `dhob.bin` RF Calibration & `linux-msm/tqftpserv` Truncation Fix (`scripts/45-fix-tqftpserv-rsize.sh`, `scripts/10-motox4-hardware.start`):**
       * Staged `persist:/rfs/msm/mpss/*` (`shob.bin` static XML HOB, `dhob.bin` encrypted dynamic HOB, `datablock/id_00`, `mot_rfs/imei_sv`) from a `-o ro,noload` mount into tmpfs `/run/tqftp-rw` (`/var/lib/tqftpserv -> /run/tqftp-rw`).
       * Fixed a critical upstream multi-block read truncation bug in `linux-msm/tqftpserv` (`handle_reader()`, `tqftpserv.c:789`), where `if (last * client->blksize > client->rsize) return 0;` lacked a `client->rsize != 0` guard and closed every RRQ transfer without an `rsize` option (`shob.bin` `60.9 KB`, `dhob.bin` `16.4 KB`) right after Block 1.
    3. **Live QShrink 4.0 MPSS Diag F3 Decoding & `linux-msm/diag` Fixes (`scripts/46-fix-diag-router.sh`):**
       * Fixed three upstream bugs in `linux-msm/diag` (`peripheral.c` NULL `range` dereference on `DIAG_CMD_OP_SET_ALL_MSG_MASK`, `masks.c` `memset` byte-smearing 32-bit F3 masks, and `peripheral-qrtr.c` fatal `err(1, ...)` exit on transient QRTR `connect()` races).
       * Decoded live MPSS QShrink 4.0 boot traces against `qdsp6m.qdb` (`279,336` hashes), pinpointing `rfcommon_core.c:951` (`deviceInfo-Product:Radio=0x0`), `mot_model.c:282/450` (`mmi_unit_info not found` / `Going online is not allowed`), and `mot_d_hob_crypto.c` (`/mot_key_error` leaving `NV 1877`, `NV 1878`, and `NV 6828` `NV_NOTACTIVE_S`).
    4. **Motorola SMEM `SMEM_ID_VENDOR0` (`134`) Unit Info Driver (`patches/0012-soc-qcom-add-motorola-smem-mmi-unit-info-driver.patch`, `scripts/mmi-unit-info/`, `scripts/47-build-mmi-unit-info.sh`):**
       * Motorola's shared SDM630/SDM660 baseband firmware (`payton` / `evert` / `beckham`) reads `struct mmi_unit_info` v3 (`1,024` B at `SMEM_ID_VENDOR0 = 134`) to identify `device='payton'` + `radio_str='NA'` (`deviceInfo-Product:Radio=0x11` -> `rfc_sdr660_payton_na_*`) and derive the per-unit PBKDF2 key to decrypt `dhob.bin`.
       * Implemented `mmi_unit_info` populating `SMEM_ID_VENDOR0` from `/chosen` (`linux,hwrev`, `linux,seriallow`, `linux,serialhigh`, `mmi,powerup_reason`) and `androidboot.*` before MPSS starts.
  * **Verified Live 4G LTE & Multi-Constellation GNSS Results (SIM-less):**
    * **Band Capabilities Unlocked:** All **17 North America LTE bands** (`1, 2, 3, 4, 5, 7, 8, 12, 13, 17, 20, 25, 26, 28, 38, 41, 66`) plus GSM (`850/900/1800/1900`), WCDMA (`850/900/1700/1900/2100`), and CDMA (`BC0/BC1/BC10`).
    * **4G LTE Over-the-Air Acquisition & Tower Scan:** Both MIMO RX chains tuned (`RX Chain 0` & `RX Chain 1`, `-74 dBm` RSSI), automatic 3GPP Limited Service cell camp (`E-UTRA Band 12` / `Band 2` / `Band 66` neighbors), and live `qmicli -d qrtr://0 --nas-network-scan=network-type=lte` detecting **7 live 4G LTE networks** over the air (`Verizon 311-480`, `T-Mobile 310-260`, `AT&T 310-410`, `USCC 311-580`, `FirstNet 313-100`, `311-588`, `311-589`). *(Note: SDM630 uses BAM-based IPA v2.6L at `0x14780000`, whereas mainline `qcom_ipa` starts at GSI-based IPA v3.1, so cellular packet data netdevs are not yet supported in mainline.)*
    * **Multi-Constellation GPS + GLONASS (`scripts/motox4-gnss.c`, `scripts/48-build-motox4-gnss.sh`):** Built `/usr/local/bin/motox4-gnss` holding a persistent `QmiClientLoc` session over `qrtr://0`. Cold-start indoor test acquired **13 tracked satellites with SNR (`9 GPS` + `4 GLONASS`, `19–22` visible, up to `37.7 dB-Hz`)** and locked a **3D position fix with `3.0–4.0 m` horizontal accuracy** in ~28 seconds, while serving on-demand NMEA-0183 (`$GPGGA`, `$GNGNS`, `$GPRMC`, `$GPGSV`, `$GPGSA`) on `/var/run/gnss-share.sock` (`root:geoclue`, `0660`) for GeoClue / Phosh apps.
