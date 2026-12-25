# Mainline Linux on Motorola Moto X4 (`motorola-payton`)

Mainline Linux kernel (`7.3` / `7.4`, `sdm660-mainline/linux`) bring-up, upstream driver fixes, and Alpine Linux + Phosh mobile userspace tooling for the **Motorola Moto X4** (`payton`, Qualcomm Snapdragon 630 `SDM630`, `XT1900-1` 4 GB RAM / 64 GB eMMC Android One variant).

See **[HARDWARE_REPORT.md](HARDWARE_REPORT.md)** for the full hardware profile, memory map, SMMU context-bank table, benchmarks, and root-cause write-ups.

---

## Working Hardware Matrix

| Subsystem | Hardware | Driver / Stack | Status |
| :--- | :--- | :--- | :--- |
| **SoC & Boot** | Qualcomm `SDM630` (8× Cortex-A53), A/B Slot `boot_a` | `initramfs-init.sh` -> microSD `ext4` (`motox4_root`), `qbootctl` | Working |
| **SMMU / IOMMU** | `anoc2_smmu@16c0000` (`IDR1.NUMCB=11`, `7` HLOS CBs) | `arm-smmu-qcom` (`0001`) | Working |
| **Display & Touch** | BOE `TD4300` `1080×1920` LTPS IPS + Synaptics RMI4 TDDI | `msm_dpu` + `panel-boe-td4300` (`0007`) + `rmi_i2c` | Working (60 Hz, zero boot/wake static) |
| **3D GPU** | Qualcomm Adreno 508 (`FD508`, `370–700 MHz`) | `msm` (`0002`, `0003`) + Mesa Freedreno (`39-patch-mesa-fd5-a508.py`, `FD_MESA_DEBUG=gmem`) | Working (hardware GLES 3.1) |
| **CPUFreq & Thermal** | Perf cluster `2.208 GHz` / Power cluster `1.843 GHz` | `qcom-cprh` + `qcom-cpufreq-osm` + SAWv4.1 L2 AVS | Working (`schedutil` + passive cooling) |
| **USB & Charging** | USB-C `dwc3` (`CDC-NCM`) + PM660 SMBx Charger & Fuel Gauge | `qcom_smbx` (`0006`) + `qcom_fg` | Working (`+1.4–1.9 A` fast charge) |
| **Wi-Fi** | Qualcomm `WCN3990` (`802.11a/b/g/n/ac`) | `ath10k_snoc` + `qcom_q6v5_mss` + read-only RAM `rmtfs` | Working |
| **Bluetooth 5.0** | Qualcomm `WCN3990` (`blsp2_uart1` @ `3.2 Mbps`) | `hci_qca` / `btqca` (`0008`) + `bluez` | Working |
| **HW Video Codec** | Qualcomm Venus 4.4 (`VIDEO.VE.4.4-00060`, `HFI 3xx`) | `qcom-venus` (`0004`, `0005`) | Working (`1080p60` H.264/HEVC/VP9 decode & H.264/HEVC encode) |
| **Rear Main Camera** | Samsung `S5K2L7SA` (12 MP f/2.0 `GRBG10P`) + `AK7371` VCM | `qcom-camss` (`0011`) + `s5k2l7` (`0009`, `0010`) + Megapixels CDAF (`43`) | Working (60 FPS preview, tap & continuous AF, 12 MP capture) |
| **Rear Ultrawide** | Samsung `S5K4H8` (8 MP 120° f/2.2 `GRBG10P`, fixed-focus) | `qcom-camss` + `s5k4h8` (`0009`, `0010`) | Working (60 FPS preview, 8 MP capture) |
| **Front Selfie Camera** | Samsung `S5K3P8SP` (16 MP f/2.0 `GRBG10P`, fixed-focus) | `qcom-camss` + `s5k3p8sp` (`0009`, `0010`) | Working (30 FPS preview + display flash, 16 MP capture) |
| **4G LTE Baseband** | Qualcomm Hexagon MPSS + `SDR660` (`rfc_sdr660_payton_na_*`) | `qcom_q6v5_mss` + `mmi_unit_info` (`0012`) + patched `rmtfs` (`44`) & `tqftpserv` (`45`) | Working (`Mode: 'online'`, all 17 NA LTE bands, SIM-less 4G LTE cell camp & network scan; SDM630 IPA v2.6L packet data N/A in mainline) |
| **GPS / GNSS** | Qualcomm `SDR660` Multi-Constellation GNSS (`GPS` + `GLONASS`) | `motox4-gnss` (`QMI LOC` v2 over `qrtr://0` -> `/var/run/gnss-share.sock`) | Working (`13+` tracked SVs, `3–4 m` 3D fix accuracy, on-demand GeoClue NMEA stream) |

---

## Repository Layout

* **[`HARDWARE_REPORT.md`](HARDWARE_REPORT.md)** — Complete hardware documentation, downstream DT/firmware analysis, and bring-up notes.
* **[`patches/`](patches/)** — Kernel patches for `sdm660-mainline/linux`:
  * `0001` — `iommu/arm-smmu-qcom`: Clamp SDM630 `A2NOC` SMMU context banks (`11 -> 7`) to match QHEE Stage-2 mappings.
  * `0002` — `drm/msm/a5xx`: Program `UCHE` highest-bank-bit on Adreno 508.
  * `0003` — `drm/msm/a5xx`: Raise Adreno 508 `inactive_period` to `250 ms`.
  * `0004` — `arm64: dts: qcom: payton`: Enable Qualcomm Venus video codec.
  * `0005` — `media: venus`: Fix HFI 3xx CP IOVA reservation (`IS_V3`), static encoder buffer scheduling, NULL EOS drain, and H.264 8×8 transform.
  * `0006` — `power: supply: qcom_smbx`: Clear bootloader-latched `USBIN_SUSPEND_BIT` on init.
  * `0007` — `drm/panel: boe-td4300`: Sequence `DISPLAY_ON`/`OFF` with active DSI video stream to eliminate boot/wake static.
  * `0008` — `arm64: dts: qcom: payton`: Enable WCN3990 Bluetooth on `blsp2_uart1`.
  * `0009` — `arm64: dts: qcom: payton`: Enable CCI, CAMSS (`CAMSS_TOP_GDSC`), camera LDOs (`100 mA` HPM `vreg_l3b_2p8`), and all 3 cameras.
  * `0010` — `media: i2c`: Add V4L2 CCI subdev drivers for Samsung `S5K2L7` (+ `AK7371` VCM), `S5K4H8`, and `S5K3P8SP`.
  * `0011` — `media: qcom: camss`: Fix `CAMSS_660` ISPIF allocation, CSIPHY clock mux & rates, timer clock preservation, and CSID parent ops.
  * `0012` — `soc: qcom: mmi_unit_info`: Populate Motorola `SMEM_ID_VENDOR0` (`134`) unit info (`struct mmi_unit_info` v3) from `/chosen` and `androidboot.*` so Hexagon MPSS unlocks `dhob.bin` RF calibration and selects the `payton` RF card.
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
