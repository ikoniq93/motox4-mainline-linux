import gzip, struct

lin_hdr = open("/home/edward/moto-x4-build/linux/arch/arm64/boot/Image", "rb").read(64)
los_raw = open("/tmp/ub_b/kernel", "rb").read()
los_hdr = gzip.decompress(los_raw[:13492383])[:64]
for name, h in [("LineageOS 4.4", los_hdr), ("Mainline 7.3.6", lin_hdr)]:
    c0, c1, text_off, img_size, flags = struct.unpack("<IIQQQ", h[:32])
    print(f"{name}: text_offset=0x{text_off:x}, image_size=0x{img_size:x} ({img_size/1048576:.2f} MiB), flags=0x{flags:x}")
