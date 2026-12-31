# Mainline Linux on Motorola Moto X4 (`motorola-payton`)

Mainline Linux kernel (`7.3` / `7.4`, `sdm660-mainline/linux`) bring-up, upstream driver fixes, and Alpine Linux + Phosh mobile userspace tooling for the **Motorola Moto X4** (`payton`, Qualcomm Snapdragon 630 `SDM630`, `XT1900-1` 4 GB RAM / 64 GB eMMC Android One variant).

See **[HARDWARE_REPORT.md](HARDWARE_REPORT.md)** for the full hardware profile, memory map, SMMU context-bank table, benchmarks, root-cause write-ups, [known gaps / future roadmap (§9)](HARDWARE_REPORT.md#9-known-gaps-hardware-limitations--future-bring-up-roadmap), and the [complete active firmware & microcode version inventory (§10)](HARDWARE_REPORT.md#10-complete-active-firmware--microcode-inventory).

---

## Working Hardware Matrix

| Subsystem | Hardware | Driver / Stack | Status |
| :--- | :--- | :--- | :--- |
| **SoC & Boot** | Qualcomm `SDM630` (8× Cortex-A53), A/B Slot `boot_a` | `initramfs-init.sh` -> microSD `ext4` (`motox4_root`), `qbootctl` | Working |
| **SMMU / IOMMU** | `anoc2_smmu@16c0000` (`IDR1.NUMCB=11`, `7` HLOS CBs) | `arm-smmu-qcom` (`0001`) | Working |
| **Display & Touch** | BOE `TD4300` `1080×1920` LTPS IPS + Synaptics RMI4 TDDI | `msm_dpu` + `panel-boe-td4300` + `rmi_i2c` | Working (60 Hz, zero boot/wake static) |
| **3D GPU** | Qualcomm Adreno 508 (`FD508`, `370–700 MHz`) | `msm` (`0002`, `0003`) + Mesa Freedreno (`39-patch-mesa-fd5-a508.py`, `FD_MESA_DEBUG=gmem`) | Working (hardware GLES 3.1) |
| **CPUFreq & Thermal** | Perf cluster `2.208 GHz` / Power cluster `1.843 GHz` | `qcom-cprh` + `qcom-cpufreq-osm` + SAWv4.1 L2 AVS | Working (`schedutil` + passive cooling) |
| **USB & Charging** | USB-C `dwc3` (`CDC-NCM`) + PM660 SMBx Charger & Fuel Gauge | `qcom_smbx` (`charge_behaviour=auto`) + `qcom_fg` | Working (`+1.4–1.9 A` fast charge) |
| **Wi-Fi** | Qualcomm `WCN3990` (`802.11a/b/g/n/ac`) | `ath10k_snoc` + `pwrseq-qcom-wcn` (`0006`) + `qcom_q6v5_mss` + read-only RAM `rmtfs` | Working (`NetworkManager` GUI + CLI) |
| **Bluetooth 5.0** | Qualcomm `WCN3990` (`blsp2_uart1` @ `3.2 Mbps`) | `hci_qca` / `btqca` + `pwrseq-qcom-wcn` (`0006`) + `bluez` | Working |
| **HW Video Codec** | Qualcomm Venus 4.4 (`VIDEO.VE.4.4-00060`, `HFI 3xx`) | `qcom-venus` (`0004`, `0005`) | Working (`1080p60` H.264/HEVC/VP9 decode & H.264/HEVC encode) |
| **Rear Main Camera** | Samsung `S5K2L7SA` (12 MP f/2.0 `GRBG10P`) + `AK7371` VCM | `qcom-camss` (`0009`) + `s5k2l7` (`0007`, `0008`) + Megapixels CDAF (`43`) | Working (60 FPS preview, tap & continuous AF, 12 MP capture) |
| **Rear Ultrawide** | Samsung `S5K4H8` (8 MP 120° f/2.2 `GRBG10P`, fixed-focus) | `qcom-camss` + `s5k4h8` (`0007`, `0008`) | Working (60 FPS preview, 8 MP capture) |
| **Front Selfie Camera** | Samsung `S5K3P8SP` (16 MP f/2.0 `GRBG10P`, fixed-focus) | `qcom-camss` + `s5k3p8sp` (`0007`, `0008`) | Working (30 FPS preview + display flash, 16 MP capture) |
| **4G LTE Baseband** | Qualcomm Hexagon MPSS + `SDR660` (`rfc_sdr660_payton_na_*`) | `qcom_q6v5_mss` + `mmi_unit_info` (`0010`) + patched `rmtfs` (`44`) & `tqftpserv` (`45`) | Working (`Mode: 'online'`, all 17 NA LTE bands, SIM-less 4G LTE cell camp & network scan; SDM630 IPA v2.6L packet data N/A in mainline) |
| **GPS / GNSS** | Qualcomm `SDR660` Multi-Constellation GNSS (`GPS` + `GLONASS`) | `motox4-gnss` (`QMI LOC` v2 over `qrtr://0` -> `/var/run/gnss-share.sock`) | Working (`13+` tracked SVs, `3–4 m` 3D fix accuracy, on-demand GeoClue NMEA stream) |
| **Haptics / Vibrator** | PM660 SPMI ERM Haptics (`qcom,haptic@c000` on USID `1`) | `qcom-pmi8998-haptics` (`0011`) + `feedbackd` | Working (`spmi_haptics`, `/dev/input/event3`, `EVIOCSFF` rumble verified) |
| **Flash / Torch & LED** | PM660L Dual Flash (`leds@d300`) + Front Flash + PWM Charging LED (`leds@d000`) | `leds-qcom-flash` + `leds-qcom-lpg` (`0011`) | Working (`white:flash-0`, `white:flash-1`, `white:charging` sysfs verified) |
| **SAR Proximity** | Semtech `SX9310` (`blsp_i2c2 @ 0x28`, IRQ `tlmm 75`) | `sx9310` (`0011`, `iio:device2`) | Probed cleanly (4 IIO channels `in_proximity0..3_comb` exposed) |
| **NFC** | NXP NCI (`blsp_i2c6 @ 0x28`, IRQ `28`, EN `29`, FIRM `30`, `pm660_gpio 4`) | `nxp-nci_i2c` (`0011`, `nfc0` / `rfkill0`) | Probed cleanly (unblocked; userspace `neard` / `nfcd` not yet installed) |
| **ADSP Sensors** | `LSM6DS3` Accel/Gyro, `MMC3630KJ` Mag, `TMD2725` Prox/ALS, Moto Approach | `qcom_sns_reg` (`0012`) + `qcom_smgr` (`0013`–`0015`) + `iio-sensor-proxy` | Working (all 4 IIO streams, live Phosh auto-rotation across all 4 orientations, and optical proximity `0`/`65536` via `PROXIMITY_NEAR_LEVEL=32768`) |
| **Audio** | Cirrus Logic `CS47L35` (`spi@c1b7000` + `slim@151c0000`) + `CS35L35` amp (`i2c@c176000 @ 0x40`) + QDSP6 ADSP | `madera-spi`, `cs47l35`, `madera-slimbus` (`0019`), `cs35l35`, `sm8250` (`0020`), `slim-qcom-ngd-ctrl` (`0018`), ALSA UCM2 + PulseAudio | Working (speaker/earpiece, internal mic, and Phosh audio/volume controls verified; 3.5 mm jack auto-detect pending `madera-extcon`) |

### Known Gaps & Remaining Peripherals (See [`HARDWARE_REPORT.md` §9](HARDWARE_REPORT.md#9-known-gaps-hardware-limitations--future-bring-up-roadmap) for Full Bus/GPIO/Driver Specs)

| Subsystem | Hardware on `motorola-payton` | Current Status & Blocker / Next Step |
| :--- | :--- | :--- |
| **4G LTE Mobile Data (`wwan0`)** | Qualcomm **`IPA v2.6L`** (`0x14780000` + BAM `@ 0x14784000`) | Not yet working — mainline `qcom_ipa` only supports GSI-based IPA v3.1+; needs BAM-DMA transport + IPA v2.6L offsets (also required for `ModemManager` net-port binding). |
| **Voice Calls & VoLTE** | Hexagon MPSS `VOICE` + Audio DSP + IMS | Not yet working — requires an open-source Qualcomm QMI VoLTE/IMS stack and voice DAI routing. (Control-plane QMI & SMS `WMS` work over `qrtr://0`.) |
| **Audio Extras (Jack Detect / Secondary Mics)** | Cirrus Logic `CS47L35` `accdet` + secondary/headset mics | Speaker/earpiece, headphones (manual port switch), internal mic, and PulseAudio UCM2 work (`0016`–`0022`). Remaining: 3.5 mm jack auto-detection (no mainline `madera-extcon`), headset/secondary mics, and voice-call routing. |
| **NFC Userspace Stack** | NXP NCI (`nfc0`) | Kernel driver probes cleanly (`0011`); install/configure `neard` or `nfcd` + verify `BBCLK3` tag polling. |
| **Fingerprint Reader** | FPC **`FPC1020`** (`irq = tlmm 72`) | Blocked — SPI bus is XPU-locked to TrustZone (`fpctzappfingerprint.mbn` via QSEECOM). |
| **USB-C OTG Host & Deep Suspend** | `dwc3@a800000` + PM660 Type-C / RPM sleep | Peripheral mode + fast charging work; OTG host VBUS/role-switch and deep screen-off RPM suspend tuning remain. |

---

## Repository Layout

* **[`HARDWARE_REPORT.md`](HARDWARE_REPORT.md)** — Complete hardware documentation, downstream DT/firmware analysis, and bring-up notes.
* **[`patches/`](patches/)** — Kernel patches for `sdm660-mainline/linux` (`0001`–`0003` in PR `#292`, `0004`–`0005` in PR `#305`, `0006` in PR `#306`, `0007`–`0009` in PR `#307`, `0011` in PR `#308`, `0012`–`0013` in PR `#309`, `0014`–`0015` in PR `#310`, `0019`–`0020` in PR `#311`, `0016`–`0018` & `0021`–`0022` in PR `#312`, plus `0010` on `motox4-modem-gps`):
  * `0001` — `iommu/arm-smmu-qcom`: Clamp SDM630 `A2NOC` SMMU context banks (`11 -> 7`) to match QHEE Stage-2 mappings.
  * `0002` — `drm/msm/a5xx`: Program `UCHE` highest-bank-bit on Adreno 508.
  * `0003` — `drm/msm/a5xx`: Raise Adreno 508 `inactive_period` to `250 ms`.
  * `0004` — `arm64: dts: qcom: payton`: Enable Qualcomm Venus video codec.
  * `0005` — `media: venus`: Fix HFI 3xx CP IOVA reservation (`IS_V3`), static encoder buffer scheduling, NULL EOS drain, and H.264 8×8 transform.
  * `0006` — `arm64: dts: qcom: payton`: Add `qcom,wcn3990-pmu` shared power sequencer for Wi-Fi & Bluetooth and enable WCN3990 Bluetooth on `blsp2_uart1`.
  * `0007` — `arm64: dts: qcom: payton`: Enable CCI, CAMSS (`CAMSS_TOP_GDSC`), camera LDOs (`100 mA` HPM `vreg_l3b_2p8`), and all 3 cameras.
  * `0008` — `media: i2c`: Add V4L2 CCI subdev drivers for Samsung `S5K2L7` (+ `AK7371` VCM), `S5K4H8`, and `S5K3P8SP`.
  * `0009` — `media: qcom: camss`: Fix `CAMSS_660` ISPIF allocation, CSIPHY clock mux & rates, timer clock preservation, and CSID parent ops.
  * `0010` — `soc: qcom: mmi_unit_info`: Populate Motorola `SMEM_ID_VENDOR0` (`134`) unit info (`struct mmi_unit_info` v3) from `/chosen` and `androidboot.*` so Hexagon MPSS unlocks `dhob.bin` RF calibration and selects the `payton` RF card.
  * `0011` — `arm64: dts: qcom: payton`: Enable PM660 ERM haptics (`&pm660_haptics`), PM660L dual rear flash/torch + front flash (`&pm660l_flash`), white front charging LED (`&pm660l_lpg`), Semtech `SX9310` SAR (`&blsp_i2c2`), and NXP NCI NFC (`&blsp_i2c6`).
  * `0012` — `soc: qcom: sns_reg`: Add 10 missing Motorola/`payton` registry groups (`1011`, `2710`, `3330`, `3331`, `10000`–`10004`, `10007`), fix 4 truncated sizes (`20`/`2980` → `0x7e`, `1000`/`1001` → `0x0f`), and fix the `>=` → `>` bounds check that otherwise causes an `SNS_USAM` ADSP fatal crash.
  * `0013` — `iio: qcom_smgr`: Copy report samples into an 8-byte aligned 24-byte buffer for `iio_push_to_buffers_with_ts()` (fixing an OOB timestamp write into `samples[1]`) and move `samp_freq_vals[3]` out of stack into `struct qcom_smgr_iio_priv`.
  * `0014` — `iio: qcom_smgr`: Add cached `IIO_CHAN_INFO_RAW` (`in_*_raw`) sysfs support across `qcom_smgr` and its 5 client drivers so `iio-sensor-proxy` drives live Phosh auto-rotation (`iio-poll-accel`) and proximity detection (`iio-poll-proximity`).
  * `0015` — `iio: qcom_smgr`: Keep on-change `SNS_SMGR_SENSOR_TYPE_PROX_LIGHT` armed across raw polls with a 2 s `delayed_work` idle shutoff (`system_dfl_wq`) so `TMD2725` reports live `far`/`near` transitions (`0` ↔ `65536`) to `iio-sensor-proxy`.
  * `0016` — `clk: qcom: gcc-sdm660`: Use `clk_rcg2_floor_ops` for all 8 BLSP QUP SPI clocks so `CS47L35` (26 MHz max) clocks at 25 MHz instead of 50 MHz (based on `sdm660-mainline/linux#278`).
  * `0017` — `mfd: madera`: Request `/RESET` with `GPIOD_ASIS` and explicitly assert physical low regardless of DT polarity (based on `sdm660-mainline/linux#278`).
  * `0018` — `slimbus: qcom-ngd-ctrl`: Restore `NGD_INT_EN` and `NGD_RX_MSGQ_CFG` on runtime resume when logical address is retained (based on `sdm660-mainline/linux#278`).
  * `0019` — `ASoC: codecs: madera`: Add `snd-soc-madera-slimbus` stream driver binding `0x01fa:0x6360` (`CS47L35`) with `madera_slim_dai_ops` and channel-map reporting.
  * `0020` — `ASoC: qcom: sm8250`: Add `CS47L35` FLL1/SYSCLK/DSPCLK/OPCLK init, SLIMbus channel-map forwarding, flexible channel fixups, and `CS35L35` codec-to-codec I2S link support.
  * `0021` — `arm64: dts: qcom: sdm630`: Add disabled audio SLIMbus NGD controller (`151c0000`) and BAM (`15184000`) nodes (based on `sdm660-mainline/linux#278`).
  * `0022` — `arm64: dts: qcom: payton`: Enable `CS47L35` (`blsp_spi7` + `slim_ngd` + `gpio3` push-pull `OPCLK`), `CS35L35` (`blsp_i2c2@0x40`, `1.2 µH` boost inductor, active-high reset), `q6asmdai` `MultiMedia1`/`2`, and `&sound` card routing.
* **[`build/81-motox4-proximity.rules`](build/81-motox4-proximity.rules)** — Udev rule setting `PROXIMITY_NEAR_LEVEL=32768` for `qcom-smgr-prox` (`TMD2725`).
* **[`build/ucm2/`](build/ucm2/)** — ALSA UCM2 profiles (`Motorola-Moto-X4.conf`, `HiFi.conf`) exposing `Speaker`, `Earpiece`, `Headphones`, and `Mic` (`MultiMedia1` playback / `MultiMedia2` capture) to PulseAudio and Phosh.
* **[`build/motorola,payton-boe.ini`](build/motorola,payton-boe.ini)** — Megapixels `1.8.2` camera pipeline configuration (`GRBG10P` across all three sensors).
* **[`scripts/`](scripts/)** — Build, rootfs, userspace patch, and defensive flashing tools:
  * `20-build-persistent-rootfs.sh` — Builds the persistent Alpine `3.21` rootfs for microSD (`LABEL=motox4_root`).
  * `initramfs-init.sh` & `21-build-switchroot-bootimg.sh` — Packs the `zstd -19` switch-root `boot_a` image (`<= 30,720,000` bytes) with SHA-256 manifest-gated module sync.
  * `flash-boot-a.sh` & `recover-via-slot-b.ps1` — Defensive `boot_a` flasher (eMMC `PARTNAME=boot_a` verification, `/root/boot_a.prev.img` backup/rollback, readback SHA-256 check) and Slot B recovery helper.
  * `39-patch-mesa-fd5-a508.py` & `apply-gpu-perf.sh` — Freedreno `fd5` Adreno 508 register-clobber fix and GPU `devfreq` tuning.
  * `42-enable-payton-cameras.py` — Generates sensor drivers/patches from vendor tables (placed locally in gitignored `vendor-blobs/`) and builds the camera kernel image.
  * `43-patch-megapixels-payton.py` & `postprocess.sh` — Adds synchronous SW Auto-Exposure/Gain/`VBLANK`, Gray-World AWB, 60 FPS 2-stage + parabolic CDAF tap/continuous autofocus, OpenGL ES focus reticle, and LibRaw + NEON `cjpeg` DNG development to Megapixels `1.8.2`.
  * `44-build-motorola-rmtfs.sh`, `45-fix-tqftpserv-rsize.sh`, `46-fix-diag-router.sh` — Fixes Motorola `/boot/modem_fsg_oem_1`/`_2` partition mappings and an inverted NULL pointer check in `linux-msm/rmtfs`, fixes an `rsize == 0` multi-block read truncation bug in `linux-msm/tqftpserv`, and fixes three mask/QRTR bugs in `linux-msm/diag`.
  * `47-build-mmi-unit-info.sh` & `mmi-unit-info/` — Builds the `mmi_unit_info.ko` Motorola SMEM `SMEM_ID_VENDOR0` kernel module.
  * `48-build-motox4-gnss.sh` & `motox4-gnss.c` — Builds `motox4-gnss`, a native `libqmi-glib` + `libqrtr-glib` QRTR `QMI LOC` client and on-demand GeoClue `/var/run/gnss-share.sock` NMEA-0183 server.

> **Note:** No proprietary firmware binaries (`.mbn`, `.mdt`, `.so`), partition dumps, or SSH keys are stored in this repository. Extract firmware directly from your own device's stock/LineageOS partitions (`slot _b`).
