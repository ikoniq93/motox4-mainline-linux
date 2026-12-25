import subprocess, re

# Decompile our compiled mainline sdm630-motorola-payton-boe.dtb and inspect ALL reserved-memory nodes!
dts = subprocess.check_output([
    "dtc", "-q", "-I", "dtb", "-O", "dts",
    "/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4/build/sdm630-motorola-payton-boe.dtb"
]).decode()

m = re.search(r"reserved-memory\s*\{.*?\n\t\};", dts, re.S)
print("=== MAINLINE DTB reserved-memory ===")
print(m.group(0) if m else "NOT FOUND")

print("\n=== PHONE LIVE proc-iomem.txt (System RAM & gaps < 0x180000000) ===")
for line in open("/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4/device-dump/proc-iomem.txt"):
    if re.match(r"^[0-9a-f]{8,9}-", line):
        start = int(line.split("-")[0], 16)
        if start >= 0x80000000:
            print(" ", line.rstrip())
