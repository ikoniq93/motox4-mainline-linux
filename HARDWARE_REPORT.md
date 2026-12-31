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

## 5. Additional Peripherals Discovered on Hardware (Status Summary)
Discovered on the live I2C/SPI/SLIMbus/SPMI/UART/multimedia buses and cross-checked against `downstream-payton.dts`:
* **Wi-Fi & Bluetooth 5.0:** Qualcomm `WCN3990` (**Enabled & Verified** — shared `qcom,wcn3990-pmu` power sequencer driving both `ath10k_snoc` and `blsp2_uart1` at `3.2 Mbps`, `patches/0006-arm64-dts-qcom-sdm630-motorola-payton-Add-WCN3990-PM.patch`)
* **Cameras (All 3 Physical Sensors):** Samsung `S5K2L7SA` (12 MP rear primary + `AK7371` VCM AF), `S5K4H8` (8 MP 120° rear ultrawide), and `S5K3P8SP` (16 MP front selfie) (**Enabled & Live-Capture Verified** — `i2c-qcom-cci` + `qcom-camss` + `s5k2l7` / `s5k4h8` / `s5k3p8sp` + Megapixels 60 FPS CDAF, `patches/0007`–`0009`)
* **Video Hardware Decoder/Encoder:** Qualcomm Venus 4.4 (**Enabled & Verified** — `qcom/sdm630/motorola/payton/venus.mbn`, `1080p60` H.264/HEVC/VP9 decode & H.264/HEVC encode, `patches/0004`–`0005`)
* **4G LTE Baseband & Multi-Constellation GNSS (`GPS` + `GLONASS`):** Qualcomm Hexagon MPSS (`4080000.remoteproc`) + `SDR660` RF transceiver (**Enabled & Verified** — `Mode: 'online'`, all 17 NA LTE bands, SIM-less 4G LTE cell camp & network scan, `3–4 m` 3D GPS+GLONASS fix & on-demand GeoClue NMEA socket; see Section 8; cellular packet data `IPA v2.6L` not yet in mainline; see Section 9)
* **Audio Hub Codec & Smart Speaker Amp:** Cirrus Logic Madera `CS47L35` (`spi@c1b7000` + `slim@15240000`) + Cirrus Logic `CS35L35` (`i2c@c176000 @ 0x40`) + Qualcomm QDSP6 ADSP (`adsp.mbn`) (not yet enabled; see Section 9.2)
* **Haptics / Vibrator:** Qualcomm PM660 SPMI ERM Haptics (`qcom,haptic@c000` on USID `1`) (**Enabled & Verified** — `qcom-pmi8998-haptics`, `spmi_haptics` `/dev/input/event3`, `feedbackd` running, `patches/0011-*`)
* **Flash / Torch & Notification LEDs:** PM660L dual-channel rear camera flash/torch (`led-0`, `1.5 A`), front selfie flash (`led-1`, `750 mA`), and PWM white front charging LED (`qcom,leds@d000` ch `3`) (**Enabled & Verified** — `leds-qcom-flash` + `leds-qcom-lpg`, `white:flash-0`, `white:flash-1`, `white:charging`, `patches/0011-*`)
* **SAR Proximity Sensor:** Semtech `SX9310` on `i2c@c176000 @ 0x28` (**Enabled & Probed** — `sx9310`, `iio:device2` with 4 channels `in_proximity0..3_comb`, `patches/0011-*`)
* **ADSP SSC Sensors:** Hexagon ADSP Sensor Manager (`qcom_sns_reg` + `qcom_smgr` over QRTR/QMI + `/lib/firmware/qcom/sensors/sns.reg`) (**Enabled & Live-Verified** — `LSM6DS3` accel/gyro, `MMC3630KJ` mag, `TMD2725` prox/ALS, `Moto Approach`, live Phosh auto-rotation across all 4 orientations, and optical proximity `0`/`65536`, `patches/0012`–`0015`; see Section 9.5)
* **NFC Controller:** NXP NCI (`nq@28`) on `i2c@c1b6000 @ 0x28` (**Enabled & Probed** — `nxp-nci_i2c`, `nfc0` / `rfkill0` unblocked, `patches/0011-*`; userspace `neard`/`nfcd` & `BBCLK3` tag polling pending)
* **Fingerprint Sensor:** FPC `FPC1020` (`irq = tlmm 72`, TrustZone SPI ownership via `fpctzappfingerprint.mbn`; see Section 9.7)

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
  * Patch saved at `patches/0001-iommu-arm-smmu-qcom-Fix-A2NOC-SMMU-context-bank-coun.patch`.
* **Upstream Adreno 508 (`A508`) UCHE Highest-Bank-Bit Macrotile Corruption Bug (`drivers/gpu/drm/msm/adreno/a5xx_gpu.c`):**
  * `a5xx_hw_init()` programmed `hbb = highest_bank_bit - 13` (`14 - 13 = 1`) into `REG_A5XX_TPL1_MODE_CNTL` and `REG_A5XX_RB_MODE_CNTL`, but omitted `adreno_is_a508()` when writing `REG_A5XX_UCHE_DBG_ECO_CNTL_2` (only checking `a509`, `a512`, `a540`), corrupting `TILE5_3` macrotiled textures in Mesa Freedreno (`fd5`).
  * Adding `adreno_is_a508(adreno_gpu)` eliminates all `TILE5_3` icon/texture corruption with full hardware GPU tiling enabled.
  * Patch saved at `patches/0002-drm-msm-a5xx-Program-UCHE-highest_bank_bit-on-Adreno.patch`.
* **SDM630 Dynamic CPU Frequency & Voltage Scaling (`qcom-cprh` + `qcom-cpufreq-osm` + SAWv4.1 L2 AVS):**
  * Hardware-verified Qualcomm's `v16` (`2026-12-19`) CPRh + OSM CPUFreq patch series (`20261219-cpr3-gfx-v16`) together with the 3 SAWv4.1 L2 AVS prerequisite fixes (`20261019-fix-qcom-saw-v1`) and SDM630 passive CPU thermal cooling maps on real SDM630 silicon (`motorola-payton`, QFPROM Speed Bin 1).
  * `179c4000.power-controller` (`qcom,sdm630-cprh`) initializes Thread 0 (`CPU0..CPU3` perf cluster, 10 OPPs: `300.0 MHz` – `2,208.0 MHz`) and Thread 1 (`CPU4..CPU7` power cluster, 8 OPPs: `300.0 MHz` – `1,843.2 MHz`), handing closed-loop AVS control to `qcom-cpufreq-osm` under `schedutil`.
  * Measured on-device single-core instruction throughput (`200M subs` loop, `/usr/local/bin/bench_cpufreq`):
    * **Power cluster (`CPU4..CPU7`):** `0.3350 s` (`~614.4 MHz` bootloader clock) -> **`0.1087 s` (`1,839.8 MHz` -> `1.8432 GHz` hardware PLL, 3.08× speedup)**; drops cleanly to **`300 MHz`** (`0.6742 s`) at idle.
    * **Perf cluster (`CPU0..CPU3`):** `0.1197 s` (`~1,670.4 MHz` bootloader clock) -> **`0.0907 s` (`2,204.6 MHz` -> `2.208 GHz` hardware PLL, +32.0% speedup)**; drops cleanly to **`300–787 MHz`** at idle.
  * Switched `boot_a` initramfs compression from `gzip` to `zstd -19` (`CONFIG_RD_ZSTD=y`), keeping `motox4-linux7.3-persistent-boot.img` at `~27.6 MiB` (`<= 30,720,000` bytes) with SHA-256 manifest-gated pre-`switch_root` boot-module sync (`.boot-modules.sha256` in `scripts/initramfs-init.sh`) and health-checked GPT Slot `A` boot confirmation (`qbootctl -m` in `scripts/10-motox4-hardware.start`).
* **Adreno 508 (`FD508`) Idle Stability, Mesa `24.2.8` Register-Clobber Fix & GTK4 Rendering:**
  * Raised `inactive_period` from `80 ms` to `250 ms` for Adreno 508 (`patches/0003-drm-msm-a5xx-Raise-Adreno-508-inactive_period-to-250.patch`; an earlier `TWO_PASS_USE_WFI` + UCHE-invalidate experiment was reverted by `scripts/38-rebuild-clean-msm.py`), alongside a `370 MHz` interactive GPU devfreq floor and `16 ms` (1-frame @ 60 Hz, reduced from `50 ms`) `simple_ondemand` polling interval (`scripts/apply-gpu-perf.sh` -> `/etc/local.d/20-gpu-performance.start`) for immediate `700 MHz` UI animation boost.
  * Binary-patched `>= 6` AArch64 `PKT4` register-emission sites in `/usr/lib/libgallium-24.2.8.so` (`scripts/39-patch-mesa-fd5-a508.py`, backup at `/usr/lib/libgallium-24.2.8.so.orig`) so Freedreno `fd5` (`fd5_emit.c`, `fd5_blitter.c`) no longer overwrites Adreno 508's `hbb = 1` (`RB_MODE_CNTL`, `TPL1_MODE_CNTL`), 1-SP sampler DP2 clock-gating workaround (`RB_DBG_ECO_CNTL` `BIT(9)`), or `LMLOADKILL_DISABLE` (`VPC_DBG_ECO_CNTL` `BIT(23)`).
  * Set `FD_MESA_DEBUG=gmem`, `GSK_RENDERER=cairo`, and `allow_rgb10_configs=false` in `/etc/profile.d/90-adreno-a508-fixes.sh` (`scripts/apply-gpu-perf.sh`, plus `vo=wlshm`, `hwdec=v4l2m2m-copy`, `border=no` in on-device `/etc/mpv/mpv.conf`):
    * **Why `FD_MESA_DEBUG=gmem` (without `noscis,noblit`):** Freedreno's `SYSMEM` (`BYPASS`) render path outputs scrambled static on Adreno 508 (`FD508`) (`99/512` valid pixels on single-draw opaque FBOs vs `512/512` with `gmem`). Forcing `gmem` alone fixes both `mpv` App Switcher thumbnail static and single-draw opaque swipe damage while keeping GMEM partial-scissor bin culling and hardware 2D `CP_BLIT` enabled (measured on device: `1,791.4 FPS` / `0.56 ms` partial-damage pass vs `340.8 FPS` / `2.93 ms` under `gmem,noscis,noblit` — **5.26× faster**).
    * **Why `GSK_RENDERER=cairo` & `allow_rgb10_configs=false`:** Renders GTK `4.16` client widgets (`gnome-control-center` / `Settings`, `kgx`) with crisp glyph/icon edges while keeping `phoc` and `phosh` (GTK3) 100% hardware GLES-accelerated on 8-bit `RGB888` EGL surfaces.
* **BOE TD4300 (`panel-boe-td4300`) Display Sequencing Verification:**
  * Upstream `drivers/gpu/drm/panel/panel-boe-td4300.c` already matches Motorola's downstream `qcom,mdss_dsi_mot_boe_520_1080p_vid_v0` (`qcom,mdss-dsi-on-command-state = "dsi_lp_mode"`, sending `MIPI_DCS_SET_DISPLAY_ON` + `10 ms` in LP mode during `.prepare`). Re-verified on device after the Freedreno `FD_MESA_DEBUG=gmem` + `PKT4` register-preservation fixes (`scripts/39-patch-mesa-fd5-a508.py`) that stock unpatched `panel-boe-td4300.c` runs with zero boot or wake static (so our earlier exploratory panel patch was dropped per upstream review).
* **Qualcomm PM660 (`qcom_smbx`) USB-C Battery Charging (`charge_behaviour=auto`):**
  * When Motorola's `ABL` bootloader transitions to the OS while USB-C is attached, `USBIN_SUSPEND_BIT` in `USBIN_CMD_IL` (`0x1340`) can remain latched across warm reboots. Because upstream `qcom_smbx.c` exposes writable `POWER_SUPPLY_PROP_CHARGE_BEHAVIOUR`, `/etc/local.d/10-motox4-hardware.start` writes `echo auto > /sys/class/power_supply/pm660-charger/charge_behaviour` on boot (dropping the redundant in-kernel `smb_init_seq[]` patch per upstream review); verified automatic USB-C fast charging (`STATUS=Charging`/`Full`, `CHARGE_BEHAVIOUR=auto`, `+1.40 A` to `+1.94 A` into battery) on unpatched `qcom_smbx.c`.
* **Qualcomm Venus 4.4 (`VIDEO.VE.4.4-00060`, `HFI_VERSION_3XX`) Hardware Video Acceleration (`vdec` & `venc`):**
  * Enabled `&venus` (`qcom/sdm630/motorola/payton/venus.mbn`) in `sdm630-motorola-payton.dtsi` (`patches/0004-arm64-dts-qcom-sdm630-motorola-payton-Enable-Venus-v.patch`).
  * Reverse-engineered `venus.b02` (`HFI_VERSION_3XX`) and fixed four upstream `qcom-venus` issue groups (`patches/0005-media-venus-fix-HFI-3xx-static-enc-buffers-m2m-doubl.patch`):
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
* **Qualcomm WCN3990 Shared PMU (`qcom,wcn3990-pmu`) & Bluetooth 5.0 (`hci_qca` / `btqca` on `blsp2_uart1`):**
  * Added a top-level `wcn3990-pmu` (`compatible = "qcom,wcn3990-pmu"`, `pwrseq-qcom-wcn`) node in `sdm630-motorola-payton.dtsi` (`patches/0006-arm64-dts-qcom-sdm630-motorola-payton-Add-WCN3990-PM.patch`) consuming PM660 rails `vddio` (`vreg_l13a_1p8`, marked `regulator-boot-on; regulator-always-on;` as it is shared with LPDDR4), `vddxo` (`vreg_l9a_1p8`), `vddrf` (`vreg_l6a_1p3`), and `vddch0` (`vreg_l19a_3p3`), and exposing `vreg_pmu_io`, `vreg_pmu_xo`, `vreg_pmu_rf`, and `vreg_pmu_ch0` to **both** `&wifi` (`ath10k_snoc`) and `&blsp2_uart1` (`bluetooth`, `0x0c1af000`, `ttyMSM1` with `blsp2_dma` BAM DMA at `3.2 Mbps`, `serial1 = &blsp2_uart1`).
  * Installed `bluez` (`5.79-r0`), `bluez-btmgmt`, and `pulseaudio-bluez` (`17.0-r4`), autoloaded `hci_uart`, and added PTY-wrapped automatic factory `BD_ADDR` provisioning (`/usr/local/sbin/motox4-set-btmac` via `/etc/local.d/15-motox4-bluetooth.start`, reading `androidboot.btmacaddr` from `/proc/cmdline`).
  * Verified `pwrseq_qcom_wcn` shared refcounting (`Used by: 2`) across simultaneous 5 GHz Wi-Fi (`NetworkManager` `connected/full`) and Bluetooth 5.0 (`QCA controller version 0x01400201`, AOSP extensions `v0.96`, `Powered: yes`).
* **Triple Samsung ISOCELL Camera Bring-Up (`qcom-camss` + `i2c-qcom-cci` + `s5k2l7` / `s5k4h8` / `s5k3p8sp`):**
  * Decoded Qualcomm's `sensor_lib_t` tables from Motorola's stock libraries (`libmmcamera_mot_s5k2l7sa.so`, `libmmcamera_s5k4h8_aux.so`, `libmmcamera_mot_s5k3p8sp.so`) and `/etc/camera/camera_config.xml`, and generated three V4L2 CCI subdev sensor drivers (`drivers/media/i2c/s5k2l7.c`, `s5k4h8.c`, `s5k3p8sp.c`; `patches/0008-media-i2c-Add-Samsung-S5K2L7-S5K4H8-and-S5K3P8SP-CSI.patch`):
    | Camera | Sensor & Chip ID | CCI Bus & Addr | CAMSS Pipeline (4-Lane MIPI D-PHY) | Verified RAW10 Capture (`SGRBG10P`) & Modes | Power Rails & GPIOs |
    | :--- | :--- | :--- | :--- | :--- | :--- |
    | **Rear Primary (12 MP f/2.0 + AF)** | Samsung `S5K2L7SA` (`0x20c7`) + Asahi Kasei `AK7371` VCM (`0x0c`) | `cci_i2c0 @ 0x2d` (`VCM @ 0x0c`) | `CSIPHY1 -> CSID1 -> ISPIF -> VFE0` | **`4032×3024 @ 30`** (`666 MHz`), `2016×1136 @ 60` (`351 MHz`) | `MCLK0` (`gpio32` `24 MHz`), `reset` (`tlmm 46`), `vdda` (`tlmm 51` 2.8V), `vddd` (`pm660l_gpio 4` 1.05V), `vddio` (`pm660_l11` 1.8V), `afvdd` (`pm660l_l3` 2.8V `100 mA` HPM) |
    | **Rear Ultrawide (8 MP 120° f/2.2, FF)** | Samsung `S5K4H8` (`0x4088`) | `cci_i2c1 @ 0x2d` | `CSIPHY0 -> CSID0 -> ISPIF -> VFE0` | **`3264×2448 @ 30`** (`350 MHz`), `1920×1080 @ 60`, `816×612 @ 117` | `MCLK3` (`gpio35` `24 MHz`), `reset` (`tlmm 47`), `vdda` (`tlmm 49` 2.8V), `vddd` (`pm660l_gpio 3` 1.2V), `vddio` (`pm660_l11` 1.8V) |
    | **Front Selfie (16 MP f/2.0, FF)** | Samsung `S5K3P8SP` (`0x3108`) | `cci_i2c1 @ 0x10` | `CSIPHY2 -> CSID2 -> ISPIF -> VFE0` | **`4608×3456 @ 30`** (`672 MHz`), `2304×1728 @ 30` (`684 MHz`), `1280×720 @ 120` (`360 MHz`) | `MCLK1` (`gpio33` `24 MHz`), `reset` (`tlmm 52`), `vdda` (`tlmm 49` 2.8V), `vddd` (`pm660l_gpio 8` 1.05V), `vddio` (`pm660_l11` 1.8V) |
  * Enabled `&cci`, `&camss` (adding `<&mmcc CAMSS_TOP_GDSC>` as the 3rd power domain alongside `CAMSS_VFE0_GDSC` and `CAMSS_VFE1_GDSC`, `vreg_s5a_1p35` `<1224000>`..`<1352000>` `regulator-always-on` supplying PM660 `L1/L6/L7` and the `cam0/1/2` `vdig` GPIO switches, `camss` `vdda = vreg_l1a_1p225` and `vdd_sec = vreg_l1b_0p925`, and `clock-lanes = <7>` with 0-based `data-lanes = <0 1 2 3>`) in `sdm630-motorola-payton.dtsi` (`patches/0007-arm64-dts-qcom-sdm630-motorola-payton-Enable-CAMSS-C.patch`).
  * Found and fixed five upstream `qcom-camss` bugs blocking CSI-2 streaming on SDM630 / SDM660 (`CAMSS_660`) (`patches/0009-media-qcom-camss-Fix-SDM630-SDM660-ISPIF-CSIPHY-cloc.patch`):
    1. Allocated `camss->ispif` for `CAMSS_660` in `camss_probe()` so `msm_ispif0..3` probes and routes `CSID0..3 -> VFE0..1`.
    2. Mapped `csiphy->base_clk_mux` (`0x0ca00120..0x0ca00128`) for `CAMSS_660` in `msm_csiphy_subdev_init()`.
    3. Populated `csiphy_res_660[].clock_rate[4]` (`164.57..384 MHz`) so `csiphy_clk_src` scales out of its `19.2 MHz` XO reset state.
    4. Guarded `csiphy->timer_clk_rate` in `csiphy_set_clock_rates()` so non-timer clocks (`csi0..2_phy`) do not overwrite the D-PHY `t_hs_settle` timer reference frequency.
    5. Bypassed 1:1 `vfe_parent_dev_ops_get/put` on `CAMSS_660` (where `CSID0..3` sit in `CAMSS_TOP_GDSC` ahead of `ISPIF` and route dynamically to `VFE0..1` rather than `1:1` `CSID[id] -> VFE[id]`, leaving all other SoCs untouched), and guarded NULL `camss->genpd` on module unload.
  * Updated the generated sensor drivers in `patches/0008-media-i2c-Add-Samsung-S5K2L7-S5K4H8-and-S5K3P8SP-CSI.patch` (`scripts/42-enable-payton-cameras.py`, sourcing vendor tables from `vendor-blobs/`) to:
    * Report `vt_clk` in `V4L2_CID_PIXEL_RATE` (matching `HTS × VTS × FPS`), reject active pad-format changes with `-EBUSY` while streaming, guard `pm_runtime_get_if_active() <= 0`, allow `V4L2_CID_LINK_FREQ` updates during live mode transitions, and poll Samsung ISOCELL `FRM_CNT (0x0005) == 0xff` (`SW_STANDBY`).
    * Compute `s5k3p8sp` MIPI `link_freq` directly from its PLL registers `0x030c` / `0x030e` (`24 MHz / 4 * 114 = 684 MHz` for `2304×1728 @ 30 FPS` Mode 1, correcting vendor metadata's erroneous `366 MHz` entry).
    * Bind the rear primary (`s5k2l7`) Asahi Kasei `AK7371` VCM autofocus actuator on `cci_i2c0 @ 0x0c` (`V4L2_CID_FOCUS_ABSOLUTE` `0..1023`, 10-bit `DAC << 6` to reg `0x00..0x01`, mode reg `0x02`: `0x00` active during streaming / `0x40` standby) with `regulator-allow-set-load` + `regulator_set_load(..., 100000)` (`100 mA` HPM) on `vreg_l3b_2p8` (`pm660l_l3` = `afvdd`). (`s5k4h8` 120° ultrawide and `s5k3p8sp` front are fixed-focus hardware per `camera_config.xml`.)
  * Installed `/usr/local/bin/capture_payton_cameras.py` (2-pass auto-exposure + full 10-bit `SGRBG10P` demosaicer) on the persistent rootfs and saved verified live full-resolution captures in `build/camera-samples/`.
  * **Mobile Touch Camera App (`Megapixels 1.8.2` + `Loupe`):**
    * Configured `/etc/megapixels/config/motorola,payton-boe.ini` (`build/motorola,payton-boe.ini`) routing all three sensors (`rear` `s5k2l7`, `ultrawide` `s5k4h8`, `front` `s5k3p8sp`) through `ISPIF` to `msm_vfe0_rdi0` (`8`-byte RDI stride alignment, `GRBG10P`) with 60 FPS binned preview (`2016×1136` / `1920×1080`) on rear cameras, 30 FPS binned preview (`2304×1728`) with display flash on the front camera, and full 12 MP / 8 MP / 16 MP 10-bit RAW capture.
    * Built `/usr/local/bin/megapixels-payton` (`scripts/43-patch-megapixels-payton.py`) wrapped by `/usr/local/bin/megapixels` (`GSK_RENDERER=gl FD_MESA_DEBUG=gmem` for hardware OpenGL ES 3.1 viewfinder rendering on Adreno 508), adding clean `/dev/media0` mutable link reset/switching, synchronous zero-`fork()` software auto-exposure / auto-gain / dynamic `VBLANK` low-light shutter + gray-world auto-white-balance (`AsShotNeutral`), 60 FPS 2-stage coarse+fine + parabolic-interpolated Contrast-Detection Autofocus (**Tap-to-Focus** + **Continuous Auto-Focus** + **OpenGL ES amber/green square focus reticle**) driving `V4L2_CID_FOCUS_ABSOLUTE` on `s5k2l7`'s `AK7371` VCM, thread-safe pipeline shutdown, Adreno-safe GLSL blacklevel clamping, and `/etc/megapixels/postprocess.sh` (`scripts/postprocess.sh`: `dcraw_emu -w +M` + ARMv8 NEON `cjpeg`) paired with GNOME Image Viewer (`loupe`).
* **GUI Package Manager (`GNOME Software` + `apk-polkit-rs`):**
  * Installed `gnome-software`, `gnome-software-plugin-apk`, `apk-polkit-rs` (`apk-polkit-server` OpenRC service), and `alpine-appstream-downloader` so `wheel` user `moto` can browse, install, and remove Alpine APK packages directly from Phosh.

---

## 8. Deep Dive: Hexagon MPSS Baseband, 4G LTE & Multi-Constellation GNSS (`GPS` + `GLONASS`)

### 8.1 Architecture & Zero-Write eMMC Isolation
Motorola's Snapdragon 630/660 baseband (`4080000.remoteproc`, firmware `MPSS.AT.2.3.c8.6-00065-SDM660_GEN_PACK-1` / `M660_7048.65.01.101R`) drives both the cellular **SDR660** transceiver (`GSM`, `CDMA`, `WCDMA`, `4G LTE`) and the **multi-constellation GNSS engine** (`GPS`, `GLONASS`, `Galileo`, `BeiDou`, `SBAS`) over Qualcomm `AF_QIPCRTR` (`qrtr://0`, Node `0`). Because both subsystems share the SDR660 RF front-end, **QMI `LOC` (`service 16` v2) rejects satellite tracking with `QMI_LOC_SESSION_STATUS_PHONE_OFFLINE (6)` whenever QMI `DMS` is in `Mode: 'offline'`**. Bringing MPSS online unlocks both 4G LTE and GNSS simultaneously.

To guarantee zero risk of corrupting factory RF calibration or the Android fallback (`Slot _b`), all modem storage is 100% RAM-shadowed in `tmpfs` (`/run`) during boot (`scripts/10-motox4-hardware.start`):

```mermaid
flowchart LR
    subgraph eMMC["eMMC (/dev/mmcblk1 - Strictly Read-Only)"]
        ST["modemst1 / modemst2 / fsc"]
        FSG["fsg_b (ext4: payton_na.img.gz, 0.img.gz)"]
        PER["persist (/rfs/msm/mpss: shob.bin, dhob.bin, id_00)"]
    end
    subgraph Boot["Linux Boot & SMEM (/chosen + androidboot.*)"]
        MMI["mmi_unit_info.ko -> SMEM_ID_VENDOR0 (134)"]
        RAM_EFS["/run/rmtfs-ram -> rmtfs -r -s (2 MiB @ 0x85e00000)"]
        RAM_TFTP["/run/tqftp-rw -> tqftpserv (QRTR TFTP)"]
    end
    subgraph MPSS["Hexagon MPSS (4080000.remoteproc / Node 0)"]
        HOB["mot_model.c + mot_d_hob_crypto.c"]
        RFC["rfc_sdr660_payton_na_* (17 NA LTE Bands)"]
        LOC["QMI DMS (2) / NAS (3) / LOC (16)"]
    end
    subgraph Userspace["Alpine Linux / Phosh Userspace"]
        QMICLI["qmicli (4G LTE Cell & Network Scan)"]
        GNSS["motox4-gnss --serve /run/gnss-share.sock"]
        GEO["GeoClue -> GNOME Maps / Phosh Location"]
    end
    ST --> RAM_EFS
    FSG --> RAM_EFS
    PER --> RAM_TFTP
    MMI --> HOB
    RAM_EFS --> HOB
    RAM_TFTP --> HOB
    HOB --> RFC --> LOC
    LOC --> QMICLI
    LOC --> GNSS --> GEO
```

### 8.2 Four Root Causes Uncovered & Fixed
1. **Motorola `GZFSG` (`ext4` `fsg_b`) & `linux-msm/rmtfs` Fixes (`scripts/44-build-motorola-rmtfs.sh`):**
   * Disassembling Motorola's `/vendor/bin/rmt_storage` showed that `fsg_a`/`fsg_b` on `payton` are **`ext4` filesystems** storing signed gzipped EFS golden images (`payton_na.img.gz` -> `100,136` B for `/boot/modem_fsg`; `0.img.gz` -> `9,000` B empty signed golden stub for `/boot/modem_fsg_oem_1` & `/boot/modem_fsg_oem_2`), not raw EFS partitions. Feeding raw `ext4` block bytes as `modem_fsg` or rejecting `/boot/modem_fsg_oem_1`/`_2` caused EFS validation errors.
   * Patched `rmtfs/storage.c` to add `/boot/modem_fsg_oem_1` and `/boot/modem_fsg_oem_2`, and **fixed an upstream `linux-msm/rmtfs` inverted pointer check in `rmtfs_get_dev_error()`** (`rmtfs.c:319`: `if (rmtfd)` returned `QMI_RMTFS_ERR_INTERNAL` on valid handles and dereferenced `NULL` on invalid handles; fixed to `if (!rmtfd)`).
   * Updated `scripts/10-motox4-hardware.start` to mount `fsg_b` with `-o ro,noload`, decompress `payton_${radio}.img.gz` and `0.img.gz` into `/run/rmtfs-ram/`, copy `modemst1`/`modemst2`/`fsc` into `/run/rmtfs-ram/`, and run `rmtfs -r -o /run/rmtfs-ram -s` (also skipping `4080000.remoteproc` in the manual `remoteproc` start loop so `rproc->power` refcount stays `1`).
2. **Motorola Factory `shob.bin` / `dhob.bin` Calibration & `linux-msm/tqftpserv` Truncation Bug (`scripts/45-fix-tqftpserv-rsize.sh`):**
   * On boot, MPSS fetches `/readwrite/shob.bin` (`60,983` B XML Static Handset-Oriented Block calibration), `/readwrite/dhob.bin` (`16,384` B encrypted Dynamic HOB), `/readwrite/datablock/id_00` (`2,600` B), and `/readwrite/mot_rfs/imei_sv` over QRTR TFTP (`tqftpserv`). Without them, MPSS wrote `hob_report.txt` (`ERR: Can't access HOB file`).
   * Updated `scripts/10-motox4-hardware.start` to mount `persist` with `-o ro,noload`, copy `rfs/msm/mpss/*` into tmpfs `/run/tqftp-rw`, and symlink `/var/lib/tqftpserv -> /run/tqftp-rw`.
   * Discovered and fixed a critical upstream bug in `linux-msm/tqftpserv` (`handle_reader()`, `tqftpserv.c:789`): `if (last * client->blksize > client->rsize) return 0;` lacked a `client->rsize != 0` guard, causing **every multi-block TFTP read without a Qualcomm `rsize` option (`client->rsize == 0`) to terminate immediately after Block 1**, truncating `shob.bin` and `dhob.bin`! Patched `tqftpserv.c` to guard `client->rsize != 0` and track actual EOF blocks in `client->block`.
3. **Live QShrink 4.0 MPSS Diag F3 Decoding & `linux-msm/diag` Fixes (`scripts/46-fix-diag-router.sh`):**
   * Even after clean EFS and HOB TFTP transfers, MPSS booted into `Mode: 'offline'` (`Bands: 'none'`). Live `\0diag` NV/EFS2 inspection showed `NV 453` (`NV_FTM_MODE_I`) = `0`, but **`NV 1877` (`NV_RF_BC_CONFIG_I`), `NV 1878` (`NV_RF_HW_CONFIG_I`), and `NV 6828` (`NV_LTE_BC_CONFIG_I`) returned `NV_NOTACTIVE_S (5)`** alongside a `48`-byte `/mot_key_error` file (`0x00000005` × 4) in EFS root.
   * Fixed three upstream bugs in `linux-msm/diag` (`diag-router`) blocking early-boot F3 capture:
     1. `router/peripheral.c`: `peripheral_broadcast_msg_mask(NULL)` passed `range = NULL` into `diag_cntl_send_msg_mask()`, dereferencing `NULL` (`SIGSEGV`) on `DIAG_CMD_OP_SET_ALL_MSG_MASK` (`0x7d 0x05`).
     2. `router/masks.c`: `memset(msg_item->ptr, mask, ...)` smeared the low byte of `uint32_t mask` across all 4 bytes (`0x1c1c1c1c`).
     3. `router/peripheral-qrtr.c`: `err(1, "failed to connect...")` killed `diag-router` on transient QRTR `NEW_SERVER` races across `remoteproc` restarts.
   * Decompressed Motorola's `qdsp6m.qdb` (`zlib.decompress(raw[0x40:])` -> `23.4 MB` QShrink 4.0 database with `279,336` message hashes) and decoded live MPSS boot F3 packets (`0x99` QSR4 + `0x98` multi-packet + `0x79` extended), revealing the exact smoking guns:
     * `cmph.c:9196`: `=CM= RFM RF init status recvd new RF = 2 [FAIL], GPS = 1 [OK]`
     * `rfcommon_core.c:951`: `mot_sar_update ... deviceInfo-Product:Radio=0x0`
     * `mot_model.c:282/450`: `mmi_unit_info not found` / `Going online is not allowed, state = 0x%02x`
     * `mot_d_hob_crypto.c:342`: `failed to get serial number` (blocking PBKDF2 decryption of `dhob.bin`, where `NV 1877`, `NV 1878`, and `NV 6828` live!).
4. **Motorola SMEM `SMEM_ID_VENDOR0` (`134`) Unit Info Driver (`patches/0010-soc-qcom-add-motorola-smem-mmi-unit-info-driver.patch`, `scripts/mmi-unit-info/`, `scripts/47-build-mmi-unit-info.sh`):**
   * Motorola ships a single unified SDM630/SDM660 `modem.mbn` covering `payton` (Moto X4), `evert` (Moto G6 Plus), and `beckham` (Moto Z3 Play) across 19 regional RF cards (`rfc_sdr660_payton_na_*`, `payton_emea_*`, `payton_latam_*`, `payton_apac_*`, etc.). On Android, Motorola's downstream kernel writes `struct mmi_unit_info` (`version = 3`, `1,024` bytes) into Qualcomm SMEM item `SMEM_ID_VENDOR0` (`134`).
   * Implemented a clean GPL-2.0 mainline driver (`drivers/soc/qcom/mmi_unit_info.c` / `/lib/modules/7.3.6-sdm660+/extra/mmi_unit_info.ko`) that reads `/chosen` (`linux,hwrev`, `linux,seriallow`, `linux,serialhigh`, `mmi,powerup_reason`) and `/chosen/bootargs` (`androidboot.device=payton`, `androidboot.radio=NA`, `androidboot.serialno=...`, `androidboot.baseband=sdm`, `androidboot.carrier=...`) and populates `SMEM_ID_VENDOR0` via `qcom_smem_alloc()` + `qcom_smem_get()` before `rmtfs` starts `4080000.remoteproc`.
   * On the very next MPSS boot, `rfcommon_core.c:951` transitioned to `deviceInfo-Product:Radio=0x11` (`payton` + `NA`), `dhob.bin` decrypted cleanly, `rfcommon_nv_manager.c` reported `NV loading done (status = 1)`, and QMI `DMS` transitioned cleanly to **`Mode: 'online'`** (`HW restricted: 'no'`).

### 8.3 Hardware Verification Summary (4G LTE & Multi-Constellation GNSS)
* **Unlocked Band Capabilities (`qmicli -d qrtr://0 --dms-get-band-capabilities`):**
  * **4G LTE (17 Bands):** `1, 2, 3, 4, 5, 7, 8, 12, 13, 17, 20, 25, 26, 28, 38, 41, 66`
  * **3G WCDMA:** `850 (V), 900 (VIII), 1700 AWS (IV), 1900 PCS (II), 2100 (I)`
  * **2G GSM & CDMA:** `GSM 850/900/1800/1900`, `CDMA BC0/BC1/BC10`
* **Live SIM-less 4G LTE Cell Acquisition & Over-the-Air Carrier Scan:**
  * Both MIMO receive chains active (`RX Chain 0` & `RX Chain 1`, `Radio tuned: 'yes'`, `-74 dBm` RSSI), automatically camping in 3GPP Limited Service mode (`E-UTRA Band 12` serving cell with `Band 2` and `Band 66` inter-frequency neighbors monitored).
  * `qmicli -d qrtr://0 --nas-network-scan=network-type=lte` detected **7 live over-the-air 4G LTE networks**: **T-Mobile** (`310-260`), **Verizon** (`311-480`), **AT&T** (`310-410`), **US Cellular** (`311-580`), **FirstNet** (`313-100`), `311-588`, and `311-589`.
* **Native Multi-Constellation GNSS Client & GeoClue Server (`scripts/motox4-gnss.c`, `scripts/48-build-motox4-gnss.sh`):**
  * Because `qmicli` opens a transient `AF_QIPCRTR` socket per invocation (invalidating QMI `LOC` client state across calls) and `gnss-share` lacks a native QRTR `QMI LOC` driver, we built `/usr/local/bin/motox4-gnss` using `libqmi-glib` + `libqrtr-glib`.
  * **Cold-Start Indoor Benchmark:** Tracked **13 satellites with active SNR (`9 GPS` + `4 GLONASS`, `19–22` in view, SNR up to `37.7 dB-Hz`)** and achieved a **3D position lock (`3.0–4.0 m` horizontal accuracy)** in ~28 seconds.
  * **Phosh / GeoClue Integration:** Runs at boot as `motox4-gnss --serve /var/run/gnss-share.sock` (`root:geoclue`, `0660`), matching `/etc/geoclue/conf.d/` (`[network-nmea] nmea-socket=/run/gnss-share.sock`). The daemon keeps the GNSS engine idle (`0 mW` RF draw) until GeoClue or a client (`gnome-maps`, `nc -U /run/gnss-share.sock`) connects, streams `$GPGGA`, `$GNGNS`, `$GPRMC`, `$GPGSV`, `$GPGSA`, and `$GPVTG` at 1 Hz, and stops the QMI `LOC` session automatically when the last client disconnects.

---

## 9. Known Gaps, Hardware Limitations & Future Bring-Up Roadmap

The table and deep-dive subsections below document **every remaining hardware peripheral and software gap** on `motorola-payton`, with exact register/bus addresses verified from `device-dump/downstream-payton.dts` so future contributors can pick up any item directly.

| Priority / Area | Hardware Block & Exact Bus / Address | Mainline Driver / Stack | Current Gap & Effort Estimate |
| :--- | :--- | :--- | :--- |
| **9.1 Cellular Packet Data (`4G LTE` Internet)** | Qualcomm **`IPA v2.6L`** (`qcom,ipa@14780000`, BAM `@ 0x14784000`, `ipa-hw-ver = 6`, SMMU AP CB `0x19c0` / uC CB `0x19c2`) | `drivers/net/ipa/` (`CONFIG_QCOM_IPA`) + `ModemManager` | **High (Kernel Driver Port):** Mainline `qcom_ipa` starts at GSI-based IPA v3.1 (`MSM8998`/`SDM845`). Needs BAM-DMA transport + IPA v2.6L register table in `drivers/net/ipa/` to expose `wwan0`. |
| **9.1b SIM Carrier MCFG & VoLTE / Voice** | Hexagon MPSS `PDC` (`service 36`), `UIM` (`11`), `WMS` (`5`), `VOICE` (`9`) + `modem_pr/mcfg/configs/` | `libqmi` / `ModemManager` / `q6voice` / IMS | **Medium–High:** Staging `/lib/firmware/image/modem_pr/` enables carrier MCFG (`PDC`) + QMI SMS (`WMS`). Voice calls require Audio (9.2) + an open-source Qualcomm QMI VoLTE/IMS stack (not yet available in mainline Linux). |
| **9.2 Audio (Speakers, Earpiece, Mics, Headset)** | Cirrus Logic **Madera `CS47L35`** (`spi@c1b7000` CS `0` @ `25 MHz`, IRQ `tlmm 21`, reset `tlmm 55` + **SLIMbus** `slim@151c0000` `[00 00 60 63 fa 01]`) + **`CS35L35`** amp (`i2c@c176000 @ 0x40`, reset `tlmm 63`, IRQ `tlmm 76`) + QDSP6 ADSP (`15700000.remoteproc`) | `mfd-madera-spi`, `snd-soc-cs47l35`, `snd-soc-madera-slimbus` (`0019`), `snd-soc-cs35l35`, `snd-soc-sm8250` (`0020`), `slim-qcom-ngd-ctrl` (`0018`), `q6afe`/`q6asm`/`q6adm`, ALSA UCM2 + PulseAudio | **Working (`0016`–`0022`):** Speaker/earpiece (`CS35L35` c2c with `gpio3` push-pull `OPCLK`), internal mic (`IN1L`), and PulseAudio/Phosh audio verified live with zero `PDN_DONE` timeouts. Remaining: 3.5 mm jack auto-detection (no mainline `madera-extcon`), headset/secondary mics, and voice-call routing. |
| **9.3 Haptics / Vibrator** | PM660 SPMI ERM Haptics (`qcom,haptic@c000` on USID `1`, direct mode, square wave) | `qcom-pmi8998-haptics` + `feedbackd` | **Enabled & Verified (`0011`):** `/dev/input/event3` (`spmi_haptics`), `EVIOCSFF` rumble verified; `feedbackd` already running in Phosh. |
| **9.4 Rear Camera Flash / Torch & Charging LED** | PM660L (`USID 3`) Dual Flash LED (`led-0`, `1.5 A`) + Front Flash (`led-1`, `750 mA`) + PWM Charging LED (`ch 3`) | `leds-qcom-flash` & `leds-qcom-lpg` | **Enabled & Verified (`0011`):** `white:flash-0`, `white:flash-1`, and `white:charging` sysfs pulse verified; optional `flash-leds` V4L2 link to `s5k2l7` / Megapixels remains. |
| **9.5 Sensors (IMU, ALS, Proximity, Mag, Baro, SAR)** | ADSP Sensor Manager (`qcom_sns_reg` + `qcom_smgr` on `15700000.remoteproc` via QRTR/QMI) + Semtech **`SX9310`** SAR (`i2c@c176000 @ 0x28`, IRQ `tlmm 75`) | `CONFIG_QCOM_SNS_REG`, `CONFIG_IIO_QCOM_SMGR*`, `iio-sensor-proxy`, `CONFIG_SX9310` | **Working (`0011`–`0015`):** `SX9310` (`iio:device2`), `LSM6DS3` accel/gyro (`~9.70–10.00 m/s²` 1g, `~0.04 rad/s`), `MMC3630KJ` mag, and `TMD2725` prox/ALS all probe and stream live buffered samples and cached `in_*_raw` sysfs reads. Fixed `SNS_USAM` ADSP fatal crash (`PC=f01b3cac`, ~31 s post-boot) by adding 10 missing Motorola `sns.reg` groups (`1011`, `2710`, `3330`, `3331`, `10000`–`10004`, `10007`), fixing 4 truncated sizes (`20`/`2980` → `0x7e`, `1000`/`1001` → `0x0f`), and fixing the off-by-one bounds check (`>=` → `>`) in `qcom_sns_reg.c` (`0012`), plus fixing an OOB timestamp write and stack-pointer return in `qcom_smgr.c` (`0013`). Added cached `IIO_CHAN_INFO_RAW` (`0014`) and a 2 s `delayed_work` idle shutoff for on-change `PROX_LIGHT` (`0015`) paired with `build/81-motox4-proximity.rules` (`PROXIMITY_NEAR_LEVEL=32768`), enabling live **Phosh auto-rotation** (all 4 orientations; brief blank is normal `phoc`/`wlroots` transform reallocation) and live **optical proximity** (`0` FAR ↔ `65536` NEAR, verified in `monitor-sensor --proximity`: `0 -> 1 -> 0 -> 1 -> 0`). |
| **9.6 NFC** | NXP NCI (`nq@28` on `i2c@c1b6000 @ 0x28`, IRQ `tlmm 28`, VEN `tlmm 29`, FIRM `tlmm 30`, CLKREQ `pm660_gpio 4`) | `CONFIG_NFC_NXP_NCI_I2C` (`nxp-nci`) + `neard` / `nfcd` | **Probed (`0011`):** `nfc0` / `rfkill0` registered unblocked; install `neard`/`nfcd` and verify `BBCLK3` tag polling next. |
| **9.7 Fingerprint Reader** | FPC **`FPC1020`** (`fpc,fpc1020`, IRQ `tlmm 72`, `txout_boost_enable`) | TrustZone TA (`fpctzappfingerprint.mbn` via QSEECOM) | **Blocked / Hard:** Like most Qualcomm Android devices, the SPI controller connected to `FPC1020` is XPU-locked to TrustZone (`fpctzappfingerprint` TA), preventing direct HLOS Linux SPI / `libfprint` access without a TZ QSEECOM wrapper. |
| **9.8 USB-C OTG Host Mode & Role Switch** | `dwc3@a800000` + PM660 Type-C / SMBx OTG VBUS boost (`qcom_smbx`) | `dwc3-qcom` + PMIC Type-C `extcon` / `usb-role-switch` | **Low–Medium:** USB-C peripheral (`CDC-NCM`) + `+1.9 A` fast charging work today, but `dr_mode` / Type-C role-switch + OTG 5V VBUS boost regulator wiring is needed for automatic USB host mode (flash drives, keyboards, hubs). |
| **9.9 Deep System Suspend & Standby Power** | PSCI CPU idle / `s2idle` / RPM master stats / wake IRQs (`dsi`, `rmi4`, `qrtr`, `pm660`) | Kernel PM + Phosh suspend policy | **Medium:** Active CPU/GPU `devfreq`/`cpufreq` scaling works (`300 MHz` idle); validating deep RPM XO-shutdown during screen-off suspend (`mem` / `s2idle`) with clean Wi-Fi/modem/button wakeups is needed for multi-day battery standby. |
| **9.10 Upstream Submission & Userspace Polish** | Kernel patches `0001`–`0022` + `linux-msm` (`rmtfs`, `tqftpserv`, `diag`) + Mesa `fd5` A508 patch | `sdm660-mainline/linux` (PRs `#292`, `#305`, `#306`, `#307`, `#308`, `#309`, `#310`, `#311`, `#312`), `torvalds/linux`, `linux-msm`, `Mesa` | **Ongoing:** Land `#292` (SMMU/Adreno 508, `0001`–`0003`), `#305` (Venus, `0004`–`0005`), `#306` (WCN3990 PMU/BT, `0006`), `#307` (CAMSS/cameras, `0007`–`0009`), `#308` (haptics/LEDs/NFC/SAR, `0011`), `#309` (`qcom_sns_reg` / `qcom_smgr` fixes, `0012`–`0013`), `#310` (`qcom_smgr` cached `IIO_CHAN_INFO_RAW` + proximity keepalive, `0014`–`0015`), `#311` (`madera-slimbus` + `sm8250` audio drivers, `0019`–`0020`), and `#312` (`payton` `CS47L35`/`CS35L35` audio DTS/bindings/defconfig coordinated with `#278`, `0016`–`0018`, `0021`–`0022`); submit `0010` (`mmi_unit_info`); upstream the `rmtfs` / `tqftpserv` / `diag-router` bugfixes to `linux-msm`, and upstream the Freedreno `fd5` Adreno 508 `PKT4` register-preservation fix (`scripts/39-patch-mesa-fd5-a508.py`) to Mesa `src/freedreno/fdl` & `gallium/freedreno/a5xx` so binary patching `libgallium` is no longer needed on `apk upgrade`. |

### Detailed Notes on the Top Technical Gaps

#### 9.1 Cellular Packet Data (`IPA v2.6L`) & `ModemManager` Integration
* **Why `ModemManager` Currently Logs `Failed to find a net port in the QMI modem`:**
  * `ModemManager 1.22`'s `qcom-soc` plugin discovers all 36 QRTR QMI services on `qrtr://0`, then scans `sysfs` for a platform network interface (`wwan0` / `ipa`) bound to the SoC modem subsystem. It deliberately ignores virtual dummy interfaces (`/sys/devices/virtual/net/*`).
  * In `downstream-payton.dts`, SDM630's IP Accelerator is **`qcom,ipa@14780000` with `qcom,ipa-hw-ver = <0x06>` (`IPA v2.6L`)** paired with a **BAM DMA** controller at `0x14784000` (`bam-irq = 432`, `ipa-irq = 333`) and two `anoc2_smmu` context banks (`ipa_smmu_ap` SID `0x19c0`, `ipa_smmu_uc` SID `0x19c2`).
  * Mainline Linux's `drivers/net/ipa/` (`CONFIG_QCOM_IPA`) currently implements `IPA v3.1`+ using **GSI** (Generic Software Interface) DMA rings rather than **BAM** (Bus Access Manager) DMA pipes. Adding `IPA_VERSION_2_6L` support requires implementing a `dmaengine` (`qcom_bam_dma`) transport backend in `drivers/net/ipa/ipa_trans.c` alongside `IPA v2.6L` register offsets (similar to the WIP `ipa-v2` efforts on `msm8996` / `msm8953`).
* **SIM Card MCFG & SMS Readiness:**
  * If a physical SIM is inserted even before `IPA v2.6L` exists, circuit/control-plane QMI services (`UIM`, `DMS`, `NAS`, `WMS` for SMS, `PDC`) already work over `qrtr://0`. To enable automatic carrier MCFG selection (`mbn_hw.dig` / `mbn_sw.dig` requested in `tqftpserv.log`), expose `modem_b`'s `image/modem_pr/` tree under `/lib/firmware/image/modem_pr/` (read-only) so `tqftpserv` serves `/readonly/firmware/image/modem_pr/*` to MPSS.

#### 9.2 Audio Subsystem (`CS47L35` + `CS35L35` + `SLIMbus` + `QDSP6` ADSP)
* **Hardware Topology & Working Bring-Up (`0016`–`0022`):**
  1. **Control Plane:** Cirrus Logic **Madera `CS47L35`** (`rev 1`) sits on **BLSP2 SPI7** (`spi@c1b7000`, `reg = <0>`, `spi-max-frequency = <26000000>` → `25 MHz` with `clk_rcg2_floor_ops` from `0016`, `reset-gpios = <&tlmm 55 GPIO_ACTIVE_LOW>` with `0017`, `interrupts = <&tlmm 21 IRQ_TYPE_LEVEL_LOW>`), clocked from `sleep_clk` (`32.768 kHz`) via `pm660_gpios` `gpio2` (`mclk2`). `FLL1` generates `SYSCLK = 98.304 MHz`, `DSPCLK = 147.456 MHz`, and `OPCLK = 12.288 MHz` on `CS47L35 GPIO3` (`drive-push-pull; bias-disable; output-low;`, clearing `0x1705` `GP_DIR` so `OPCLK` drives `CS35L35 MCLK`).
  2. **Digital Audio Data Plane:** `CS47L35` streams multi-channel PCM over **Qualcomm SLIMbus NGD** (`slim@151c0000`, BAM `@ 0x15184000`, elemental address `[00 00 60 63 fa 01]`; note `slim@15240000` is WCN3990 BT/FM) into LPASS / QDSP6 ADSP (`15700000.remoteproc`, `adsp.mbn`), using `0018` (`qcom-ngd-ctrl` resume fix) and `0019` (`snd-soc-madera-slimbus`).
  3. **Loudspeaker / Earpiece Boost Amplifier:** Cirrus Logic **`CS35L35`** (`rev A0`, single hybrid earpiece/loudspeaker transducer) sits on **BLSP1 I2C2** (`i2c@c176000`, `reg = <0x40>`, `reset-gpios = <&tlmm 63 GPIO_ACTIVE_HIGH>`, `interrupts = <&tlmm 76 IRQ_TYPE_LEVEL_LOW>`, `cirrus,boost-ind-nanohenry = <1200>`), linked via codec-to-codec I2S (`cs47l35-aif1` → `cs35l35-pcm`, `48 kHz` `S16_LE` `2 ch`, `SCLK = 1.536 MHz`, `MCLK = 12.288 MHz`). With `GPIO3` driven as output, `cs35l35` IRQs fire cleanly with zero `PDN_DONE` timeouts.
  4. **ALSA UCM2 & PulseAudio:** `build/ucm2/{Motorola-Moto-X4.conf,HiFi.conf}` routes playback on `MultiMedia1` (`hw:X4,0`) to `Speaker` (`Analog=12`), `Earpiece` (`Analog=4`), or `Headphones` (`SLIMBUS_5_RX` → `HPOUT1L/R`), and mono capture on `MultiMedia2` (`hw:X4,1`) from `IN1L` (`MICBIAS2A` → `SLIMTX1`). PulseAudio 17.0 creates `alsa_output.platform-sound.HiFi__Speaker__sink` and `alsa_input.platform-sound.HiFi__Mic__source`; user confirmed all 3 speaker test tones, Phosh internal audio test, and internal mic capture work.
  5. **Remaining Audio Gaps:** 3.5 mm jack auto-detection (mainline lacks `extcon-madera` for `CS47L35` `accdet`), headset mic (`IN1BR`) & secondary/beamforming mics (`IN2L`/`IN2R`), and cellular voice-call audio routing.

#### 9.3–9.6 Quick-Win Mainline DT Enablements (Haptics, Torch/Flash LEDs, SAR, NFC)
These four subsystems already have mature mainline Linux kernel drivers and require **only Device Tree nodes in `sdm630-motorola-payton.dtsi` + Kconfig `=m`/`=y`**:
1. **PM660 ERM Vibrator (`qcom-spmi-haptics`):** Enable `haptics@c000` on `pm660_1` (`actuator-type = ERM`, `vmax = 2750 mV`, `ilim = 240 mA`) -> immediate tactile feedback in Phosh (`feedbackd`).
2. **PM660L Dual Rear Camera Flash / Torch (`leds-qcom-flash`) & Notification LED (`leds-qcom-lpg`):** Enable `flash-led@d300` (`led-0`, `led-1`) and `lpg` / `rgb@d000` on `pm660l` -> immediate Flashlight toggle in Phosh Quick Settings, hardware flash support for `s5k2l7`, and charging status LED.
3. **ADSP Sensors (`qcom_sns_reg` + `qcom_smgr`) & `SX9310` SAR:** Enabled and live-verified with `0011`–`0015`, `/lib/firmware/qcom/sensors/sns.reg`, and `build/81-motox4-proximity.rules` (no FastRPC `sscd` needed — `qcom_sns_reg` serves `SNS_REG2` directly over QRTR/QMI), including live Phosh auto-rotation across all 4 orientations and optical proximity (`0` FAR ↔ `65536` NEAR) via `iio-sensor-proxy` `3.5`.
4. **NXP NCI NFC (`nxp-nci-i2c`):** Enable `blsp2_i2c2` (`i2c@c1b6000`) with `nfc@28` (`interrupts = <&tlmm 28>`, `enable-gpios = <&tlmm 29>`, `firmware-gpios = <&tlmm 30>`, `BBCLK3`).

#### 9.10 Userspace Maintenance Note: Mesa `libgallium` Binary Patch Persistence
* Currently, `/usr/lib/libgallium-24.2.8.so` on the persistent Alpine `3.21` rootfs carries the binary patch from `scripts/39-patch-mesa-fd5-a508.py` (preventing Freedreno `fd5` from overwriting Adreno 508's `hbb = 1` and `DBG_ECO_CNTL` bits). Running `apk upgrade` when a new `mesa` package revision is published will overwrite `/usr/lib/libgallium-*.so` until the fix is upstreamed into Mesa source (or `scripts/39-patch-mesa-fd5-a508.py` is re-run against the upgraded `.so`).

---

## 10. Complete Active Firmware & Microcode Inventory

Extracted directly from the active Slot `_a` non-HLOS partitions, `/lib/firmware/` blobs (`SHA-256` prefix verified), `fsg_b` release metadata, QMI `DMS`, kernel `dmesg`, and `sysfs` on `motorola-payton` (`XT1900-1`, `SDM630` rev `1.0`, `soc_id = 318`).

### 10.1 Boot Chain & Secure World Firmware (Active Slot `_a` eMMC Partitions)
All boot-chain partitions originate from Motorola's August 2020 `payton_fi` factory package (`MBM-3.0-payton_fi-*-200820`):

| Partition | Component / Role | Qualcomm Image Version (`QC_IMAGE_VERSION_STRING`) | Motorola / OEM Build Tag | Build Date / Timestamp |
| :--- | :--- | :--- | :--- | :--- |
| `xbl_a` | Extensible Bootloader (EL3 SBL / DDR training) | `BOOT.XF.1.4-00262-S660LZB-1` (+ embedded `TZ.BF.4.0.7-00165`) | `MBM-3.0-payton_fi-b24b3b6a2-200820` (`ilclbld156 hudsoncm`) | **`2020-08-20 10:34`** |
| `abl_a` | Android Bootloader (UEFI `LinuxLoader.efi`) | — | `MBM-3.0-payton_fi-eca8056931-200820` | **`2020-08-20`** (`200820`) |
| `tz_a` | TrustZone Secure Monitor / QSEE (`v0x1001000`, PSCI `v1.0`) | `TZ.BF.4.0.7-00194` (`VARIANT=KAJAANAAA`) | `MBM-3.0-payton_fi-68ee948c3-200820` | **`2020-06-19 10:02:22`** (QSEE) / **`2020-08-20`** (MBM) |
| `hyp_a` | QHEE EL2 Stage-2 SMMU Hypervisor | `TZ.BF.4.0.7-00194` (`VARIANT=KAJAANAAA`) | `MBM-3.0-payton_fi-68ee948c3-200820` | **`2020-06-19`** (QHEE) / **`2020-08-20`** (MBM) |
| `rpm_a` | Resource Power Manager (Cortex-M3 power/clock arbiter) | `RPM.BF.1.8-00067` (`VARIANT=AAAAANAZR`) | `MBM-3.0-payton_fi-f97e5eb-200820` (`ilclbld156`) | **`2020-08-20`** (`Aug 20 2020`) |
| `pmic_a` | PM660 / PM660L SPMI PSI Firmware | — | `MBM-3.0-payton_fi-b24b3b6a2-200820` | **`2020-08-20`** (`200820`) |
| `devcfg_a`, `keymaster_a`, `cmnlib_a`, `cmnlib64_a`, `storsec_a` | TZ Device Config, Keymaster TA, Common Libraries & Storage Sec | (`TZ.BF.4.0.7` companion images) | `MBM-3.0-payton_fi-68ee948c3-200820` | **`2020-08-20`** (`200820`) |

### 10.2 Mainline Linux Loaded Subsystem Firmware (`/lib/firmware/` & `fsg_b`)

| Subsystem | Active Firmware Path(s) & Size (`SHA-256` Prefix) | Firmware / Microcode Version & Variant | Build Date / Timestamp |
| :--- | :--- | :--- | :--- |
| **Modem Boot Auth (`MBA`)** | `/lib/firmware/qcom/sdm630/motorola/payton/mba.mbn` (`238,256` B, `1275ca533641`) | `MPSS.AT.2.3.c8.6-00065-SDM660_GEN_PACK-1` | **`2020-02-24 02:08:10`** (`20200224_020810`) |
| **Hexagon Baseband (`MPSS` / `4G LTE` / `GNSS`)** | `/lib/firmware/qcom/sdm630/motorola/payton/modem.mbn` (`56,647,904` B, `a9fd422377d3`) + `modemr.jsn` / `modemuw.jsn` | **QC:** `MPSS.AT.2.3.c8.6-00065-SDM660_GEN_PACK-1` (`sdm660.gen.prodQ`)<br>**Motorola SW (QMI DMS):** `M660_7048.65.01.101R` (`ilclbld116/hudsonmd/5208b02`) | **`2020-02-24 02:08:10`** (pack tag) / **`2020-02-24 10:00:00`** (QMI DMS header) |
| **Modem EFS Golden Bundle (`FSG`)** | `fsg_b:/payton_na.img.gz` (`91,193` B -> `100,136` B) & `0.img.gz` (`4,423` B -> `9,000` B) staged in `/run/rmtfs-ram/` | `FSG-660-01.102` (`mcfg_ver: 01.102`, `product: m660`, `flavor: customer`, `ilclbld117`) | **`2019-07-03 11:46:49 CDT`** |
| **Hexagon Audio/Sensor DSP (`ADSP`)** | `/lib/firmware/qcom/sdm630/motorola/payton/adsp.mbn` (`11,875,948` B, `7c566964b603`) + `adspr.jsn` / `adsps.jsn` / `adspua.jsn` | `ADSP.VT.4.0-00352-SDM660-2` (`660.adsp.prodQ`, `ilclbld156`) | **`2018-09-03 02:59:30`** (`20180903_025930`) |
| **ADSP Sensor Registry (`qcom_sns_reg`)** | `/lib/firmware/qcom/sensors/sns.reg` (`27,426` B, `d0627bfc3708`) — copied read-only from `persist/sensors/sns.reg` | Motorola `payton` binary registry (`0x6b22` bytes; includes groups `1011`, `2710`, `3330`–`3331`, `10000`–`10004`, `10007`) | Device-specific factory/calibration blob |
| **WCN3990 Wi-Fi Modem DSP (`tqftpserv`)** | `/lib/firmware/qcom/sdm630/motorola/payton/wlanmdsp.mbn` (`3,716,676` B, `6fcea2ea2f49`) | `WLAN.HL.1.0.1.c2-00498-QCAHLSWMTPLZ-1.256948.1.276767.1` (`QCAHLAWPDLQ`, QMI `fw_version 0x101b81f2`, `ath10k` API `5`, `htt-ver 3.56`, `wmi-op 4`, `crc32 b3d4b790`) | **`2020-04-23 22:30`** |
| **WCN3990 Wi-Fi Board & Feature Desc (`ath10k_snoc`)** | `/lib/firmware/ath10k/WCN3990/hw1.0/board.bin` (`19,152` B, `0f3b866ca613`) + `firmware-5.bin` (`60` B, `fef6539e0127`) | WCN3990 `hw1.0` (`chip_id 0x140`, `soc_id 0x40640000`, `board_id 0xff`), `ath10k-fw` API 5 feature wrapper (`wowlan`, `mgmt-tx-by-reference`, `non-bmi`) | Packaged from stock `bdwlan.bin` (2020 factory image) |
| **WCN3990 Bluetooth 5.0 (`hci_qca` / `btqca`)** | `/lib/firmware/qca/crbtfw21.tlv` (`120,032` B, `ac8275dec17a`) + `/lib/firmware/qca/crnv21.bin` (`4,497` B, `03f641afe66e`) | `BTFM.CHE.2.1.1.c2-00171-QCACHROMZ-1.257614.1` (SoC `0x40020140`, ROM `0x0201`, Controller `0x01400201`, Patch `0x01`, AOSP ext `v0.96`) | **`2020-02-12 05:10:40`** (`Feb 12 2020 05:10:40`) |
| **Venus 4.4 Video Codec (`qcom-venus`)** | `/lib/firmware/qcom/sdm630/motorola/payton/venus.mbn` (`965,916` B, `5541aa0ae934`; symlinked at `qcom/venus-4.4/venus.{mbn,mdt}`) | `VIDEO.VE.4.4-00060` (`VARIANT=PROD`, `OEM=CRM`, `HFI_VERSION_3XX`) | **`2019-05-01 00:23:24`** (`May  1 2019 00:23:24`) |
| **Adreno 508 GPU ZAP Shader (`msm`)** | `/lib/firmware/qcom/sdm630/motorola/payton/a508_zap.mbn` (`17,492` B, `6f1d73072e47`) | Motorola-signed Adreno 508 (`rev 0x05000800`, speedbin `0x92`) TZ shader (`Motorola Attestation CA 685-10`) | Cert notBefore **`2017-03-20`** (shipped in `2020-08-20` vendor image) |
| **Adreno A5xx CP Microcode (`msm`)** | `/lib/firmware/qcom/a530_pfp.fw` (`17,108` B, `2a51c25b1f72`) & `/lib/firmware/qcom/a530_pm4.fw` (`19,652` B, `a02c9be11787`) | **PFP:** `0x005ff11a` (`v1.26`)<br>**PM4 / ME:** `0x005ff066` (`v0.102`) *(Adreno 508 has no GPMU)* | Upstream `linux-firmware` redistributable A5xx microcode |
| **Wi-Fi Regulatory DB (`cfg80211`)** | `/lib/firmware/regulatory.db` (`5,440` B, `eae66b574d87`) + `regulatory.db.p7s` (`1,085` B) | `wireless-regdb` signed database (Alpine `3.21`) | **`2024-09-09`** (package build date) |

### 10.3 On-Chip Peripheral Controller Firmware (Reported via Hardware Buses)

| Hardware Component | Bus / Sysfs Node | Manufacturer & Model | Controller Firmware / Revision | Date Code |
| :--- | :--- | :--- | :--- | :--- |
| **Touchscreen Controller** | `i2c-0` (`0-0020` -> `rmi4-00.fn01`) | Synaptics `TD4300test` (integrated BOE TD4300 TDDI) | **Firmware ID `2614868`** (`0x27e634`) | N/A (embedded in RMI4 F01) |
| **Internal 64 GB eMMC 5.1** | `c0c4000.mmc` (`mmc1:0001`) | SK hynix `HCG8a4` (`manfid 0x000090`, `oemid 0x014a`) | **Firmware rev `0xa2`** (`0xa200000000000000`), `hwrev 0x0` | **`09/2018`** |
| **microSD Card (Rootfs)** | `c084000.mmc` (`mmc2:1388`) | `USD00` (`manfid 0x00009c`, `oemid 0x534f`) | `fwrev 0x0`, `hwrev 0x1` | **`12/2018`** |
