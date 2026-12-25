import lzma, re

data = open("/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4/device-dump/abl_b.elf", "rb").read()
# UEFI LZMA GUID: ee4e5898-3914-4259-9d6e-dc7bd79403cf -> bytes: 98 58 4e ee 14 39 59 42 9d 6e dc 7b d7 94 03 cf
guid = bytes.fromhex("98584eee143959429d6edc7bd79403cf")
idx = data.find(guid)
print("LZMA GUID idx:", hex(idx) if idx != -1 else "not found")

for off in range(0x3000, min(len(data), 0x55000)):
    if data[off] == 0x5d and data[off+1:off+3] == b"\x00\x00":
        try:
            dec = lzma.LZMADecompressor(lzma.FORMAT_ALONE).decompress(data[off:])
            if len(dec) > 32768:
                print(f"Decompressed {len(dec)} bytes from 0x{off:x}")
                open("/tmp/abl_fv.bin", "wb").write(dec)
                for s in re.findall(b"[ -~]{4,}", dec):
                    st = s.decode("ascii", "ignore")
                    if any(k in st.lower() for k in ["set_active", "active", "slot", "verity", "ramdisk", "dtb", "bootlinux", "oem ", "kernel", "max ", "size"]):
                        print(" ", st)
                break
        except Exception:
            pass
